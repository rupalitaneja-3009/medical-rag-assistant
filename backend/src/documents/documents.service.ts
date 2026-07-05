import {
  BadRequestException,
  ConflictException,
  Injectable,
} from "@nestjs/common";
import { InjectModel } from "@nestjs/mongoose";
import { Model } from "mongoose";
import { ConfigService } from "@nestjs/config";
import * as fs from "fs";
import * as path from "path";
import * as crypto from "crypto";
import {
  MedicalDocument,
  MedicalDocumentDocument,
} from "./schemas/document.schema";
import { UploadDocumentDto } from "./dto/upload-document.dto";
import { AirflowService } from "../airflow/airflow.service";
@Injectable()
export class DocumentsService {
  constructor(
    @InjectModel(MedicalDocument.name)
    private model: Model<MedicalDocumentDocument>,
    private cfg: ConfigService,
    private airflow: AirflowService,
  ) {}
  async upload(file: Express.Multer.File, dto: UploadDocumentDto) {
    if (!file) throw new BadRequestException("file is required");
    const ext = path.extname(file.originalname).toLowerCase();
    if (![".pdf", ".txt", ".csv"].includes(ext))
      throw new BadRequestException("Only PDF, TXT and CSV are supported");
    if (file.size > 10 * 1024 * 1024)
      throw new BadRequestException("Maximum file size is 10 MB");
    const checksum = crypto
      .createHash("sha256")
      .update(file.buffer)
      .digest("hex");
    const duplicate = await this.model.findOne({
      checksum,
      documentId: { $ne: dto.documentId },
    });
    if (duplicate)
      throw new ConflictException(
        `Duplicate content already exists as ${duplicate.documentId}`,
      );
    const dir = this.cfg.get("UPLOAD_DIR") || "/shared/uploads";
    fs.mkdirSync(dir, { recursive: true });
    const safe = `${dto.documentId}${ext}`;
    const filePath = path.join(dir, safe);
    fs.writeFileSync(filePath, file.buffer);
    await this.model.findOneAndUpdate(
      { documentId: dto.documentId },
      {
        $set: {
          ...dto,
          fileName: file.originalname,
          filePath,
          fileSize: file.size,
          checksum,
          status: "UPLOADED",
          error: null,
        },
      },
      { upsert: true, new: true },
    );
    const dagRunId = await this.airflow.trigger({
      ...dto,
      fileName: file.originalname,
      filePath,
      checksum,
    });
    return { documentId: dto.documentId, status: "UPLOADED", dagRunId };
  }
  findOne(documentId: string) {
    return this.model.findOne({ documentId }).lean();
  }
}
