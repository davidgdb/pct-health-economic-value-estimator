"""Automatic live integration test against the local Ollama server (no flag required).

Probes GET {PCT_AI_BASE_URL or http://127.0.0.1:3950}/api/version with a 2-second timeout.
If no local server answers, skips cleanly with a clear reason. When reachable, runs at
most 6 bounded model calls (120s timeout each) using llama3.2:latest (never loading
35B or gemma4 models) and replays recorded Europe PMC fixtures offline with zero
external internet requests.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    DEFAULT_OLLAMA_MODEL,
    MAX_AGENT_FETCHES,
    MAX_AGENT_SECONDS,
    MAX_AGENT_STEPS,
    extract_from_text,
    extract_xml_passages,
    parse_europe_pmc_json,
    probe_ollama_version,
    resolve_ollama_model,
    run_literature_agent,
    verify_quote_and_number,
)
from engine.europe_pmc import FetchFn

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
LIVE_BASE_URL = (os.environ.get("PCT_AI_BASE_URL") or "http://127.0.0.1:3950").strip().rstrip("/")
FIXED_COST_TEXT = (
    "In the US cost table the cost per ICU day was $1,893.15 and "
    "the cost per general ward day was $1,270.58 (2017 USD)."
)


@pytest.fixture(scope="module")
def live_ollama_target() -> tuple[str, str]:
    """Probe localhost Ollama with a 2s timeout; skip cleanly if offline; resolve safe model."""
    version = probe_ollama_version(LIVE_BASE_URL, timeout=2.0)
    if not version:
        pytest.skip(
            f"Local Ollama server did not answer at {LIVE_BASE_URL}/api/version within 2s."
        )
    chosen = resolve_ollama_model(LIVE_BASE_URL, DEFAULT_OLLAMA_MODEL)
    assert "35b" not in chosen.lower(), "Tests must never load 35B models."
    assert "gemma4" not in chosen.lower(), "Tests must never load gemma4."
    return LIVE_BASE_URL, chosen


def _build_offline_pmc_replay() -> tuple[FetchFn, dict[str, str], str]:
    """Return an injectable fetch_fn backed by recorded Europe PMC JSON/XML fixtures."""
    raw_1 = (FIXTURES_DIR / "europepmc_1.json").read_bytes()
    raw_2 = (FIXTURES_DIR / "europepmc_2.json").read_bytes()
    raw_3 = (FIXTURES_DIR / "europepmc_3.json").read_bytes()
    raw_xml = (FIXTURES_DIR / "pmc_fulltext_sample.xml").read_bytes()

    corpus: dict[str, str] = {}
    for blob in (raw_1, raw_2, raw_3):
        for hit in parse_europe_pmc_json(blob, max_hits=10):
            if hit.abstract_text:
                corpus[hit.paper_id] = hit.abstract_text

    xml_text = extract_xml_passages(raw_xml, ["procalcitonin", "cost", "test"])

    def _fetch(url: str, _headers: dict[str, str], _timeout: float) -> bytes:
        assert url.startswith("https://www.ebi.ac.uk/europepmc/"), f"Unexpected external URL: {url}"
        if "/fullTextXML" in url:
            return raw_xml
        low = url.lower()
        if "difficile" in low or "fidaxomicin" in low:
            return raw_3
        if "duration" in low or "adherence" in low or "meta-analysis" in low:
            return raw_2
        return raw_1

    return _fetch, corpus, xml_text


def test_live_ollama_extraction_and_replayed_agent_loop(
    live_ollama_target: tuple[str, str],
) -> None:
    """Run <= 6 live local-model calls across fixed text, recorded abstracts, and agent loop."""
    base_url, model_name = live_ollama_target
    total_model_calls = 0

    # 1. Fixed text positive extraction: ICU day cost == 1893.15 with verified verbatim quote.
    res_icu = extract_from_text(
        "What was the cost per ICU day in the US cost table?",
        "USD/day",
        FIXED_COST_TEXT,
        base_url=base_url,
        model=model_name,
        timeout=120.0,
    )
    total_model_calls += res_icu.model_steps_used
    assert res_icu.error is None, f"Unexpected Ollama error: {res_icu.error}"
    assert len(res_icu.candidates) >= 1
    assert any(abs(c.value - 1893.15) <= 0.01 for c in res_icu.candidates)
    for cand in res_icu.candidates:
        ok, reason = verify_quote_and_number(cand.value, cand.quote, FIXED_COST_TEXT)
        assert ok is True, reason

    # 2. Fixed text negative refusal: PCT test price is absent and must yield zero candidates.
    res_miss = extract_from_text(
        "What was the procalcitonin (PCT) laboratory test price per test?",
        "USD/test",
        FIXED_COST_TEXT,
        base_url=base_url,
        model=model_name,
        timeout=120.0,
    )
    total_model_calls += res_miss.model_steps_used
    assert res_miss.error is None
    assert res_miss.candidates == []

    # 3. Direct read check on recorded Europe PMC abstract #1 (UAE budget impact abstract).
    pmc_fetch, abstract_corpus, xml_passages = _build_offline_pmc_replay()
    uae_abstract = abstract_corpus["PMC13814379"]
    res_abs = extract_from_text(
        "What were the estimated cost savings per patient per year in AED for suspected sepsis in the ICU?",
        "AED/patient",
        uae_abstract,
        source_title="Recorded Europe PMC Abstract PMC13814379",
        source_link="https://doi.org/10.36469/001c.175278",
        source_year="2026",
        base_url=base_url,
        model=model_name,
        timeout=120.0,
    )
    total_model_calls += res_abs.model_steps_used
    assert res_abs.error is None
    for cand in res_abs.candidates:
        ok_abs, reason_abs = verify_quote_and_number(cand.value, cand.quote, uae_abstract)
        assert ok_abs is True, reason_abs

    # 4. Whole agent loop (bounded to max_model_steps=3 so total calls <= 6) against replayed Europe PMC.
    agent_res = run_literature_agent(
        "How many days did procalcitonin-guided therapy reduce antibiotic duration in ICU patients with sepsis?",
        "days/patient",
        base_url=base_url,
        model=model_name,
        max_model_steps=3,
        max_fetches=MAX_AGENT_FETCHES,
        max_seconds=MAX_AGENT_SECONDS,
        model_timeout=120.0,
        fetch_fn=pmc_fetch,
    )
    total_model_calls += agent_res.model_steps_used

    assert agent_res.error is None, f"Unexpected agent error: {agent_res.error}"
    assert 1 <= agent_res.model_steps_used <= 3 <= MAX_AGENT_STEPS
    assert 1 <= agent_res.fetches_used <= MAX_AGENT_FETCHES
    assert agent_res.elapsed_seconds <= MAX_AGENT_SECONDS + 5.0
    assert len(agent_res.trail) >= 2
    assert total_model_calls <= 6

    # Every kept candidate must pass the deterministic quote-and-number rule and carry an app-fetched URL.
    all_corpus_blob = "\n".join([*abstract_corpus.values(), xml_passages])
    for cand in agent_res.candidates:
        assert cand.link.startswith(
            ("https://doi.org/", "https://pubmed.ncbi.nlm.nih.gov/", "https://europepmc.org/")
        )
        paper_txt = f"{abstract_corpus.get(cand.paper_id, '')}\n{xml_passages}".strip() or all_corpus_blob
        ok_ag, reason_ag = verify_quote_and_number(cand.value, cand.quote, paper_txt)
        assert ok_ag is True, reason_ag
