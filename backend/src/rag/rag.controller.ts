import { Body, Controller, Post } from "@nestjs/common";
import { RagService } from "./rag.service";
import { RagQueryDto } from "./dto/rag-query.dto";
@Controller("rag")
export class RagController {
  constructor(private s: RagService) {}
  @Post("query") query(@Body() dto: RagQueryDto) {
    return this.s.query(dto);
  }
}
