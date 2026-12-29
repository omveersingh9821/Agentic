from langgraph.graph import START, MessagesState, StateGraph

from core.memory import delete_thread, get_messages, list_threads, memory


# A tiny graph with no model: it just replies "echo: <your text>".
def make_echo_graph():
    def echo(state: MessagesState):
        return {
            "messages": [{"role": "assistant", "content": "echo: " + state["messages"][-1].text}]
        }

    graph = StateGraph(MessagesState)
    graph.add_node("echo", echo)
    graph.add_edge(START, "echo")
    return graph.compile(checkpointer=memory)


def test_conversation_is_saved_and_deleted():
    graph = make_echo_graph()
    run_config = {"configurable": {"thread_id": "test-thread"}}

    graph.invoke({"messages": [{"role": "user", "content": "hi"}]}, run_config)
    graph.invoke({"messages": [{"role": "user", "content": "again"}]}, run_config)

    assert "test-thread" in list_threads()
    contents = [m["content"] for m in get_messages("test-thread")]
    assert contents == ["hi", "echo: hi", "again", "echo: again"]  # both turns remembered

    delete_thread("test-thread")
    assert get_messages("test-thread") == []


def test_unknown_thread_has_no_messages():
    assert get_messages("no-such-thread") == []
