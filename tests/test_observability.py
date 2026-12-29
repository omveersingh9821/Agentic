import uuid

from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from observability.pricing import estimate_cost
from observability.store import get_trace, list_traces
from observability.tracer import Tracer


def test_cost_for_known_model():
    # 1M input tokens at $4 + 1M output tokens at $20
    assert estimate_cost("claude-opus-5-5", 1_000_000, 1_000_000) == 24.0


def test_unknown_model_cost_is_none_not_a_guess():
    assert estimate_cost("some-new-model", 100, 100) is None


def test_tracer_records_model_and_tool_calls():
    # Pretend LangChain called our callbacks (no real model).
    tracer = Tracer("test", "hello")
    model_run, tool_run = uuid.uuid4(), uuid.uuid4()

    tracer.on_chat_model_start(
        {}, [[]], run_id=model_run, metadata={"ls_model_name": "claude-opus-5-5"}
    )
    reply = AIMessage(
        content="hi", usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
    )
    tracer.on_llm_end(LLMResult(generations=[[ChatGeneration(message=reply)]]), run_id=model_run)

    tracer.on_tool_start({"name": "weather"}, "{'city': 'Delhi'}", run_id=tool_run)
    tracer.on_tool_end("32°C", run_id=tool_run)

    trace = tracer.finish()
    assert trace["model_calls"] == 1
    assert trace["tool_calls"] == 1
    assert trace["tokens_in"] == 100
    assert trace["cost_usd"] == round((100 * 4 + 20 * 20) / 1_000_000, 5)

    # It was saved and can be read back.
    assert get_trace(trace["trace_id"])["events"][1]["name"] == "weather"
    assert list_traces()[0]["trace_id"] == trace["trace_id"]
