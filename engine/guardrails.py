"""Guardrails, verbatim quote checks, human confirmation, and undo for Source Finder.

Enforces literal quote substring verification, number-in-quote checks, plausibility
ranges, unit/currency/price-year compatibility, replace-validated warnings, and
undo state restoration using only the Python 3.12 standard library.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
import math
import re
from dataclasses import dataclass, field

from engine.model import ModelSettings, apply_stay_mode
from engine.params import (
    PARAM_BY_NAME,
    STATUS_AI_CONFIRMED,
    STATUS_AI_UNCONFIRMED,
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
)
from engine.sensitivity import active_param_unit

FALLBACK_PLAUSIBLE_BOUNDS: dict[str, tuple[float, float]] = {
    "annual_eligible_patients": (1.0, 250000.0),
    "p_amr_usual": (0.0, 0.50),
    "delta_p_cdi_ref": (0.0, 0.15),
    "delta_p_amr_ref": (0.0, 0.50),
    "cpi_med_2017": (100.0, 1000.0),
    "cpi_med_2025": (100.0, 1500.0),
}

_NUM_TOKEN_RE = re.compile(
    r"([-+]?(?:\d{1,3}(?:[,\u2009]\d{3})+|\d+)(?:\.\d+)?|\.\d+)(\s*(?:%|percent\b))?",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"\b(19\d{2}|20[0-3]\d)\b")
_PRICE_YEAR_RE = re.compile(
    r"\b(19\d{2}|20[0-3]\d)\s*(?:USD|EUR|GBP|CAD|AUD|AED|CHF|DKK|SEK|NOK|US\s*dollars?|dollars?|euros?)\b",
    re.IGNORECASE,
)
_CUR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CAD", re.compile(r"(?:\bCAD\b|CA\$|CAN\$)", re.IGNORECASE)),
    ("AUD", re.compile(r"(?:\bAUD\b|AU\$|A\$)", re.IGNORECASE)),
    ("CHF", re.compile(r"\bCHF\b", re.IGNORECASE)),
    ("DKK", re.compile(r"\bDKK\b", re.IGNORECASE)),
    ("SEK", re.compile(r"\bSEK\b", re.IGNORECASE)),
    ("NOK", re.compile(r"\bNOK\b", re.IGNORECASE)),
    ("USD", re.compile(r"(?:\bUSD\b|US\s*DOLLARS?|\$)", re.IGNORECASE)),
    ("EUR", re.compile(r"(?:\bEUR\b|\u20ac|\bEUROS?\b)", re.IGNORECASE)),
    ("GBP", re.compile(r"(?:\bGBP\b|\u00a3|\bPOUNDS?\s+STERLING\b)", re.IGNORECASE)),
    ("AED", re.compile(r"\bAED\b")),
)


@dataclass(frozen=True)
class AICandidate:
    """One external or extracted candidate value awaiting human confirmation."""

    value: float
    unit: str
    quote: str
    source_title: str
    link: str
    journal: str = ""
    year: str = ""
    price_year: str = ""
    currency: str | None = None
    paper_id: str = ""
    status: str = STATUS_AI_UNCONFIRMED


@dataclass(frozen=True)
class GuardrailReport:
    """Plausibility, unit, currency, price-year, and overwrite check for one candidate."""

    hard_valid: bool
    within_sourced_range: bool | None
    within_plausible_range: bool
    unit_compatible: bool
    currency_compatible: bool
    replaces_validated: bool
    detected_currency: str | None
    detected_price_year: str
    plausible_low: float
    plausible_high: float
    sourced_low: float | None
    sourced_high: float | None
    warnings: list[str] = field(default_factory=list)
    rejection_reason: str | None = None


@dataclass(frozen=True)
class UndoEntry:
    """Snapshot allowing one-click Undo after confirming a source override."""

    param_name: str
    previous_value: float | None
    previous_meta: dict[str, str]
    previous_stay_mode: str
    previous_adherence_locked: bool
    applied_value: float
    applied_status: str


def normalize_ws(text: str) -> str:
    """Normalize unicode thin spaces and line breaks to single ASCII spaces."""
    cleaned = text.replace("\u2009", " ").replace("\xa0", " ").replace("\u2212", "-")
    return " ".join(cleaned.split())


def verify_quote_and_number(
    value: float, quote: str, source_text: str, is_probability: bool = False
) -> tuple[bool, str]:
    """Verify that quote is literally in source_text and value appears in quote."""
    if not math.isfinite(value):
        return False, "Candidate value is not a finite number."
    raw_q = quote.strip()
    if len(raw_q) >= 2 and raw_q[0] == raw_q[-1] and raw_q[0] in ('"', "'"):
        if raw_q[1:-1].strip() in source_text:
            raw_q = raw_q[1:-1].strip()
    if len(raw_q) < 6:
        return False, "Candidate is missing a verbatim source sentence."
    if not source_text.strip():
        return False, "Source text is empty."

    if (raw_q not in source_text) and (normalize_ws(raw_q) not in normalize_ws(source_text)):
        return False, "Quoted sentence does not appear verbatim in the opened source text."

    norm_q = raw_q.replace("\u2212", "-")
    matches = list(_NUM_TOKEN_RE.finditer(norm_q))
    if not matches:
        return False, "Quoted sentence contains no numeric figure."

    tol = max(1e-6, abs(value) * 1e-4)
    for m in matches:
        tok, pct_suffix = m.group(1), m.group(2)
        try:
            num = float(tok.replace(",", "").replace("\u2009", ""))
        except ValueError:
            continue
        if abs(num - value) <= tol or (value >= 0.0 and abs(abs(num) - value) <= tol):
            return True, "Verified verbatim quote and number."
        if is_probability and pct_suffix and abs((num / 100.0) - value) <= 1e-4:
            return True, "Verified verbatim quote and percentage-to-proportion number."

    return False, f"Number {value:g} does not appear in the quoted sentence."


def detect_currency_and_year(unit: str, quote: str, pub_year: str = "") -> tuple[str | None, str]:
    """Infer currency code and price/publication year scanning quote before fallback unit."""
    unit_clean = re.sub(r"\(default\s+\d{4}\)", "", unit, flags=re.IGNORECASE)
    cur = next((code for code, pat in _CUR_PATTERNS if pat.search(quote)), None)
    if cur is None:
        cur = next((code for code, pat in _CUR_PATTERNS if pat.search(unit_clean)), None)
    py_match = _PRICE_YEAR_RE.search(quote) or _PRICE_YEAR_RE.search(unit_clean)
    q_years = _YEAR_RE.findall(quote)
    u_years = _YEAR_RE.findall(unit_clean)
    p_year = py_match.group(1) if py_match else (
        q_years[0] if q_years else (pub_year.strip() or (u_years[0] if u_years else "year not stated"))
    )
    return cur, p_year


def get_plausible_bounds(param_name: str, currency: str = "USD") -> tuple[float, float]:
    """Return (plausible_low, plausible_high) for any of the 22 model parameters."""
    spec = PARAM_BY_NAME[param_name]
    if spec.name in FALLBACK_PLAUSIBLE_BOUNDS:
        return FALLBACK_PLAUSIBLE_BOUNDS[spec.name]
    if currency == "EUR" and spec.name.startswith("cost_"):
        if spec.name == "cost_pct_test":
            return (5.0, 250.0)
        if spec.name == "cost_abx_day":
            return (5.0, 500.0)
        return (150.0, 6000.0) if spec.name in ("cost_icu_day", "cost_ward_day") else (500.0, 60000.0)
    lo = float(spec.low) if spec.low is not None else float(spec.min_value)
    hi = float(spec.high) if spec.high is not None else (float(spec.max_value) if spec.max_value is not None else 100000.0)
    return (lo, hi)


def _check_unit_category(param_name: str, candidate_unit: str) -> bool:
    """Check whether candidate_unit matches the expected physical dimension of param_name."""
    u = candidate_unit.strip().lower()
    if not u:
        return False
    spec = PARAM_BY_NAME[param_name]
    has_money = bool(
        re.search(
            r"(?:\$|€|£|\busd\b|\beur\b|\bgbp\b|\baed\b|\bcad\b|\baud\b|\bchf\b|\bdkk\b|\bsek\b|\bnok\b|\bcost\b|\bprice\b|\bfee\b|\btariff\b)",
            u,
        )
    )
    if spec.is_probability:
        if u in ("%", "percent", "percentage"):
            return False
        return (not has_money) and any(tok in u for tok in ("prob", "prop", "rate", "risk", "share", "fraction"))
    if param_name.startswith("cost_"):
        if not has_money or u.startswith(("days", "prob", "proportion", "%")):
            return False
        if param_name == "cost_pct_test":
            return not any(bad in u for bad in ("/day", "per day", "/case", "per case"))
        if param_name in ("cost_cdi_case", "cost_amr_case"):
            return not any(bad in u for bad in ("/day", "per day", "/test", "per test"))
        return not any(bad in u for bad in ("/test", "per test", "/case", "per case"))
    if has_money:
        return False
    if "days" in spec.unit:
        return ("day" in u or "los" in u or u == "d") and "patient" not in u.split("/")[0]
    if "tests" in spec.unit:
        return "test" in u or "assay" in u
    if "patients" in spec.unit:
        return any(tok in u for tok in ("patient", "case", "admission", "cohort")) and not u.startswith("day")
    if "index" in spec.unit:
        return "index" in u or "cpi" in u
    return True


def check_candidate_guardrails(
    param_name: str, value: float, candidate_unit: str, quote: str,
    settings: ModelSettings, current_value: float | None, current_status: str, pub_year: str = "",
) -> GuardrailReport:
    """Evaluate plausibility range, unit, currency, price year, and overwrite warnings."""
    spec = PARAM_BY_NAME[param_name]
    det_cur, det_year = detect_currency_and_year(candidate_unit, quote, pub_year)
    p_lo, p_hi = get_plausible_bounds(param_name, settings.currency)
    s_lo = None if (settings.currency == "EUR" and param_name.startswith("cost_")) else spec.low
    s_hi = None if (settings.currency == "EUR" and param_name.startswith("cost_")) else spec.high

    warnings: list[str] = []
    rejection: str | None = None
    if not math.isfinite(value) or value < spec.min_value:
        rejection = f"Value {value:g} is below minimum allowed {spec.min_value:g} for {spec.label}."
    elif param_name == "adherence_ref" and value <= 0.0:
        rejection = "Reference study adherence (adherence_ref) must be strictly > 0."
    elif spec.max_value is not None and value > spec.max_value:
        rejection = (
            f"Value {value:g} exceeds maximum {spec.max_value:g} for {spec.label} "
            "(proportions and probabilities must be in [0, 1])."
        )

    in_sourced: bool | None = None
    if s_lo is not None and s_hi is not None:
        in_sourced = (s_lo - 1e-9) <= value <= (s_hi + 1e-9)
        if not in_sourced:
            warnings.append(f"Outside sourced PARAMS.csv range [{s_lo:g}, {s_hi:g}] {spec.unit}.")

    in_plausible = (p_lo - 1e-9) <= value <= (p_hi + 1e-9)
    if not in_plausible and in_sourced is not False:
        warnings.append(f"Outside plausibility range [{p_lo:g}, {p_hi:g}].")

    unit_ok = _check_unit_category(param_name, candidate_unit)
    raw_pct_hit = spec.is_probability and 0.0 < value <= 1.0 and any(
        bool(m.group(2)) and abs(float(m.group(1).replace(",", "").replace("\u2009", "")) - value) <= 1e-4
        for m in _NUM_TOKEN_RE.finditer(quote.replace("\u2212", "-"))
    )
    if raw_pct_hit:
        unit_ok = False
        warnings.append(
            f"Quote states '{value:g}%' ({value / 100.0:g} as a [0, 1] proportion); verify whether {value:g} is 100x too high."
        )
    elif not unit_ok:
        warnings.append(
            f"Unit '{candidate_unit}' may not match expected unit '{active_param_unit(param_name, settings, spec.unit)}'."
        )

    cur_ok = True
    if param_name.startswith("cost_") and det_cur is not None and det_cur != settings.currency:
        cur_ok = False
        warnings.append(f"Currency mismatch: candidate cites {det_cur} while active scenario uses {settings.currency}.")

    if param_name.startswith("cost_") and det_year != "year not stated":
        expected_yr = "2019" if "slide3" in settings.preset_id else "2017"
        if settings.apply_cpi_2025 and det_year != "2017":
            warnings.append(f"Candidate price/publication year is {det_year}; 2017-to-2025 US CPI scaling is active.")
        elif settings.currency == "USD" and not settings.apply_cpi_2025 and det_year != expected_yr:
            warnings.append(f"Candidate price/publication year is {det_year} while active preset uses {expected_yr} USD.")

    replaces_val = current_value is not None and current_status in (STATUS_TEAM_FILE, STATUS_SEARCH_ONLY)
    if replaces_val:
        warnings.append(f"Replaces validated parameter ({current_value:g}, status: '{current_status}').")

    return GuardrailReport(
        hard_valid=(rejection is None), within_sourced_range=in_sourced,
        within_plausible_range=in_plausible, unit_compatible=unit_ok, currency_compatible=cur_ok,
        replaces_validated=replaces_val, detected_currency=det_cur, detected_price_year=det_year,
        plausible_low=p_lo, plausible_high=p_hi, sourced_low=s_lo, sourced_high=s_hi,
        warnings=warnings, rejection_reason=rejection,
    )


def confirm_ai_candidate(
    candidate: AICandidate, param_name: str, inputs: dict[str, float | None],
    settings: ModelSettings, meta: dict[str, dict[str, str]], undo_stack: list[UndoEntry],
    confirm_replace_validated: bool = True,
) -> tuple[dict[str, float | None], ModelSettings, dict[str, dict[str, str]]]:
    """Apply a human-confirmed AI candidate, tag provenance, and push an UndoEntry."""
    spec = PARAM_BY_NAME[param_name]
    cur_val = inputs.get(param_name)
    cur_meta = dict(meta.get(param_name, {"source": spec.source, "status": spec.status, "unit": spec.unit}))
    guard = check_candidate_guardrails(
        param_name, candidate.value, candidate.unit, candidate.quote,
        settings, cur_val, cur_meta.get("status", spec.status), pub_year=candidate.year,
    )
    if not guard.hard_valid:
        raise ValueError(guard.rejection_reason or "Candidate failed hard parameter bounds.")
    if guard.replaces_validated and not confirm_replace_validated:
        raise ValueError("Confirmation required before replacing a validated parameter value.")

    undo_stack.append(
        UndoEntry(
            param_name=param_name, previous_value=cur_val, previous_meta=cur_meta,
            previous_stay_mode=settings.stay_mode, previous_adherence_locked=settings.adherence_locked,
            applied_value=float(candidate.value), applied_status=STATUS_AI_CONFIRMED,
        )
    )

    next_inputs = dict(inputs)
    next_meta = {k: dict(v) for k, v in meta.items()}
    next_settings = settings

    year_tag = guard.detected_price_year
    raw_base = active_param_unit(param_name, settings, spec.unit)
    unit_base = re.sub(r"\s*\([^)]*\)", "", raw_base).strip()
    if param_name.startswith("cost_"):
        cur_tag = guard.detected_currency or settings.currency
        unit_label = f"{unit_base} [{cur_tag} {year_tag}]".replace(" year not stated", "").strip()
    else:
        unit_label = f"{unit_base} [{year_tag}]" if year_tag != "year not stated" else unit_base
    cite_parts = [p for p in (candidate.source_title, candidate.journal, candidate.year, candidate.link) if p]
    cite_str = " | ".join(cite_parts) if cite_parts else "User-supplied text excerpt"

    next_inputs[param_name] = float(candidate.value)
    next_meta[param_name] = {
        "source": f"{cite_str} | Quote: \"{candidate.quote[:140]}\"",
        "status": STATUS_AI_CONFIRMED,
        "unit": unit_label,
    }

    if param_name in ("delta_icu_days_ref", "delta_ward_days_ref"):
        mode_vals = apply_stay_mode(next_inputs, settings.stay_mode, is_ward_only=settings.is_ward_only)
        if abs(float(candidate.value) - float(mode_vals.get(param_name) or 0.0)) > 1e-9:
            next_settings = dataclasses.replace(next_settings, stay_mode="custom")

    if (param_name == "adherence_ref" and float(candidate.value) > 0.0) or (
        param_name == "adherence_hospital" and (next_inputs.get("adherence_ref") or 0.0) > 0.0
    ):
        next_settings = dataclasses.replace(next_settings, adherence_locked=False)

    return next_inputs, next_settings, next_meta


def undo_last_confirmation(
    inputs: dict[str, float | None], settings: ModelSettings,
    meta: dict[str, dict[str, str]], undo_stack: list[UndoEntry],
) -> tuple[dict[str, float | None], ModelSettings, dict[str, dict[str, str]], UndoEntry | None]:
    """Pop the most recent UndoEntry and restore prior value, metadata, and settings."""
    if not undo_stack:
        return dict(inputs), settings, {k: dict(v) for k, v in meta.items()}, None
    entry = undo_stack.pop()
    next_inputs = {**inputs, entry.param_name: entry.previous_value}
    next_meta = {**{k: dict(v) for k, v in meta.items()}, entry.param_name: dict(entry.previous_meta)}
    next_settings = dataclasses.replace(
        settings, stay_mode=entry.previous_stay_mode, adherence_locked=entry.previous_adherence_locked,
    )
    return next_inputs, next_settings, next_meta, entry


__all__ = [
    "AICandidate", "FALLBACK_PLAUSIBLE_BOUNDS", "GuardrailReport", "UndoEntry",
    "check_candidate_guardrails", "confirm_ai_candidate", "detect_currency_and_year",
    "get_plausible_bounds", "normalize_ws", "undo_last_confirmation", "verify_quote_and_number",
]
