export function validateCitations(citations: any[], chunks: any[]) {
  if (!Array.isArray(citations)) return [];
  return citations.filter((c) => {
    const i = Number(String(c.sourceId || "").replace("SOURCE_", "")) - 1;
    const ch = chunks[i];
    if (!ch) return false;
    const m = ch.metadata || {};
    return (
      m.documentId === c.documentId &&
      m.fileName === c.fileName &&
      Number(m.pageNumber) === Number(c.pageNumber) &&
      Number(m.chunkIndex) === Number(c.chunkIndex) &&
      String(m.text || "")
        .toLowerCase()
        .replace(/\s+/g, " ")
        .includes(
          String(c.excerpt || "")
            .toLowerCase()
            .replace(/\s+/g, " "),
        )
    );
  });
}
