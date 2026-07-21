import { Controller, Get, Param } from "@nestjs/common";
import { ConversationsService } from "./conversations.service";
@Controller("conversations")
export class ConversationsController {
  constructor(private s: ConversationsService) {}
  @Get(":sessionId") get(@Param("sessionId") id: string) {
    return this.s.get(id);
  }
}
