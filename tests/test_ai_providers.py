"""Offline unit tests for Europe PMC fixtures, local extraction, and keyed REST hygiene.

Runs 100% offline using test-only mock functions and recorded files under tests/fixtures/.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_PROVIDER,
    EMPTY_QUESTION_MESSAGE,
    EuropePMCSource,
    NO_KEY_MESSAGE,
    NO_TEXT_MESSAGE,
    STATUS_AI_UNCONFIRMED,
    active_provider_config,
    extract_from_text,
    find_value,
    resolve_ollama_model,
    semantic_lookup_validated,
)
from engine.europe_pmc import POLITE_USER_AGENT, default_http_fetch

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FIXED_ICU_SENTENCE = (
    "In the US cost table the cost per ICU day was $1,893.15 and "
    "the cost per general ward day was $1,270.58 (2017 USD)."
)


def make_fixture_fetch() -> tuple[Any, list[str]]:
    """Build an offline Europe PMC fetch_fn replaying recorded files in tests/fixtures/."""
    f1 = (FIXTURES_DIR / "europepmc_1.json").read_bytes()
    f2 = (FIXTURES_DIR / "europepmc_2.json").read_bytes()
    f3 = (FIXTURES_DIR / "europepmc_3.json").read_bytes()
    fxml = (FIXTURES_DIR / "pmc_fulltext_sample.xml").read_bytes()
    calls: list[str] = []

    def _fetch(url: str, headers: dict[str, str], timeout: float) -> bytes:
        assert timeout <= 20.0
        assert "Accept" in headers
        calls.append(url)
        if "/fullTextXML" in url:
            return fxml
        low = url.lower()
        if "difficile" in low or "fidaxomicin" in low:
            return f3
        if "adherence" in low or "duration" in low:
            return f2
        return f1

    return _fetch, calls


def test_provider_config_and_safe_model_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify env configuration defaults and exclusion of heavy/broken models in /api/tags."""
    monkeypatch.delenv("PCT_AI_PROVIDER", raising=False)
    monkeypatch.delenv("PCT_AI_BASE_URL", raising=False)
    monkeypatch.delenv("PCT_AI_MODEL", raising=False)
    prov, url, model = active_provider_config()
    assert (prov, url, model) == (DEFAULT_PROVIDER, DEFAULT_OLLAMA_BASE_URL, DEFAULT_OLLAMA_MODEL)

    monkeypatch.setenv("PCT_AI_PROVIDER", "gemini")
    assert active_provider_config()[2] == DEFAULT_GEMINI_MODEL
    monkeypatch.delenv("PCT_AI_PROVIDER", raising=False)

    def _tags_heavy_only(_u: str, _h: dict[str, str], _t: float) -> bytes:
        return json.dumps(
            {"models": [{"name": "qwen4:35b-a3b-q4_K_M"}, {"name": "gemma4:latest"}]}
        ).encode("utf-8")

    picked = resolve_ollama_model("http://127.0.0.1:3950", "llama3.2:latest", fetch_fn=_tags_heavy_only)
    assert picked == "llama3.2:latest"
    assert "35b" not in picked and "gemma4" not in picked

    explicit = resolve_ollama_model(
        "http://127.0.0.1:3950", "qwen4:35b-a3b-q4_K_M", fetch_fn=_tags_heavy_only
    )
    assert explicit == "qwen4:35b-a3b-q4_K_M"


