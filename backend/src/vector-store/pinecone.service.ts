import { Injectable } from "@nestjs/common";
import { Pinecone } from "@pinecone-database/pinecone";
export type MedicalChunk = { id: string; score?: number; metadata: any };
@Injectable()
export class PineconeService {
  private pc = new Pinecone({ apiKey: process.env.PINECONE_API_KEY || "" });
  async search(
    vector: number[],
    patientId: string,
    documentType?: string,
    specialty?: string,
    topK = 20,
  ) {
    const filter: any = { patientId: { $eq: patientId } };
    if (documentType) filter.documentType = { $eq: documentType };
    if (specialty) filter.specialty = { $eq: specialty };
    const r = await this.pc
      .index(process.env.PINECONE_INDEX || "medical-rag-index")
      .namespace(process.env.PINECONE_NAMESPACE || "medical")
      .query({ vector, topK, includeMetadata: true, filter });
    return (r.matches || []) as MedicalChunk[];
  }
}
