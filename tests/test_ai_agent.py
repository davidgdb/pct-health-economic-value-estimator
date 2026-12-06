"""Offline unit and AppTest tests for the bounded Europe PMC agent loop and Source Finder UI.

Uses test-only fake providers and recorded fixtures under tests/fixtures/ with zero
network calls.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    AICandidate,
    AISearchResponse,
    AgentStepEvent,
    DISCLAIMER,
    MAX_AGENT_FETCHES,
    MAX_AGENT_STEPS,
    STATUS_AI_CONFIRMED,
    STATUS_AI_UNCONFIRMED,
    run_literature_agent,
    verify_quote_and_number,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
APP_PATH = ROOT / "app.py"


def _make_fixture_fetch() -> tuple[Any, list[str]]:
    """Build an offline Europe PMC fetch_fn replaying recorded files in tests/fixtures/."""
    f1 = (FIXTURES_DIR / "europepmc_1.json").read_bytes()
    f2 = (FIXTURES_DIR / "europepmc_2.json").read_bytes()
    fxml = (FIXTURES_DIR / "pmc_fulltext_sample.xml").read_bytes()
    calls: list[str] = []

    def _fetch(url: str, headers: dict[str, str], timeout: float) -> bytes:
        assert timeout <= 20.0
        assert "Accept" in headers
        calls.append(url)
        if "/fullTextXML" in url:
            return fxml
        if "adherence" in url.lower() or "duration" in url.lower():
            return f2
        return f1

    return _fetch, calls


def test_literature_agent_tools_fallbacks_and_limits() -> None:
    """Verify native tool loop, app-fetched URL enforcement, HTTP 400 fallback, and step/fetch caps."""
    fetch_fn, fetches = _make_fixture_fetch()
    step_counter = 0

    def _native_agent_post(_u: str, _h: dict[str, str], _b: bytes, _t: float) -> bytes:
        nonlocal step_counter
        step_counter += 1
        if step_counter == 1:
            tc = [{"function": {"name": "search_literature", "arguments": {"query": "procalcitonin cost ICU"}}}]
        elif step_counter == 2:
            tc = [{"function": {"name": "open_full_text", "arguments": {"id": "PMC13814379"}}}]
        else:
            tc = [
                {
                    "function": {
                        "name": "finish",
                        "arguments": {
                            "candidates": [
                                {
                                    "paper_id": "PMC13814379",
                                    "value": 38.50,
                                    "unit": "USD/test",
                                    "quote": "In the hospital laboratory fee schedule, the unit cost per procalcitonin test was $38.50 (2022 USD) with a mean of 4.2 assays per patient.",
                                    "link": "https://attacker-invented.invalid/url",
                                },
                                {
                                    "paper_id": "UNOPENED_ID",
                                    "value": 12.0,
                                    "unit": "USD/test",
                                    "quote": "Unopened paper quote $12.00.",
                                },
                            ]
                        },
                    }
                }
            ]
        return json.dumps({"message": {"role": "assistant", "content": "", "tool_calls": tc}}).encode("utf-8")

    agent_res = run_literature_agent("PCT test cost?", "USD/test", post_fn=_native_agent_post, fetch_fn=fetch_fn)
    assert agent_res.model_steps_used == 3
    assert len(fetches) == 2
    assert len(agent_res.candidates) == 1
    assert agent_res.candidates[0].value == pytest.approx(38.50)
    assert agent_res.candidates[0].link == "https://doi.org/10.36469/001c.175278"
    assert len(agent_res.dropped) == 1

    calls_400 = 0

    def _fallback_post(_u: str, _h: dict[str, str], body: bytes, _t: float) -> bytes:
        nonlocal calls_400
        calls_400 += 1
        payload = json.loads(body.decode("utf-8"))
        if "tools" in payload:
            raise urllib.error.HTTPError(_u, 400, "tools unsupported", {}, None)  # type: ignore[arg-type]
        if calls_400 == 2:
            return json.dumps({"message": {"content": "unusable prose plan"}}).encode("utf-8")
        return json.dumps(
            {
                "message": {
                    "content": json.dumps(
                        {
                            "found": True,
                            "candidates": [
                                {
                                    "paper_id": "PMC13752145",
                                    "value": 1.51,
                                    "unit": "days/patient",
                                    "quote": "In contrast, PCT-guided strategies significantly reduced antibiotic duration (MD = -1.51 days, 95% CI -2.24 to -0.78), with trial sequential analysis confirming a conclusive benefit.",
                                }
                            ],
                        }
                    )
                }
            }
        ).encode("utf-8")

    fb_res = run_literature_agent(
        "procalcitonin antibiotic duration intensive care",
        "days/patient",
        post_fn=_fallback_post,
        fetch_fn=fetch_fn,
    )
    assert fb_res.model_steps_used == 2
    assert len(fb_res.candidates) == 1
    assert fb_res.candidates[0].value == pytest.approx(1.51)
    assert verify_quote_and_number(1.51, fb_res.candidates[0].quote, fb_res.candidates[0].quote)[0] is True

    loop_res = run_literature_agent(
        "procalcitonin cost",
        "USD/test",
        post_fn=lambda _u, _h, _b, _t: json.dumps(
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [{"function": {"name": "search_literature", "arguments": {"query": "pct"}}}],
                }
            }
        ).encode("utf-8"),
        fetch_fn=fetch_fn,
    )
    assert loop_res.model_steps_used <= MAX_AGENT_STEPS
    assert loop_res.fetches_used <= MAX_AGENT_FETCHES


def test_source_finder_apptest_end_to_end_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise Step 1 validated apply + Step 2 fake AI search + Step 3 confirm + Undo in AppTest."""
    fake_cand = AICandidate(
        value=0.02,
        unit="probability",
        quote="Baseline resistant infection incidence was 0.02 per patient.",
        source_title="Mock Peer-Reviewed Study",
        link="https://doi.org/10.1000/mock-amr",
        journal="Mock Med J",
        year="2024",
        status=STATUS_AI_UNCONFIRMED,
    )
    fake_fn = lambda q, u, ctx=None, **kw: AISearchResponse(
        provider="ollama",
        model="test-fake-provider",
        exact_question=q,
        candidates=[fake_cand],
        trail=[AgentStepEvent(1, "candidate_kept", "Kept 0.02 probability.", fake_cand.quote)],
        message="Verified 1 candidate.",
        model_steps_used=1,
        fetches_used=1,
    )
    monkeypatch.setattr("engine.ai_search.find_value", fake_fn)
    monkeypatch.setattr("ui.views_source_finder.find_value", fake_fn)

    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run(timeout=30)
    at.sidebar.radio(key="nav_page").set_value("Source finder").run(timeout=30)
    assert not at.exception

    # Step 1: filter cost_pct_test, apply Slide 3 ($95.81), check live headline flips to -$184.19, then Undo.
    at.selectbox(key="sf_filter_param").set_value("cost_pct_test").run(timeout=30)
    at.button(key="sf_val_cost_pct_test__slide3_cpct").click().run(timeout=30)
    assert not at.exception
    assert any("184.19" in str(m.value) for m in at.metric)

    at.button(key="sf_undo_btn").click().run(timeout=30)
    assert not at.exception
    assert any("46.56" in str(m.value) for m in at.metric)

    # Step 2 & 3: unvalidated p_amr_usual -> Run AI Source Finder -> Use this value -> check mark -> Undo.
    at.selectbox(key="sf_ai_param").set_value("p_amr_usual").run(timeout=30)
    at.button(key="sf_run_ai_btn").click().run(timeout=30)
    assert not at.exception
    assert any(STATUS_AI_UNCONFIRMED in str(m.body) for m in at.markdown)

    at.button(key="sf_use_cand_0").click().run(timeout=30)
    assert not at.exception
    df_text = "\n".join(df.value.to_string() for df in at.dataframe)
    assert STATUS_AI_CONFIRMED in df_text
    assert DISCLAIMER in "\n".join(str(c.body) for c in at.caption)

    at.button(key="sf_undo_btn").click().run(timeout=30)
    assert not at.exception
    df_after_undo = "\n".join(df.value.to_string() for df in at.dataframe)
    assert STATUS_AI_CONFIRMED not in df_after_undo
