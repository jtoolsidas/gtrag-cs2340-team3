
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


def generate_grounded_response(question, dataset_id):

    # Step 0: get the intent of the question
    intent = classify_question_intent(question)

    # Step 1: Find relevant document chunks
    chunks = search_chunks(
        question,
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

    # Step 5: Generate the answer using LiteLLM
    answer = generate_text(user_prompt, system_prompt)

    return {
        "answer": answer or FALLBACK_ANSWER,
        "sources": chunks,
        "intent": intent
    }
