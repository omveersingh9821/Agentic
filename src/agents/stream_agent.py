# Topic 4: Streaming.
# Instead of waiting for the whole answer, send it piece by piece as it's made.
#
#   without streaming:  [........ wait 8 seconds ........] full answer
#   with streaming:     He|llo|! The| weather| in| Delhi| is| ...   (first words after ~1s)
#
# Two levels:
#   1. stream_answer()       one model call, text arrives token by token (Anthropic SDK)
#   2. stream_graph_agent()  a whole agent run: tool calls, tool results, then answer tokens
#
# Both are generators (they `yield`): the caller gets each piece the moment it exists.

import uuid

from agents.graph_agent import MAX_STEPS, build_graph
from core import config
from core.llm import client


# --- 1. One model call, streamed (Anthropic SDK) ---
def stream_answer(question):
    with client.messages.stream(
        model=config.MODEL,
        max_tokens=config.MAX_TOKENS,
        messages=[{"role": "user", "content": question}],
    ) as stream:
        for text in stream.text_stream:  # each piece of text as soon as it arrives
            yield {"type": "token", "text": text}
    yield {"type": "done"}


# --- 2. A whole agent run, streamed (LangGraph) ---
# Every event is a small dict, so the API (or a UI) can show what's happening:
#   {"type": "tool_call",   "tool": "weather", "args": {"city": "Delhi"}}
#   {"type": "tool_result", "tool": "weather", "result": "32°C, sunny"}
#   {"type": "token",       "text": "It's"}
#   {"type": "done",        "thread_id": "..."}
def stream_graph_agent(goal, model_name=config.MODEL, thread_id=None):
    thread_id = thread_id or str(uuid.uuid4())
    run_config = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}
    graph = build_graph(model_name)  # the same graph as /graph-agent (with memory)

    # stream_mode picks WHAT we get while the graph runs:
    #   "messages" → tiny pieces of the model's reply (tokens)
    #   "updates"  → what each node returned when it finished (tool calls, tool results)
    for mode, data in graph.stream(
        {"messages": [{"role": "user", "content": goal}]},
        run_config,
        stream_mode=["messages", "updates"],
    ):
        if mode == "messages":
            chunk, info = data
            if info["langgraph_node"] == "model" and chunk.text:
                yield {"type": "token", "text": chunk.text}

        elif mode == "updates":
            for node, update in data.items():
                for message in update["messages"]:
                    if node == "model":
                        for call in message.tool_calls:
                            yield {"type": "tool_call", "tool": call["name"], "args": call["args"]}
                    elif node == "tools":
                        yield {
                            "type": "tool_result",
                            "tool": message.name,
                            "result": message.content,
                        }

    yield {"type": "done", "thread_id": thread_id}
