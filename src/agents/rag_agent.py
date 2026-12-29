# Topic 6: RAG (Retrieval-Augmented Generation).
# The model doesn't know OUR documents. So before answering we RETRIEVE the relevant
# chunks and put them in the prompt. The model answers from them and cites them.
#
# Two styles:
#   1. Classic RAG  (rag_answer)     always: search → stuff chunks in the prompt → answer
#   2. Agentic RAG  (run_rag_agent)  the agent DECIDES when/what to search, can search
#                                     several times, and can mix in other tools (calculator)

from langchain.agents import create_agent

from core import config
from core.models import make_model
from rag.retriever import search
from tools.langchain_tools import calculator, search_docs

# The most important RAG rule: answer ONLY from the documents, and admit when they don't say.
RAG_RULES = (
    "Answer using ONLY the provided SkyNest Air documents. "
    "If the documents don't contain the answer, say you don't know. Never guess. "
    "End with the sources you used, like: Sources: refunds.md"
)


# --- 1. Classic RAG: one search, one model call ---
def rag_answer(question, model_name=config.MODEL, k=3, callbacks=None):
    chunks = search(question, k=k)  # step 1: retrieve
    context = "\n\n".join(f"[source: {c['source']}]\n{c['text']}" for c in chunks)

    prompt = f"{RAG_RULES}\n\nDocuments:\n{context}\n\nQuestion: {question}"  # step 2: augment
    reply = make_model(model_name).invoke(prompt, config={"callbacks": callbacks})  # 3: generate

    return {
        "mode": "classic",
        "answer": reply.text,
        "retrieved": [{"source": c["source"], "score": c["score"]} for c in chunks],
    }


# --- 2. Agentic RAG: search is just a tool the agent can use (or not) ---
def run_rag_agent(question, model_name=config.MODEL, callbacks=None):
    agent = create_agent(
        model=make_model(model_name),
        tools=[search_docs, calculator],
        system_prompt="You are SkyNest Air's support assistant. Use search_docs for policy "
        "questions, and calculator for any math. " + RAG_RULES,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]}, config={"callbacks": callbacks}
    )
    messages = result["messages"]

    # Show what the agent searched for, so we can see its decisions.
    searches = [
        call["args"]
        for m in messages
        if m.type == "ai"
        for call in m.tool_calls
        if call["name"] == "search_docs"
    ]
    return {"mode": "agent", "answer": messages[-1].text, "searches": searches}
