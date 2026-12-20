# Uses: LLM (Google Gemini) + Python tool loop.
"""Shared helper: the one place where every agent talks to the LLM (Google Gemini).

Every sub-agent calls `run_agent(...)`. If tools are given, this runs the
tool-use loop: Gemini asks for a tool -> our Python function runs -> the
result goes back to Gemini -> repeat until Gemini gives its final answer.
"""
import json
import os
import re
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")  # reads GEMINI_API_KEY (and optional GEMINI_MODEL) from .env

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# The mock ledger is frozen on this date, so every day count uses it (not the real clock).
TODAY = date(2026, 12, 9)
_client = None


def get_client() -> genai.Client:
    """Create the Gemini client the first time it's needed (reads GEMINI_API_KEY)."""
    global _client
    if _client is None:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY is missing. Put it in the .env file in the project folder.")
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client


def load_prompt(name: str) -> str:
    """Read a system prompt from prompts/<name>.md"""
    return (ROOT / "prompts" / f"{name}.md").read_text()


def _to_gemini_tools(tools):
    """Our tool definitions (name/description/input_schema) -> Gemini's format."""
    return [types.Tool(function_declarations=[
        types.FunctionDeclaration(name=t["name"], description=t["description"],
                                  parameters_json_schema=t["input_schema"])
        for t in tools
    ])]


def run_agent(system: str, user_message: str, tools=None, tool_functions=None,
              effort: str = "medium", max_tool_calls: int = 6) -> dict:
    """Send one task to the LLM and return its final JSON answer as a dict.

    tools          : tool definitions the LLM may call (JSON schema)
    tool_functions : {"tool_name": python_function} that actually run them
    effort         : kept for readability of the agents; Gemini picks its own thinking depth
    """
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=user_message)])]
    config = types.GenerateContentConfig(
        system_instruction=system,
        tools=_to_gemini_tools(tools) if tools else None,
        # We run the tool loop ourselves (below) so we can log every call.
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    tool_log = []  # which tools were called, shown on the triage card

    for _ in range(max_tool_calls + 1):
        response = _generate_with_retry(contents, config)

        if not response.function_calls:  # no tool requested -> this is the final answer
            result = parse_json(response.text or "")
            result["_tool_log"] = tool_log
            return result

        # Gemini wants one or more tools: run each one in Python.
        contents.append(response.candidates[0].content)
        reply_parts = []
        for call in response.function_calls:
            args = dict(call.args or {})
            try:
                output = tool_functions[call.name](**args)
            except Exception as e:  # bad arguments etc. -> tell the model, don't crash
                output = {"error": str(e)}
            tool_log.append({"tool": call.name, "input": args})
            reply_parts.append(types.Part.from_function_response(name=call.name, response={"result": output}))
        contents.append(types.Content(role="user", parts=reply_parts))

    raise RuntimeError(f"Agent used more than {max_tool_calls} tool calls without answering.")


def _generate_with_retry(contents, config, tries: int = 4):
    """Call Gemini; on 'too many requests' (429) or 'busy' (503), wait and try again.
    The free tier allows 15 requests per minute, so a short wait is usually enough."""
    for attempt in range(tries):
        try:
            return get_client().models.generate_content(model=MODEL, contents=contents, config=config)
        except Exception as e:
            busy = any(code in str(e)[:40] for code in ("429", "503"))
            if not busy or attempt == tries - 1:
                raise
            wait = re.search(r"retryDelay': '(\d+)", str(e))
            time.sleep(int(wait.group(1)) + 2 if wait else 10 * (attempt + 1))


def parse_json(text: str) -> dict:
    """Pull the JSON object out of the model's reply (handles ```json fences)."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON found in reply: {text[:200]}")
    return json.loads(match.group(0))
