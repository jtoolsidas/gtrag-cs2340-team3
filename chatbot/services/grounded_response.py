from datasets.services.vector_store import search_chunks
from chatbot.services.llm_service import generate_text
from chatbot.services.prompt_strategy import (
    build_system_prompt,
    classify_question_intent,
)


FALLBACK_ANSWER = (
    "I couldn't find enough information in the selected "
    "dataset to answer this question."
)


def generate_grounded_response(question, dataset_id, history=None):
    history = history or []

    # Step 0: get the intent of the question
    intent = classify_question_intent(question)

    # Step 1: Find relevant document chunks
    # (follow-ups are rewritten into standalone questions first)
    search_query = rewrite_followup(question, history)

    chunks = search_chunks(
        search_query,
        limit=3,
        dataset_id=dataset_id
    )

    chunks = [
        chunk for chunk in chunks
        if chunk.get("content", "").strip()
    ]

    # Step 2: Don't generate an answer without evidence
    if not chunks:
        return {
            "answer": FALLBACK_ANSWER,
            "sources": [],
            "intent": intent,
        }

    # Step 3: Build context using retrieved documents
    context = ""

    for i, chunk in enumerate(chunks, start=1):
        context += (
            f"[{i}] Source: {chunk['title']}\n"
            f"Content: {chunk['content']}\n\n"
        )

    # build the system prompt using the intent
    system_prompt = build_system_prompt(intent)

    user_prompt = f"""
Question:
{question}

Document passages:
{context}

Answer the question using only the passages above.
"""

    # Include recent conversation so follow-ups make sense
    if history:
        user_prompt = (
            "Conversation so far (context only, not a source of facts):\n"
            f"{format_history(history)}\n\n" + user_prompt
        )

    # Step 5: Generate the answer using LiteLLM
    answer = generate_text(system_prompt, user_prompt)

    return {
        "answer": answer or FALLBACK_ANSWER,
        "sources": chunks,
        "intent": intent
    }


def format_history(history, max_messages=6):
    lines = []
    for turn in history[-max_messages:]:
        speaker = "User" if turn["role"] == "user" else "Assistant"
        lines.append(f"{speaker}: {turn['content']}")
    return "\n".join(lines)

def rewrite_followup(question, history):
    """Turn a follow-up into a standalone question so retrieval works."""
    if not history:
        return question

    try:
        rewritten = generate_text(
            "Rewrite the user's latest question as one standalone question, "
            "using the conversation to resolve references like 'it' or "
            "'what about juniors'. Return only the rewritten question. "
            "If it is already standalone, return it unchanged. Do not answer it.",
            f"Conversation:\n{format_history(history)}\n\n"
            f"Latest question: {question}",
        )
    except Exception:
        return question

    return rewritten.strip() or question