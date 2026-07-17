import { Injectable, Logger } from "@nestjs/common";
import axios from "axios";
import { MedicalChunk } from "../vector-store/pinecone.service";
@Injectable()
export class RerankerClient {
  private log = new Logger(RerankerClient.name);
  async rerank(query: string, chunks: MedicalChunk[]) {
    try {
      const { data } = await axios.post(
        `${process.env.RERANKER_URL || "http://reranker-service:5001"}/rerank`,
        {
          query,
          documents: chunks.map((c) => ({
            id: c.id,
            text: c.metadata?.text || "",
            metadata: c.metadata || {},
          })),
        },
      );
      return data.results.map((x: any) => ({
        ...chunks.find((c) => c.id === x.id),
        rerankScore: x.rerankScore,
      }));
    } catch (e) {
      this.log.warn("Reranker unavailable; falling back to vector scores");
      return chunks.map((c) => ({ ...c, rerankScore: c.score || 0 }));
    }
  }
}
