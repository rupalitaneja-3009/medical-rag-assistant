import { Prop, Schema, SchemaFactory } from "@nestjs/mongoose";
import { HydratedDocument } from "mongoose";
export type MedicalDocumentDocument = HydratedDocument<MedicalDocument>;
@Schema({ timestamps: true, collection: "documents" })
export class MedicalDocument {
  @Prop({ required: true, unique: true, index: true }) documentId: string;
  @Prop({ required: true, index: true }) patientId: string;
  @Prop({ required: true }) fileName: string;
  @Prop({ required: true }) documentType: string;
  @Prop({ required: true }) specialty: string;
  @Prop({ required: true }) filePath: string;
  @Prop({ default: "UPLOADED", index: true }) status: string;
  @Prop() fileSize?: number;
  @Prop() checksum?: string;
  @Prop() error?: string;
  @Prop({ type: Object }) report?: Record<string, unknown>;
}
export const MedicalDocumentSchema =
  SchemaFactory.createForClass(MedicalDocument);
