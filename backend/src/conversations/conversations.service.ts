import { Injectable } from "@nestjs/common";
import { InjectModel } from "@nestjs/mongoose";
import { Model } from "mongoose";
import { Conversation } from "./schemas/conversation.schema";
@Injectable()
export class ConversationsService {
  constructor(@InjectModel(Conversation.name) private m: Model<Conversation>) {}
  add(
    sessionId: string,
    userId: string,
    patientId: string,
    role: string,
    content: string,
    citations: any[] = [],
  ) {
    return this.m
      .findOneAndUpdate(
        { sessionId, userId, patientId },
        {
          $push: {
            messages: { role, content, citations, timestamp: new Date() },
          },
        },
        { upsert: true, new: true },
      )
      .lean();
  }
  get(sessionId: string) {
    return this.m.findOne({ sessionId }).lean();
  }
}
