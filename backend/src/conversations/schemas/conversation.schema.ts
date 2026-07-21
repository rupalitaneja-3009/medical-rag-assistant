import { Prop, Schema, SchemaFactory } from "@nestjs/mongoose";
@Schema({ _id: false })
export class ChatMessage {
  @Prop({ required: true, enum: ["user", "assistant"] }) role: string;
  @Prop({ required: true }) content: string;
  @Prop({ type: Array, default: [] }) citations: any[];
  @Prop({ default: Date.now }) timestamp: Date;
}
const ChatMessageSchema = SchemaFactory.createForClass(ChatMessage);
@Schema({ timestamps: true, collection: "conversations" })
export class Conversation {
  @Prop({ required: true, index: true }) sessionId: string;
  @Prop({ required: true, index: true }) userId: string;
  @Prop({ required: true, index: true }) patientId: string;
  @Prop({ type: [ChatMessageSchema], default: [] }) messages: ChatMessage[];
}
export const ConversationSchema = SchemaFactory.createForClass(Conversation);
