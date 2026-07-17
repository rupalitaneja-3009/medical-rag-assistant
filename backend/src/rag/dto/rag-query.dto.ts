import { IsInt, IsOptional, IsString, Max, Min } from "class-validator";
export class RagQueryDto {
  @IsString() question: string;
  @IsString() patientId: string;
  @IsOptional() @IsString() documentType?: string;
  @IsOptional() @IsString() specialty?: string;
  @IsOptional() @IsString() sessionId?: string;
  @IsOptional() @IsString() userId?: string;
  @IsOptional() @IsInt() @Min(1) @Max(10) topK = 5;
}
