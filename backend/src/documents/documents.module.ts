import { Module } from "@nestjs/common";
import { MongooseModule } from "@nestjs/mongoose";
import { DocumentsController } from "./documents.controller";
import { DocumentsService } from "./documents.service";
import {
  MedicalDocument,
  MedicalDocumentSchema,
} from "./schemas/document.schema";
import { AirflowModule } from "../airflow/airflow.module";
@Module({
  imports: [
    MongooseModule.forFeature([
      { name: MedicalDocument.name, schema: MedicalDocumentSchema },
    ]),
    AirflowModule,
  ],
  controllers: [DocumentsController],
  providers: [DocumentsService],
})
export class DocumentsModule {}
