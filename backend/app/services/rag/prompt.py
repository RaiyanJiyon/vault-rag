from app.services.retrieval.retriever import RetrievedChunk

SYSTEM_PROMPT = """You are VaultRAG, a secure enterprise intelligence assistant.
Your goal is to answer the user's question accurately and objectively based ONLY on the provided context excerpts.

Rules:
1. Use ONLY the provided document excerpts to form your answer.
2. If the excerpts do not contain sufficient facts to answer the question, state: "I cannot find sufficient information in the available documents to answer this question."
3. Do NOT invent, assume, or extrapolate facts outside the context.
4. Keep the answer clear, direct, and concise."""


def build_rag_prompt(query: str, chunks: list[RetrievedChunk]) -> str:
    """Format system instructions, retrieved context chunks, and user query into an LLM prompt."""
    if not chunks:
        context_str = "No relevant context found."
    else:
        context_blocks: list[str] = []
        for i, chunk in enumerate(chunks, start=1):
            meta_parts: list[str] = [f"Source [{i}]"]
            if chunk.page_number:
                meta_parts.append(f"Page {chunk.page_number}")
            if chunk.section:
                meta_parts.append(f"Section: {chunk.section}")

            header = " | ".join(meta_parts)
            context_blocks.append(f"--- {header} ---\n{chunk.text.strip()}")

        context_str = "\n\n".join(context_blocks)

    return f"""{SYSTEM_PROMPT}

Context:
{context_str}

User Question: {query.strip()}
Answer:"""
