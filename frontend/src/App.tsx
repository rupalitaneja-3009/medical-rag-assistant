import { useState } from "react";
const API = import.meta.env.VITE_API_URL || "http://localhost:3000/api";
export default function App() {
  const [patientId, setPatientId] = useState("P001");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [citations, setCitations] = useState<any[]>([]);
  const ask = async () => {
    const r = await fetch(`${API}/rag/query`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        question,
        patientId,
        sessionId: "demo",
        userId: "demo-user",
      }),
    });
    const d = await r.json();
    setAnswer(d.answer);
    setCitations(d.citations || []);
  };
  return (
    <main>
      <h1>Medical RAG Assistant</h1>
      <input
        value={patientId}
        onChange={(e) => setPatientId(e.target.value)}
        placeholder="Patient ID"
      />
      <textarea
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Ask from uploaded medical documents"
      />
      <button onClick={ask}>Ask</button>
      {answer && (
        <section>
          <h2>Answer</h2>
          <p>{answer}</p>
          {citations.map((c, i) => (
            <blockquote key={i}>
              {c.fileName}, page {c.pageNumber}: “{c.excerpt}”
            </blockquote>
          ))}
        </section>
      )}
    </main>
  );
}
