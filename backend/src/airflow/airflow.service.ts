import { Injectable } from "@nestjs/common";
import { ConfigService } from "@nestjs/config";
import axios from "axios";
@Injectable()
export class AirflowService {
  constructor(private c: ConfigService) {}
  async trigger(conf: Record<string, unknown>) {
    const base = this.c.get("AIRFLOW_URL") || "http://airflow-webserver:8080";
    const auth = {
      username: this.c.get("AIRFLOW_USERNAME") || "admin",
      password: this.c.get("AIRFLOW_PASSWORD") || "admin",
    };
    const dagRunId = `manual__${conf["documentId"]}__${Date.now()}`;
    await axios.post(
      `${base}/api/v1/dags/medical_document_ingestion/dagRuns`,
      { dag_run_id: dagRunId, conf },
      { auth },
    );
    return dagRunId;
  }
}
