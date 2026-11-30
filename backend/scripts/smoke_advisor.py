"""Opt-in live Gemini advisor smoke test.

Run from the repository root with:
    $env:RUN_GEMINI_SMOKE='1'
    backend/.venv/Scripts/python.exe -m backend.scripts.smoke_advisor

The script requires GEMINI_API_KEY, GEMINI_MODEL, and DATABASE_URL from the
environment or backend/.env. It prints only non-secret evidence that Gemini
returned a recommend_build call and that the deterministic tool ran.
"""

import json
import os
from dataclasses import replace

from backend.app.application.advisor import GeminiAdvisorService, _default_client_factory
from backend.app.application.recommendation_tool import recommend_build
from backend.app.config import Settings
from backend.app.db.session import get_session


def main() -> None:
    if os.getenv("RUN_GEMINI_SMOKE") != "1":
        raise SystemExit("Set RUN_GEMINI_SMOKE=1 to opt in to a live Gemini request.")

    settings = Settings.from_environment()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not configured.")
    settings = replace(settings, gemini_explanations_enabled=False)

    tool_calls = []
    generation_calls = []
    clients = []

    class RecordingModels:
        def __init__(self, models):
            self.models = models

        def generate_content(self, **kwargs):
            generation_calls.append(1)
            return self.models.generate_content(**kwargs)

    class RecordingClient:
        def __init__(self, client):
            self.client = client
            self.models = RecordingModels(client.models)

        def close(self):
            self.client.close()

    def recording_client_factory(api_key, timeout_ms):
        client = _default_client_factory(api_key, timeout_ms)
        clients.append(client)
        return RecordingClient(client)

    def recording_runner(arguments, session):
        tool_calls.append("recommend_build")
        return recommend_build(arguments, session=session)

    session_generator = get_session()
    session = next(session_generator)
    try:
        result = GeminiAdvisorService(
            settings=settings,
            client_factory=recording_client_factory,
            recommendation_runner=recording_runner,
        ).advise(
            "Build me a gaming PC for 1440p gaming with a $1500 budget and at least 1TB of storage.",
            session,
        )
    finally:
        session_generator.close()
        for client in clients:
            client.close()

    evidence = {
        "status": result.status,
        "recommend_build_called": tool_calls == ["recommend_build"],
        "gemini_generation_calls": len(generation_calls),
        "single_gemini_call": len(generation_calls) == 1,
        "explanation_source": result.explanation_source,
        "selected_component_count": (
            len(result.recommendation.selected_components)
            if result.recommendation and result.recommendation.status == "compatible"
            else 0
        ),
    }
    print(json.dumps(evidence))
    if not evidence["recommend_build_called"] or not evidence["single_gemini_call"]:
        raise SystemExit("Live smoke test did not observe the expected single-call workflow.")


if __name__ == "__main__":
    main()
