# AI Source Finder Technical Notes

Draft for a student project, not medical or financial advice.

## 1. Hybrid Architecture and Unified Provider Interface

The `Source finder` workflow follows a strict three-step hybrid design using only the Python 3.12 standard library (`urllib`, `json`, `os`, `re`, `html`, `xml.etree.ElementTree`, `time`):

1. **Step 1 (Validated Catalog, Offline, Always On)**: `engine/source_finder.py` searches all 70 traced entries shipped from `PARAMS.csv`, `params_traced.csv`, and `input/` across parameter names, clinical/economic synonyms, units, studies, and active currency (`USD` vs `EUR`). Opening `app.py` and `Source finder` makes zero network or localhost calls until the user clicks `Run AI Source Finder`.
2. **Step 2 (External Literature & AI Search)**: `find_value(question, unit, context)` in `engine/ai_search.py` guards against blank questions immediately and routes via `PCT_AI_PROVIDER` between:
   - `"ollama"` (default): local model via `engine/ai_ollama.py`, `engine/ai_extract.py`, `engine/ai_agent.py`, `engine/ai_agent_tools.py`, and `engine/europe_pmc.py`.
   - `"gemini"` (optional keyed REST path): HTTPS web-grounded search behind `GEMINI_API_KEY`.
3. **Step 3 (Deterministic Code Judge + Human Confirmation)**: Code verifies quotes, numbers, URLs, plausibility bounds, units, currencies (`USD`, `EUR`, `GBP`, `CAD`, `AUD`, `AED`, `CHF`, `DKK`, `SEK`, `NOK`), and price years (`engine/guardrails.py`). No candidate touches the model until a person clicks `Use this value`. Confirmed entries carry status `AI-found, confirmed by user, not peer-checked` across UI tables, CSV exports, and one-page PDF reports, with one-click `Undo`.

## 2. API Formats Confirmed by Documentation Search

### 2.1 Local `ollama` Native REST API (`engine/ai_ollama.py`, `engine/ai_agent.py`)
- **Base URL (`PCT_AI_BASE_URL`)**: Defaults to `http://127.0.0.1:11434`. Only during live unmocked user-triggered calls when `PCT_AI_BASE_URL` is unset and `:11434` is closed, `resolve_live_ollama_url` checks `http://127.0.0.1:3950/api/version` (`0.5s` timeout) so local port-3950 servers also connect automatically.
- **Health and Model Discovery**:
  - `GET {base_url}/api/version` returns `{"version": "..."}` (used with a `2.0s` timeout in `tests/test_ai_live.py`).
  - `GET {base_url}/api/tags` returns `{"models": [{"name": "llama3.2:latest", "model": "llama3.2:latest", ...}]}`.
- **Model Selection (`PCT_AI_MODEL`)**: Defaults to `llama3.2:latest`. If the configured model is absent from `/api/tags`, `resolve_ollama_model` selects a lightweight installed fallback while excluding `gemma4` and large `32b`/`35b`/`70b`/`embed` models (such as `qwen4:35b-a3b-q4_K_M`, which needs 36 GB RAM and is used only when explicitly requested via `PCT_AI_MODEL`).
- **Chat Endpoint (`POST {base_url}/api/chat`)**:
  - Sends `{"model": model, "messages": [...], "stream": false, "options": {"temperature": 0.0}}` (`120s` timeout).
  - Structured JSON extraction and semantic catalog matching set `"format": "json"` and parse `response["message"]["content"]`.
  - Agent tool calling passes `"tools": [{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}]` and reads `response["message"]["tool_calls"][*]["function"]`, appending `{"role": "tool", "tool_name": name, "content": json_obs}`. If a model returns `HTTP 400` on native `tools`, the agent switches cleanly to JSON-plan mode without burning a step.

### 2.2 Europe PMC Literature REST API (`engine/europe_pmc.py`)
- **Search**: `GET https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=...&format=json&resultType=core&pageSize=10` (`20s` timeout, sequential requests only, `User-Agent: PCT-Value-Estimator/1.0 (student project prototype)`).
- **Open-Access Full Text**: `GET https://www.ebi.ac.uk/europepmc/webservices/rest/{PMCID}/fullTextXML`. Strips `<!DOCTYPE ... [...]>` and `<!ENTITY ...>` declarations before `ET.fromstring` and keeps keyword-matched passages (`<= 3,600` chars).
- **App-Verified Links Only**: `judge_candidates` assigns canonical `https://doi.org/...`, `https://pubmed.ncbi.nlm.nih.gov/...`, or `https://europepmc.org/articles/...` links built from Europe PMC identifiers, ignoring any URL written by the model.

### 2.3 Optional Keyed REST Web Grounding (`PCT_AI_PROVIDER=gemini`)
- **Endpoint**: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key` header read solely from `os.environ.get("GEMINI_API_KEY")` (default model `gemini-2.5-flash`).
- **Payload**: Passes `{"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0.1}}` without setting `responseMimeType: "application/json"` (which returns `HTTP 400 INVALID_ARGUMENT` on 2.0 and early 2.5 model tiers when combined with `google_search`).
- **Grounded Link Check and Secret Scrubbing**: Candidate links must match `candidates[0].groundingMetadata.groundingChunks[*].web.uri` when grounding chunks are present. API keys are never stored, logged, or echoed in error strings.

## 3. Agent Loop Limits, Fallbacks, and Plain Next-Step Messages

- Exposes 5 tools: `lookup_validated(term)`, `search_literature(query)`, `open_abstract(id)`, `open_full_text(id)`, and `finish(candidates)`.
- Enforces hard caps per question: at most **4 model steps**, **8 Europe PMC fetches**, and **90 seconds** wall-clock time.
- If `llama3.2:latest` produces an unusable plan or reaches its final step without a verified candidate, `_run_fixed_fallback` runs one deterministic keyword search, opens the top 5 abstracts, and extracts structured JSON verified by `verify_quote_and_number`.
- Every empty or error state (blank question, no Step 2 run yet, missing API key, empty pasted text, unreachable local server, HTTP error, offline literature API, zero search hits, zero verified quotes, or hard domain rejection) tells the user plainly what action to take next.

## 4. What Automated Checks Cover vs What Requires Manual Internet Testing

- **Tested automatically in `pytest`**: Offline startup (`+$46.56/patient`, `44.6%` break-even), validated catalog searches, guardrails, quote/number/percentage/currency checks, CSV/PDF export tags, Undo, mocked agent/local/keyed-REST error paths (`tests/test_source_finder.py`, `tests/test_ai_providers.py`, `tests/test_ai_agent.py`), and live `llama3.2:latest` inference on `http://127.0.0.1:3950` replaying recorded Europe PMC fixtures (`tests/test_ai_live.py`, `<= 6` model calls).
- **Cannot run in offline automated checks**: Live external HTTPS requests to `www.ebi.ac.uk` (Europe PMC) and `generativelanguage.googleapis.com` (`GEMINI_API_KEY`), because the automated test sandbox blocks external internet. See `MANUAL_TEST.md` for the one-command, three-click live verification.
