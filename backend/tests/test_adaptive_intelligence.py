"""End-to-end tests for adaptive, context-aware search intelligence across categories."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings, load_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"


@pytest.fixture
def real_client() -> TestClient:
    def _real_settings() -> Settings:
        return load_settings(
            env_file=Path("/dev/null"),
            environ={"LAABH_DATA_MODE": "real", "LAABH_SEARCH_MODE": "local"},
        )

    app = create_app(
        settings_loader=_real_settings,
        project_root=PROJECT_ROOT,
        index_dir=BACKEND_DIR / "indexes",
    )
    with TestClient(app) as client:
        yield client


def _search(
    client: TestClient,
    query: str,
    *,
    locale: str = "en",
    answers: dict[str, str] | None = None,
    skipped: list[str] | None = None,
    show_results: bool = False,
) -> dict:
    resp = client.post(
        "/api/search",
        json={
            "query": query,
            "locale": locale,
            "answers": answers or {},
            "skipped_fields": skipped or [],
            "revision": 1,
            "show_results": show_results,
        },
    )
    assert resp.status_code == 200
    return resp.json()


def test_college_no_budget_asks_expense_then_progressively_clarifies(real_client: TestClient) -> None:
    s1 = _search(real_client, "I want to study in college but I have no budget")
    assert s1["action"] == "clarify"
    assert s1["candidate_count"] > 1
    assert s1["question"]["field"] == "expense_type"

    s2 = _search(
        real_client,
        "I want to study in college but I have no budget",
        answers={"expense_type": "both"},
    )
    assert s2["action"] == "clarify"
    assert s2["question"]["field"] == "permanent_residence"


def test_adaptive_questions_across_all_supported_categories(real_client: TestClient) -> None:
    farming = _search(real_client, "I need help with farming")
    assert farming["action"] == "clarify"
    assert farming["question"]["field"] == "farmer_support_need"

    health = _search(real_client, "I need medical treatment for my family")
    assert health["action"] == "clarify"
    assert health["question"]["field"] == "health_support_need"

    employment = _search(real_client, "I want a job or skill training")
    assert employment["action"] == "clarify"
    assert employment["question"]["field"] == "employment_need"

    housing = _search(real_client, "I need a house or housing subsidy")
    assert housing["action"] == "clarify"
    assert housing["question"]["field"] == "housing_need"


def test_multilingual_spelling_mistakes_and_enriched_results(real_client: TestClient) -> None:
    typo = _search(real_client, "I want colege schlarship for tution")
    assert typo["action"] == "clarify"
    assert typo["candidate_count"] > 0

    hindi = _search(real_client, "मुझे खेती और किसान सहायता चाहिए", locale="hi")
    assert hindi["action"] == "clarify"
    assert hindi["candidate_count"] > 0

    hinglish = _search(real_client, "Mujhe rozgar aur business loan chahiye", locale="hi-Latn")
    assert hinglish["action"] == "clarify"
    assert hinglish["candidate_count"] > 0

    final = _search(
        real_client,
        "I need help with farming",
        answers={
            "farmer_support_need": "income_support",
            "landholding_status": "small_marginal",
            "permanent_residence": "Maharashtra",
        },
        show_results=True,
    )
    assert final["action"] in ("results", "manual_review")
    assert len(final["results"]) > 0
    first = final["results"][0]
    assert "summary" in first
    assert "benefits" in first
    assert "apply_url" in first
