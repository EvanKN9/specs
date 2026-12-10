"""One-request diagnostic for Gemini function-calling availability.

This intentionally does not import or call the SPECS database, optimizer, or
advisor service. It tests only the provider's smallest function-call path.

PowerShell, from the repository root:
    $env:RUN_GEMINI_FUNCTION_DIAGNOSTIC='1'
    backend/.venv/Scripts/python.exe -m backend.scripts.diagnose_gemini_function_call

The diagnostic makes exactly one generation request, uses a 10-second timeout,
and sets HttpRetryOptions(attempts=1). It never prints the API key.
"""

import json
import os
import sys
from time import monotonic

from google import genai
from google.genai import types

from backend.app.config import Settings


def main() -> int:
    if os.getenv("RUN_GEMINI_FUNCTION_DIAGNOSTIC") != "1":
        print("Set RUN_GEMINI_FUNCTION_DIAGNOSTIC=1 to opt in to one live request.")
        return 2

    settings = Settings.from_environment()
    if not settings.gemini_api_key:
        print(json.dumps({"status": "not_configured", "message": "GEMINI_API_KEY is not configured."}))
        return 2

    declaration = types.FunctionDeclaration(
        name="diagnostic_echo",
        description="Echo a small integer to verify function calling.",
        parameters_json_schema={
            "type": "object",
            "properties": {"value": {"type": "integer"}},
            "required": ["value"],
        },
    )
    config = types.GenerateContentConfig(
        system_instruction="Call diagnostic_echo exactly once. Do not answer with plain text.",
        tools=[types.Tool(function_declarations=[declaration])],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="ANY",
                allowed_function_names=["diagnostic_echo"],
            )
        ),
        temperature=0,
        max_output_tokens=32,
    )

    started = monotonic()
    try:
        with genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=10_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ) as client:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents="Please call diagnostic_echo with value 7.",
                config=config,
            )
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "provider_error",
                    "error_type": type(exc).__name__,
                    "error_code": getattr(exc, "code", None),
                    "elapsed_seconds": round(monotonic() - started, 2),
                }
            )
        )
        return 1

    function_calls = getattr(response, "function_calls", None) or []
    if len(function_calls) != 1 or getattr(function_calls[0], "name", None) != "diagnostic_echo":
        print(
            json.dumps(
                {
                    "status": "no_expected_function_call",
                    "function_call_count": len(function_calls),
                    "elapsed_seconds": round(monotonic() - started, 2),
                }
            )
        )
        return 1

    call = function_calls[0]
    print(
        json.dumps(
            {
                "status": "function_call_received",
                "function_name": call.name,
                "arguments": call.args,
                "elapsed_seconds": round(monotonic() - started, 2),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