def test_europe_pmc_fixture_replay_headers_and_xml_doctype(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify polite User-Agent, JSON fixture parsing, malformed JSON guard, and XML DOCTYPE strip."""
    assert "student project prototype" in POLITE_USER_AGENT
    captured_ua: list[str] = []

    class _DummyResp:
        def __enter__(self) -> _DummyResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b"{}"

    def _fake_urlopen(req: Any, timeout: float = 20.0) -> _DummyResp:
        captured_ua.append(str(req.get_header("User-agent") or ""))
        return _DummyResp()

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    default_http_fetch("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=pct", {}, 5.0)
    assert captured_ua == [POLITE_USER_AGENT]

    fetch_fn, calls = make_fixture_fetch()
    pmc = EuropePMCSource(fetch_fn=fetch_fn)
    hits = pmc.search("procalcitonin cost ICU sepsis", max_hits=10)
    assert len(calls) == 1
    assert len(hits) == 3
    assert hits[0].paper_id == "PMC13814379"
    assert hits[0].url == "https://doi.org/10.36469/001c.175278"
    assert "<h4>" not in hits[0].abstract_text
    assert "494.4 AED" in hits[0].abstract_text

    passages = pmc.fetch_full_text("PMC13814379", ["procalcitonin", "cost", "test"])
    assert "$38.50 (2022 USD)" in passages
    assert "unused_entity_text" not in passages

    bad_pmc = EuropePMCSource(fetch_fn=lambda _u, _h, _t: b"not-valid-json{{{")
    assert bad_pmc.search("pct") == []


def test_ollama_extract_semantic_lookup_and_offline_errors() -> None:
    """Verify pasted-text quote verification, missing-text message, semantic lookup, and URLError."""
    empty_resp = extract_from_text("ICU day cost?", "USD/day", "   ")
    assert empty_resp.needs_source_text is True
    assert empty_resp.message == NO_TEXT_MESSAGE

    blank_q_extract = extract_from_text("   ", "USD/day", FIXED_ICU_SENTENCE)
    assert blank_q_extract.message == EMPTY_QUESTION_MESSAGE
    assert blank_q_extract.model_steps_used == 0

    blank_q_sem = semantic_lookup_validated("   ")
    assert blank_q_sem.message == EMPTY_QUESTION_MESSAGE
    assert blank_q_sem.model_steps_used == 0

    blank_q_agent = find_value("   ", "USD/day", provider="ollama")
    assert blank_q_agent.message == EMPTY_QUESTION_MESSAGE
    assert blank_q_agent.fetches_used == 0

    def _fake_extract_post(_url: str, _hdrs: dict[str, str], body: bytes, _timeout: float) -> bytes:
        req = json.loads(body.decode("utf-8"))
        assert req["stream"] is False
        assert req["format"] == "json"
        payload = {
            "message": {
                "content": json.dumps(
                    {
                        "reason": "Found ICU cost and two bad candidates to test code judge.",
                        "found": True,
                        "candidates": [
                            {"value": 1893.15, "unit": "USD/day", "quote": FIXED_ICU_SENTENCE, "year": "2017"},
                            {"value": 999.99, "unit": "USD/day", "quote": FIXED_ICU_SENTENCE, "year": "2017"},
                            {"value": 1893.15, "unit": "USD/day", "quote": "Invented sentence $1,893.15.", "year": "2017"},
                        ],
                    }
                )
            }
        }
        return json.dumps(payload).encode("utf-8")

    res = extract_from_text("Cost per ICU day?", "USD/day", FIXED_ICU_SENTENCE, post_fn=_fake_extract_post)
    assert len(res.candidates) == 1
    assert res.candidates[0].value == pytest.approx(1893.15)
    assert res.candidates[0].status == STATUS_AI_UNCONFIRMED
    assert len(res.dropped) == 2

    res_unans = extract_from_text("What is the PCT test price?", "USD/test", FIXED_ICU_SENTENCE, post_fn=_fake_extract_post)
    assert res_unans.candidates == []

    sem_res = semantic_lookup_validated(
        "Mewes 2017 PCT test cost",
        post_fn=lambda _u, _h, _b, _t: json.dumps(
            {"message": {"content": json.dumps({"hit_ids": ["cost_pct_test__mewes_cpct", "fake_id"]})}}
        ).encode("utf-8"),
    )
    assert len(sem_res.validated_hits) == 1
    assert sem_res.validated_hits[0].value == pytest.approx(49.66)

    err_res = extract_from_text(
        "ICU cost?",
        "USD/day",
        FIXED_ICU_SENTENCE,
        post_fn=lambda _u, _h, _b, _t: (_ for _ in ()).throw(urllib.error.URLError("Connection refused")),
    )
    assert err_res.error is not None and "Ollama" in err_res.error


def test_gemini_no_key_grounding_and_secret_hygiene(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify no-key prompt display, grounded link filter, malformed JSON, and secret scrubbing."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    no_key = find_value("What is German ICU PCT test cost?", "EUR/test", provider="gemini")
    assert no_key.needs_api_key is True
    assert no_key.message == NO_KEY_MESSAGE
    assert "German ICU PCT test cost" in no_key.exact_question

    dummy_secret = "placeholder-secret-value-778899"
    monkeypatch.setenv("GEMINI_API_KEY", dummy_secret)

    def _fake_gemini_post(url: str, headers: dict[str, str], _body: bytes, _timeout: float) -> bytes:
        assert dummy_secret not in url
        assert headers.get("x-goog-api-key") == dummy_secret
        resp_obj = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "candidates": [
                                            {
                                                "value": 27.22,
                                                "unit": "USD/test",
                                                "quote": "National limit for CPT 84145 procalcitonin assay is $27.22.",
                                                "source_title": "Public Fee Schedule",
                                                "year": "2025",
                                                "link": "https://example.org/fee-schedule",
                                            },
                                            {
                                                "value": 30.0,
                                                "unit": "USD/test",
                                                "quote": "Missing link candidate $30.00.",
                                                "link": "https://ungrounded.invalid/fake",
                                            },
                                        ]
                                    }
                                )
                            }
                        ]
                    },
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"uri": "https://example.org/fee-schedule", "title": "Fee Schedule"}}
                        ]
                    },
                }
            ]
        }
        return json.dumps(resp_obj).encode("utf-8")

    ok_gem = find_value("PCT fee?", "USD/test", provider="gemini", post_fn=_fake_gemini_post)
    assert len(ok_gem.candidates) == 1
    assert ok_gem.candidates[0].value == pytest.approx(27.22)
    assert len(ok_gem.dropped) == 1
    assert dummy_secret not in json.dumps(ok_gem.trail, default=str)

    err_gem = find_value(
        "PCT fee?",
        "USD/test",
        provider="gemini",
        post_fn=lambda _u, _h, _b, _t: (_ for _ in ()).throw(RuntimeError(f"Header leaked {dummy_secret}")),
    )
    assert dummy_secret not in (err_gem.error or "")
    assert dummy_secret not in json.dumps(err_gem.trail, default=str)

    empty_gem = find_value(
        "PCT fee?", "USD/test", provider="gemini", post_fn=lambda _u, _h, _b, _t: b"{}"
    )
    assert empty_gem.candidates == []
    assert "empty" in empty_gem.message.lower()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
