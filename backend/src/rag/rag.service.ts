import { Injectable } from "@nestjs/common";
import { BedrockService } from "../bedrock/bedrock.service";
import { PineconeService } from "../vector-store/pinecone.service";
import { RerankerClient } from "../reranker/reranker.client";
import { RagQueryDto } from "./dto/rag-query.dto";
import { buildPrompt, NO_ANSWER } from "./prompts/grounded.prompt";
import { validateCitations } from "./validators/citation.validator";
import { ConversationsService } from "../conversations/conversations.service";
@Injectable()
export class RagService {
  constructor(
    private bedrock: BedrockService,
    private pinecone: PineconeService,
    private reranker: RerankerClient,
    private conversations: ConversationsService,
  ) {}
  async query(dto: RagQueryDto) {
    const started = Date.now();
    const vector = await this.bedrock.embed(dto.question);
    const retrieved = await this.pinecone.search(
      vector,
      dto.patientId,
      dto.documentType,
      dto.specialty,
      20,
    );
    if (
      !retrieved.length ||
      Math.max(...retrieved.map((x) => x.score || 0)) <
        Number(process.env.MIN_VECTOR_SCORE || 0.1)
    )
      return this.finish(dto, NO_ANSWER, [], retrieved.length, 0, started, {
        inputTokens: 0,
        outputTokens: 0,
      });
    const reranked = await this.reranker.rerank(dto.question, retrieved);
    const valid = reranked
      .filter(
        (x: any) => x.rerankScore >= Number(process.env.MIN_RERANK_SCORE || -5),
      )
      .slice(0, dto.topK || 5);
    if (!valid.length)
      return this.finish(dto, NO_ANSWER, [], retrieved.length, 0, started, {
        inputTokens: 0,
        outputTokens: 0,
      });
    const generated = await this.bedrock.generate(
      buildPrompt(dto.question, valid),
    );
    let parsed: any;
    try {
      parsed = JSON.parse(
        generated.text.replace(/^```json|^```|```$/g, "").trim(),
      );
    } catch {
      return this.finish(
        dto,
        NO_ANSWER,
        [],
        retrieved.length,
        valid.length,
        started,
        generated.usage,
      );
    }
    const citations = validateCitations(parsed.citations, valid);
    const answer =
      parsed.answer === NO_ANSWER
        ? NO_ANSWER
        : citations.length === parsed.citations?.length && citations.length
          ? parsed.answer
          : NO_ANSWER;
    return this.finish(
      dto,
      answer,
      answer === NO_ANSWER ? [] : citations,
      retrieved.length,
      valid.length,
      started,
      generated.usage,
    );
  }
  private async finish(
    dto: RagQueryDto,
    answer: string,
    citations: any[],
    retrievedChunks: number,
    rerankedChunks: number,
    started: number,
    usage: any,
  ) {
    if (dto.sessionId && dto.userId) {
      await this.conversations.add(
        dto.sessionId,
        dto.userId,
        dto.patientId,
        "user",
        dto.question,
      );
      await this.conversations.add(
        dto.sessionId,
        dto.userId,
        dto.patientId,
        "assistant",
        answer,
        citations,
      );
    }
    return {
      answer,
      citations,
      confidence: answer === NO_ANSWER ? "low" : "high",
      retrievedChunks,
      rerankedChunks,
      latencyMs: Date.now() - started,
      usage,
    };
  }
}
