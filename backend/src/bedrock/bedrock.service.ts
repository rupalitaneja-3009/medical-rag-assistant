import { Injectable } from "@nestjs/common";
import {
  BedrockRuntimeClient,
  InvokeModelCommand,
} from "@aws-sdk/client-bedrock-runtime";
@Injectable()
export class BedrockService {
  private client = new BedrockRuntimeClient({
    region: process.env.AWS_REGION || "ap-south-1",
  });
  async embed(text: string) {
    const r = await this.client.send(
      new InvokeModelCommand({
        modelId: process.env.TITAN_MODEL_ID || "amazon.titan-embed-text-v2:0",
        contentType: "application/json",
        accept: "application/json",
        body: JSON.stringify({
          inputText: text,
          dimensions: Number(process.env.EMBEDDING_DIMENSIONS || 1024),
          normalize: true,
        }),
      }),
    );
    return JSON.parse(Buffer.from(r.body).toString()).embedding as number[];
  }
  async generate(prompt: string) {
    const r = await this.client.send(
      new InvokeModelCommand({
        modelId:
          process.env.CLAUDE_MODEL_ID ||
          "anthropic.claude-3-haiku-20240307-v1:0",
        contentType: "application/json",
        accept: "application/json",
        body: JSON.stringify({
          anthropic_version: "bedrock-2023-05-31",
          max_tokens: 1000,
          temperature: 0,
          messages: [{ role: "user", content: prompt }],
        }),
      }),
    );
    const body = JSON.parse(Buffer.from(r.body).toString());
    return {
      text: body.content?.[0]?.text || "",
      usage: {
        inputTokens: body.usage?.input_tokens || 0,
        outputTokens: body.usage?.output_tokens || 0,
      },
    };
  }
}
