import { Module } from "@nestjs/common";
import { RerankerClient } from "./reranker.client";
@Module({ providers: [RerankerClient], exports: [RerankerClient] })
export class RerankerModule {}
