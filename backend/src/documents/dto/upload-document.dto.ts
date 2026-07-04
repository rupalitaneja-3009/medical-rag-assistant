import { IsString } from "class-validator";
export class UploadDocumentDto {
  @IsString() patientId: string;
  @IsString() documentId: string;
  @IsString() documentType: string;
  @IsString() specialty: string;
}
