import { Module } from "@nestjs/common";
import { ConfigModule } from "@nestjs/config";
import { MongooseModule } from "@nestjs/mongoose";
import { DocumentsModule } from "./documents/documents.module";
import { ConversationsModule } from "./conversations/conversations.module";
import { RagModule } from "./rag/rag.module";
import { HealthModule } from "./health/health.module";

@Module({
  imports: [
    ConfigModule.forRoot({ isGlobal: true }),
    MongooseModule.forRoot(
      process.env.MONGO_URI || "mongodb://localhost:27017/medical_rag",
    ),
    DocumentsModule,
    ConversationsModule,
    RagModule,
    HealthModule,
  ],
})
export class AppModule {}
