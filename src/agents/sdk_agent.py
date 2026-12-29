# STEP 2: The agent loop — the heart of every agent.
#
#   1. Send the conversation + tool list to the model.
#   2. If the model asks for tools -> run them -> add the results to the conversation -> repeat.
#   3. If the model doesn't ask for tools -> it's finished -> return its answer.

from agents.prompts import SYSTEM_PROMPT
from core import config
from core.llm import client, get_text
from tools.basic import TOOLS, run_tool

# Safety limit: stop after this many model calls, so a confused agent can't loop forever.
MAX_STEPS = 10


def run_agent(goal):
    """Run the agent on one goal. Returns the final answer and a log of the tools it used."""
    messages = [{"role": "user", "content": goal}]
    steps = []  # what the agent did, so we can see (and debug) its work

    for _ in range(MAX_STEPS):
        # 1. Ask the model what to do next.
        response = client.messages.create(
            model=config.MODEL,
            max_tokens=config.MAX_TOKENS,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        # Always save the model's full reply in the conversation history.
        messages.append({"role": "assistant", "content": response.content})

        # 3. No tool requested -> the agent is done.
        if response.stop_reason != "tool_use":
            return {"answer": get_text(response), "steps": steps}

        # 2. Run every tool the model asked for.
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue

            try:
                result = run_tool(block.name, block.input)
                is_error = False
            except Exception as error:
                # Don't crash: tell the model what went wrong so it can recover.
                result = f"Error: {error}"
                is_error = True

            steps.append({"tool": block.name, "input": block.input, "result": result})
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,  # Important -  links this result to the model's request
                    "content": result,
                    "is_error": is_error,
                }
            )

        # Send all tool results back in ONE user message, then loop again.
        messages.append({"role": "user", "content": tool_results})

    return {"answer": "Stopped: the agent reached the step limit.", "steps": steps}
