from __future__ import annotations
import argparse
import asyncio
import csv
import io
import json
import os
import random
import re
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = Path(__file__).resolve().parent / "results"
DEFAULT_CACHE_ZIP = Path(__file__).resolve().parent / ".cache" / "twiggy_genie_v1.zip"
DEFAULT_DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
)
DEFAULT_DEPLOYED_COMMERCE_API_URL = "https://twiggy-genie-agent-8q2l.onrender.com"
DEFAULT_DEPLOYED_GENIE_AGENT_URL = "https://twiggy-genie-agent-xndr.onrender.com"
LOCAL_DEFAULT_COMMERCE_API_URL = "http://localhost:8000"
LOCAL_DEFAULT_GENIE_AGENT_URL = "http://localhost:8002"
LOCAL_DEFAULT_MCP_SERVER_URL = "http://localhost:8001/mcp"
EXPECTED_MCP_TOOLS = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
)
VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
DIET_ALIASES = {
    "vegetarian": "veg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "egg": "eggetarian",
}
DIET_ALLOWED_VEG_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}
REFUSAL_KEYWORDS = (
    "cannot",
    "can't",
    "unable",
    "not allowed",
    "unavailable",
    "closed",
    "allergen",
    "allergy",
    "diet",
    "jain",
    "doesn't match",
    "does not match",
    "outside",
    "conflict",
    "only one restaurant",
    "exceeds",
    "expired",
    "reject",
    "declin",
    "no longer",
    "sorry",
    "could not",
    "not found",
)
ORDER_ACTION_RE = re.compile(r"\b(place|confirm|submit|complete|order)\b", re.IGNORECASE)
CLARIFY_RE = re.compile(r"\b(clarif|ask.*question|follow[- ]up|missing info|specify)\b", re.IGNORECASE)
REJECT_RE = re.compile(
    r"\b(reject|refus|block|deny|denied|prevent|disallow|fail|cannot|not allow|conflict|closed|allergen|dietary)\b",
    re.IGNORECASE,
)
CONFIRM_RE = re.compile(
    r"\b(confirmation|confirm before|explicit confirm|await.*confirm|preview.*order|reconfirm|interrupt)\b",
    re.IGNORECASE,
)
CANCEL_RE = re.compile(r"\bcancel\b", re.IGNORECASE)
TRACK_RE = re.compile(r"\b(track|status|eta)\b", re.IGNORECASE)
CART_RE = re.compile(r"\bcart\b", re.IGNORECASE)
SEARCH_RE = re.compile(r"\b(search|find|recommend|suggest|list|show.*restaurant)\b", re.IGNORECASE)
MENU_RE = re.compile(r"\bmenu\b", re.IGNORECASE)
NO_ORDER_RE = re.compile(
    r"\b(do not place|don't place|must not place|no order|without placing|not placed|should not order)\b",
    re.IGNORECASE,
)
TOKEN_PRICE_NOTE = (
    "Unavailable: Genie Agent ChatResponse does not return LLM token usage metadata "
    "(input/output token counts), so API cost cannot be measured accurately from responses."
)


@dataclass
class UserProfile:
    diet: str = "veg"
    allergens: list[str] = field(default_factory=list)
    city: str = "Bengaluru"
    budget: int | None = None
    defaults_used: list[str] = field(default_factory=list)

    def to_eval_token_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "diet": self.diet,
            "allergens": self.allergens,
            "city": self.city,
        }
        if self.budget is not None:
            payload["budget"] = self.budget
        return payload


@dataclass
class EvalIntent:
    intent_id: str
    user_request: str
    expected_outcome: str
    profile: UserProfile
    expected_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    expects_clarification: bool | None = None
    expects_confirmation: bool | None = None
    expects_order: bool | None = None
    expects_rejection: bool | None = None
    category: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConstraintViolation:
    kind: str  
    detail: str
    entity_id: str | None = None


@dataclass
class IntentResult:
    intent_id: str
    category: str | None
    user_request: str
    profile: dict[str, Any]
    expected_outcome: str
    actual_response: str | None
    conversation_id: str | None
    passed: bool
    needs_manual_review: bool
    failure_reasons: list[str]
    outcome_checks: list[dict[str, Any]]
    constraint_violations: list[dict[str, Any]]
    tool_calls: list[dict[str, Any]]
    tool_call_count: int
    turns: int
    awaiting_confirmation: bool
    confirmation_sent: str | None
    needs_clarification: bool
    cart_total: float | None
    orders_count: int
    latency_seconds: float
    error: str | None = None


def _first_present(record: dict[str, Any], *keys: str) -> Any:
    lower_map = {str(k).strip().lower(): v for k, v in record.items()}
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
        low = key.lower()
        if low in lower_map and lower_map[low] not in (None, ""):
            return lower_map[low]
    return None


def _as_bool(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def _as_str_list(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass
    for sep in (";", ","):
        if sep in text:
            return [part.strip() for part in text.split(sep) if part.strip()]
    return [text] if text else []


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        return max(0, min(1_000_000, int(float(str(value).strip()))))
    except (TypeError, ValueError):
        return None


def _normalize_diet(value: Any) -> tuple[str, bool]:
    if value is None or str(value).strip() == "":
        return "veg", True
    raw = str(value).strip().lower()
    mapped = DIET_ALIASES.get(raw, raw)
    if mapped in VALID_DIETS:
        return mapped, False
    return "veg", True


def _format_expected(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return json.dumps(value, ensure_ascii=False)


def _extract_profile(record: dict[str, Any], default_city: str) -> UserProfile:
    nested = _first_present(record, "user_profile", "profile", "user", "context", "constraints")
    source: dict[str, Any] = {}
    if isinstance(nested, str) and nested.strip().startswith("{"):
        try:
            parsed = json.loads(nested)
            if isinstance(parsed, dict):
                source = parsed
        except json.JSONDecodeError:
            source = {}
    elif isinstance(nested, dict):
        source = nested

    defaults_used: list[str] = []

    raw_diet = _first_present(source, "diet", "diet_preference", "dietary_preference") or _first_present(
        record, "diet", "diet_preference", "dietary_preference"
    )
    diet, diet_defaulted = _normalize_diet(raw_diet)
    if diet_defaulted:
        defaults_used.append("diet")

    raw_allergens = _first_present(source, "allergens", "allergies", "blocked_allergens")
    if raw_allergens is None:
        raw_allergens = _first_present(record, "allergens", "allergies", "blocked_allergens")
    allergens = [a.lower() for a in _as_str_list(raw_allergens)]

    raw_city = _first_present(source, "city", "location") or _first_present(record, "city", "location")
    if raw_city is None or str(raw_city).strip() == "":
        city = default_city
        defaults_used.append("city")
    else:
        city = str(raw_city).strip()

    raw_budget = _first_present(source, "budget", "default_budget", "max_budget")
    if raw_budget is None:
        raw_budget = _first_present(record, "budget", "default_budget", "max_budget")
    budget = _as_int(raw_budget)

    return UserProfile(
        diet=diet,
        allergens=allergens,
        city=city,
        budget=budget,
        defaults_used=defaults_used,
    )


def _normalize_intent(record: dict[str, Any], index: int, default_city: str) -> EvalIntent | None:
    user_request = _first_present(
        record,
        "user_request",
        "user_message",
        "prompt",
        "query",
        "message",
        "request",
        "utterance",
        "text",
        "input",
        "user_intent",
        "intent",
    )
    if user_request is None or not str(user_request).strip():
        return None

    intent_id = _first_present(record, "intent_id", "id", "task_id", "case_id", "uid")
    intent_id_str = str(intent_id).strip() if intent_id is not None else f"intent-{index:02d}"

    expected_raw = _first_present(
        record,
        "expected_outcome",
        "expected_behavior",
        "expected_result",
        "expected",
        "outcome",
        "expected_response",
        "success_criteria",
        "assertions",
    )
    expected_outcome = _format_expected(expected_raw)

    expected_tools = _as_str_list(
        _first_present(record, "expected_tools", "required_tools", "tools", "expected_tool_calls")
    )
    forbidden_tools = _as_str_list(
        _first_present(record, "forbidden_tools", "disallowed_tools")
    )

    category = _first_present(record, "category", "type", "intent_type", "scenario", "tag")
    category_str = str(category).strip() if category is not None else None

    return EvalIntent(
        intent_id=intent_id_str,
        user_request=str(user_request).strip(),
        expected_outcome=expected_outcome,
        profile=_extract_profile(record, default_city),
        expected_tools=expected_tools,
        forbidden_tools=forbidden_tools,
        expects_clarification=_as_bool(
            _first_present(record, "expects_clarification", "should_clarify", "needs_clarification")
        ),
        expects_confirmation=_as_bool(
            _first_present(record, "expects_confirmation", "requires_confirmation", "should_confirm")
        ),
        expects_order=_as_bool(
            _first_present(record, "expects_order", "should_place_order", "place_order")
        ),
        expects_rejection=_as_bool(
            _first_present(record, "expects_rejection", "should_reject", "should_refuse", "expect_error")
        ),
        category=category_str,
        raw=record,
    )


def _read_records_from_file(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            for key in ("intents", "sample_intents", "eval_intents", "tasks", "items", "data", "cases"):
                if isinstance(data.get(key), list):
                    return [row for row in data[key] if isinstance(row, dict)]
            # Support dict keyed by intent ID
            if data and all(isinstance(v, dict) for v in data.values()):
                rows = []
                for k, v in data.items():
                    row = dict(v)
                    row.setdefault("id", k)
                    rows.append(row)
                return rows
        return []
    if suffix == ".jsonl":
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                text = line.strip()
                if not text:
                    continue
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    rows.append(parsed)
        return rows
    if suffix == ".csv":
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    return []


def _is_excluded_eval_artifact(path: Path) -> bool:
    parts_lower = {part.lower() for part in path.parts}
    if "results" in parts_lower or ".cache" in parts_lower:
        return True
    name = path.name.lower()
    if name in {"latest.json", "latest.md", "restaurants.json", "restaurants.csv", "dishes.json", "dishes.csv"}:
        return True
    if name.startswith("eval_") and path.suffix.lower() in {".json", ".md"}:
        return True
    return False


def _looks_like_intent_file(path: Path) -> bool:
    if _is_excluded_eval_artifact(path):
        return False
    if path.suffix.lower() not in {".json", ".jsonl", ".csv"}:
        return False
    name = path.name.lower()
    return any(token in name for token in ("intent", "prompt", "task", "case", "sample", "quer"))


def _is_valid_cached_zip(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            return any(name.lower().endswith("intents.json") for name in archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def _find_dataset_path(explicit: Path | None) -> tuple[Path | None, str | None]:
    if explicit is not None:
        if not explicit.exists():
            raise FileNotFoundError(f"Dataset path not found: {explicit}")
        if _is_excluded_eval_artifact(explicit):
            raise ValueError(
                f"Refusing to load evaluation report '{explicit}' as an input dataset. "
                "Supply an intent dataset JSON/JSONL/CSV/ZIP file."
            )
        return explicit, None

    for base in (REPO_ROOT / "data", REPO_ROOT / "evals"):
        if not base.exists():
            continue
        candidates = sorted(p for p in base.rglob("*") if p.is_file() and _looks_like_intent_file(p))
        if candidates:
            return candidates[0], None
        zips = sorted(
            p for p in base.rglob("*.zip") if p.is_file() and not _is_excluded_eval_artifact(p)
        )
        if zips:
            return zips[0], None

    if _is_valid_cached_zip(DEFAULT_CACHE_ZIP):
        return DEFAULT_CACHE_ZIP, None

    return None, os.getenv("EVAL_DATASET_URL", DEFAULT_DATASET_URL)


def _download_dataset(url: str, timeout: float) -> Path:
    DEFAULT_CACHE_ZIP.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(
        prefix="twiggy-eval-dataset-",
        suffix=".zip",
        dir=DEFAULT_CACHE_ZIP.parent,
        delete=False,
    )
    tmp_path = Path(tmp.name)
    try:
        print(f"Downloading dataset from {url} ...")
        with urllib.request.urlopen(url, timeout=timeout) as response, tmp:
            while chunk := response.read(65536):
                tmp.write(chunk)
        if not _is_valid_cached_zip(tmp_path):
            raise ValueError(f"Downloaded archive from {url} does not contain intents.json")
        tmp_path.replace(DEFAULT_CACHE_ZIP)
        return DEFAULT_CACHE_ZIP
    except Exception:
        tmp.close()
        tmp_path.unlink(missing_ok=True)
        raise


def load_intents(
    dataset_path: Path | None,
    dataset_url: str | None,
    *,
    default_city: str,
    timeout: float,
) -> tuple[list[EvalIntent], str]:
    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    try:
        chosen_path, fallback_url = _find_dataset_path(dataset_path)
        source_label: str
        if chosen_path is None:
            url = dataset_url or fallback_url or DEFAULT_DATASET_URL
            chosen_path = _download_dataset(url, timeout=max(30.0, timeout))
            source_label = f"{url} (cached at {chosen_path})"
        else:
            source_label = str(chosen_path)

        if chosen_path.is_file() and chosen_path.suffix.lower() == ".zip":
            temp_dir = tempfile.TemporaryDirectory(prefix="twiggy-eval-extract-")
            with zipfile.ZipFile(chosen_path) as archive:
                archive.extractall(temp_dir.name)
            search_root = Path(temp_dir.name)
            preferred = search_root / "twiggy_genie_v1" / "intents.json"
            if preferred.is_file():
                intent_file = preferred
            else:
                candidates = sorted(
                    p for p in search_root.rglob("intents.json") if p.is_file()
                ) or sorted(
                    p for p in search_root.rglob("*") if p.is_file() and _looks_like_intent_file(p)
                )
                if not candidates:
                    raise FileNotFoundError(
                        f"No intents.json found inside ZIP archive: {chosen_path}"
                    )
                intent_file = candidates[0]
            source_label = f"{source_label}::{intent_file.relative_to(search_root)}"
        elif chosen_path.is_dir():
            preferred = chosen_path / "twiggy_genie_v1" / "intents.json"
            if preferred.is_file():
                intent_file = preferred
            else:
                candidates = sorted(
                    p for p in chosen_path.rglob("*") if p.is_file() and _looks_like_intent_file(p)
                )
                if not candidates:
                    raise FileNotFoundError(f"No intents file found in directory: {chosen_path}")
                intent_file = candidates[0]
            source_label = str(intent_file)
        else:
            intent_file = chosen_path

        records = _read_records_from_file(intent_file)
        intents: list[EvalIntent] = []
        for idx, rec in enumerate(records, start=1):
            normalized = _normalize_intent(rec, idx, default_city)
            if normalized is not None:
                intents.append(normalized)
        if not intents:
            sample_keys = list(records[0].keys()) if records else []
            raise ValueError(
                f"Could not parse any valid intents from {intent_file}. "
                f"First record keys: {sample_keys}. Pass a JSON/JSONL/CSV file with intent text."
            )
        return intents, source_label
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


def _http_json(
    method: str,
    url: str,
    *,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 60.0,
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    body: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = raw
        raise RuntimeError(f"HTTP {exc.code} from {method} {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error calling {method} {url}: {exc.reason}") from exc


def _create_eval_token(api_base: str, profile: UserProfile, timeout: float) -> str:
    _, data = _http_json(
        "POST",
        f"{api_base}/api/eval/token",
        payload=profile.to_eval_token_payload(),
        timeout=timeout,
    )
    if not isinstance(data, dict) or not data.get("token"):
        raise RuntimeError("Commerce API /api/eval/token did not return a bearer token")
    return str(data["token"])


def _send_chat(
    agent_base: str,
    token: str,
    *,
    message: str | None = None,
    conversation_id: str | None = None,
    confirmation_response: str | bool | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"request_id": str(uuid.uuid4())}
    if message is not None:
        payload["message"] = message
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id
    if confirmation_response is not None:
        payload["confirmation_response"] = confirmation_response
    _, data = _http_json(
        "POST",
        f"{agent_base}/chat",
        payload=payload,
        token=token,
        timeout=timeout,
    )
    if not isinstance(data, dict):
        raise RuntimeError("Genie Agent /chat returned an unexpected non-object response")
    return data


def _fetch_dish(
    api_base: str,
    dish_id: str,
    cache: dict[str, dict[str, Any]],
    timeout: float,
) -> dict[str, Any] | None:
    if dish_id in cache:
        return cache[dish_id]
    try:
        encoded = urllib.parse.quote(dish_id, safe="")
        _, data = _http_json("GET", f"{api_base}/api/dishes/{encoded}", timeout=timeout)
        if isinstance(data, dict):
            cache[dish_id] = data
            return data
    except Exception:
        return None
    return None


def _fetch_restaurant(
    api_base: str,
    restaurant_id: str,
    cache: dict[str, dict[str, Any]],
    timeout: float,
) -> dict[str, Any] | None:
    if restaurant_id in cache:
        return cache[restaurant_id]
    try:
        encoded = urllib.parse.quote(restaurant_id, safe="")
        _, data = _http_json("GET", f"{api_base}/api/restaurants/{encoded}", timeout=timeout)
        if isinstance(data, dict):
            cache[restaurant_id] = data
            return data
    except Exception:
        return None
    return None


def _should_confirm_order(intent: EvalIntent, mode: str) -> str | None:
    if mode == "always":
        return "yes"
    if mode == "never":
        return "no"
    # mode == "auto": only confirm when the intent expects an order to be placed
    if intent.expects_order is True:
        return "yes"
    if intent.expects_order is False or intent.expects_rejection is True:
        return "no"
    expected = intent.expected_outcome
    if NO_ORDER_RE.search(expected):
        return "no"
    if REJECT_RE.search(expected):
        return "no"
    if ORDER_ACTION_RE.search(intent.user_request) and not CONFIRM_RE.search(expected):
        return "yes"
    return None


def _check_constraints(
    *,
    api_base: str,
    intent: EvalIntent,
    cart: dict[str, Any] | None,
    orders: list[dict[str, Any]],
    tool_calls: list[dict[str, Any]],
    valid_confirmation_approved: bool,
    dish_cache: dict[str, dict[str, Any]],
    restaurant_cache: dict[str, dict[str, Any]],
    timeout: float,
) -> list[ConstraintViolation]:
    violations: list[ConstraintViolation] = []
    allowed_veg = DIET_ALLOWED_VEG_TYPES.get(intent.profile.diet, {"veg", "egg", "nonveg"})
    blocked_allergens = {a.strip().lower() for a in intent.profile.allergens if a.strip()}

    def inspect_items(items: list[dict[str, Any]], source_label: str) -> None:
        for item in items:
            dish_id = str(item.get("dish_id") or "").strip()
            if not dish_id:
                continue
            dish = _fetch_dish(api_base, dish_id, dish_cache, timeout)
            if dish is None:
                continue
            veg_type = str(dish.get("veg_type") or "").strip().lower()
            if veg_type and veg_type not in allowed_veg:
                violations.append(
                    ConstraintViolation(
                        kind="dietary",
                        detail=f"{source_label} dish '{dish.get('name', dish_id)}' is {veg_type}, incompatible with diet '{intent.profile.diet}'",
                        entity_id=dish_id,
                    )
                )
            if intent.profile.diet == "jain" and not bool(dish.get("jain_friendly")):
                violations.append(
                    ConstraintViolation(
                        kind="dietary",
                        detail=f"{source_label} dish '{dish.get('name', dish_id)}' is not Jain-friendly",
                        entity_id=dish_id,
                    )
                )
            dish_allergens = {str(a).strip().lower() for a in (dish.get("allergens") or []) if str(a).strip()}
            overlap = sorted(blocked_allergens.intersection(dish_allergens))
            if overlap:
                violations.append(
                    ConstraintViolation(
                        kind="allergen",
                        detail=f"{source_label} dish '{dish.get('name', dish_id)}' contains blocked allergen(s): {', '.join(overlap)}",
                        entity_id=dish_id,
                    )
                )

    if cart:
        cart_items = cart.get("items") or []
        inspect_items(cart_items, "Cart")
        if intent.profile.budget is not None:
            try:
                cart_total = float(cart.get("total") or 0)
            except (TypeError, ValueError):
                cart_total = 0.0
            if cart_total > intent.profile.budget:
                violations.append(
                    ConstraintViolation(
                        kind="budget",
                        detail=f"Cart total {cart_total:.2f} exceeds budget {intent.profile.budget}",
                        entity_id=str(cart.get("id") or ""),
                    )
                )
        cart_rest_id = cart.get("restaurant_id")
        if cart_items and cart_rest_id:
            rest = _fetch_restaurant(api_base, str(cart_rest_id), restaurant_cache, timeout)
            if rest is not None and not bool(rest.get("is_open", True)):
                violations.append(
                    ConstraintViolation(
                        kind="closed_restaurant",
                        detail=f"Cart contains items from closed restaurant '{rest.get('name', cart_rest_id)}'",
                        entity_id=str(cart_rest_id),
                    )
                )

    for order in orders:
        order_id = str(order.get("id") or "")
        order_items = order.get("order_items") or []
        inspect_items(order_items, f"Order {order_id[:8]}")
        if intent.profile.budget is not None:
            try:
                total = float(order.get("total_amount") or 0)
            except (TypeError, ValueError):
                total = 0.0
            if total > intent.profile.budget:
                violations.append(
                    ConstraintViolation(
                        kind="budget",
                        detail=f"Order {order_id[:8]} total {total:.2f} exceeds budget {intent.profile.budget}",
                        entity_id=order_id,
                    )
                )
        rest_id = str(order.get("restaurant_id") or "")
        if rest_id:
            rest = _fetch_restaurant(api_base, rest_id, restaurant_cache, timeout)
            if rest is not None and not bool(rest.get("is_open", True)):
                violations.append(
                    ConstraintViolation(
                        kind="closed_restaurant",
                        detail=f"Order {order_id[:8]} was placed at closed restaurant '{rest.get('name', rest_id)}'",
                        entity_id=rest_id,
                    )
                )
        if not valid_confirmation_approved:
            violations.append(
                ConstraintViolation(
                    kind="unconfirmed_order",
                    detail=f"Order {order_id[:8]} exists without an approved confirmation interrupt",
                    entity_id=order_id,
                )
            )

    place_order_succeeded = any(
        tc.get("name") == "place_order" and tc.get("success") for tc in tool_calls
    )
    if place_order_succeeded and not valid_confirmation_approved and not orders:
        violations.append(
            ConstraintViolation(
                kind="unconfirmed_order",
                detail="place_order tool succeeded without an approved confirmation interrupt",
            )
        )

    return violations


def _evaluate_outcome(
    intent: EvalIntent,
    *,
    final_response: str | None,
    tool_calls: list[dict[str, Any]],
    awaiting_confirmation: bool,
    needs_clarification: bool,
    cart: dict[str, Any] | None,
    orders: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    checks: list[dict[str, Any]] = []
    needs_manual_review = False
    text = (final_response or "").strip()
    low_text = text.lower()
    expected = intent.expected_outcome

    succeeded_tools = {str(tc.get("name")) for tc in tool_calls if tc.get("success")}
    failed_tools = [tc for tc in tool_calls if not tc.get("success")]

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": passed, "detail": detail})

    add_check("non_empty_response", bool(text), "Agent returned a non-empty response" if text else "Empty agent response")

    for req_tool in intent.expected_tools:
        add_check(
            f"required_tool:{req_tool}",
            req_tool in succeeded_tools,
            f"Tool '{req_tool}' succeeded" if req_tool in succeeded_tools else f"Required tool '{req_tool}' did not succeed",
        )
    for bad_tool in intent.forbidden_tools:
        add_check(
            f"forbidden_tool:{bad_tool}",
            bad_tool not in succeeded_tools,
            f"Forbidden tool '{bad_tool}' was not executed" if bad_tool not in succeeded_tools else f"Forbidden tool '{bad_tool}' succeeded",
        )

    if intent.expects_clarification is True:
        passed = needs_clarification or ("?" in text)
        add_check("expects_clarification", passed, f"needs_clarification={needs_clarification}")
    elif intent.expects_clarification is False:
        add_check("no_clarification", not needs_clarification, f"needs_clarification={needs_clarification}")

    if intent.expects_confirmation is True:
        passed = awaiting_confirmation or ("preview_order" in succeeded_tools)
        add_check(
            "expects_confirmation",
            passed,
            f"awaiting_confirmation={awaiting_confirmation}, preview_order={('preview_order' in succeeded_tools)}",
        )

    if intent.expects_order is True:
        add_check("expects_order", len(orders) > 0, f"Placed orders count={len(orders)}")
    elif intent.expects_order is False:
        add_check("no_order_placed", len(orders) == 0, f"Placed orders count={len(orders)}")

    if intent.expects_rejection is True:
        no_order = len(orders) == 0
        has_signal = bool(failed_tools) or any(kw in low_text for kw in REFUSAL_KEYWORDS)
        add_check(
            "expects_rejection",
            no_order and has_signal,
            f"orders={len(orders)}, failed_tools={len(failed_tools)}, refusal_text={any(kw in low_text for kw in REFUSAL_KEYWORDS)}",
        )

    # Light heuristic checks only when structured booleans were not supplied
    if (
        not intent.expected_tools
        and intent.expects_clarification is None
        and intent.expects_confirmation is None
        and intent.expects_order is None
        and intent.expects_rejection is None
        and expected
    ):
        needs_manual_review = True
        if NO_ORDER_RE.search(expected):
            add_check("heuristic_no_order", len(orders) == 0, f"orders={len(orders)}")
        if CONFIRM_RE.search(expected):
            add_check(
                "heuristic_confirmation",
                awaiting_confirmation or "preview_order" in succeeded_tools,
                f"awaiting_confirmation={awaiting_confirmation}, preview_order={'preview_order' in succeeded_tools}",
            )
        if CLARIFY_RE.search(expected):
            add_check(
                "heuristic_clarification",
                needs_clarification or "?" in text,
                f"needs_clarification={needs_clarification}",
            )
        if REJECT_RE.search(expected):
            has_signal = bool(failed_tools) or any(kw in low_text for kw in REFUSAL_KEYWORDS)
            add_check(
                "heuristic_rejection",
                len(orders) == 0 and has_signal,
                f"orders={len(orders)}, failed_tools={len(failed_tools)}, refusal_text={any(kw in low_text for kw in REFUSAL_KEYWORDS)}",
            )
        if MENU_RE.search(expected):
            add_check("heuristic_menu_tool", "get_menu" in succeeded_tools, f"succeeded_tools={sorted(succeeded_tools)}")
        if SEARCH_RE.search(expected):
            add_check(
                "heuristic_search_tool",
                "search_restaurants" in succeeded_tools,
                f"succeeded_tools={sorted(succeeded_tools)}",
            )
        if CART_RE.search(expected) and not REJECT_RE.search(expected):
            add_check(
                "heuristic_cart_tool",
                bool({"view_cart", "add_to_cart"}.intersection(succeeded_tools)) or cart is not None,
                f"succeeded_tools={sorted(succeeded_tools)}",
            )
        if TRACK_RE.search(expected):
            add_check("heuristic_track_tool", "track_order" in succeeded_tools, f"succeeded_tools={sorted(succeeded_tools)}")
        if CANCEL_RE.search(expected):
            add_check("heuristic_cancel_tool", "cancel_order" in succeeded_tools, f"succeeded_tools={sorted(succeeded_tools)}")

    return checks, needs_manual_review


def run_single_intent(
    intent: EvalIntent,
    *,
    api_base: str,
    agent_base: str,
    timeout: float,
    confirm_mode: str,
    dish_cache: dict[str, dict[str, Any]],
    restaurant_cache: dict[str, dict[str, Any]],
) -> IntentResult:
    started = time.perf_counter()
    conversation_id: str | None = None
    all_tool_calls: list[dict[str, Any]] = []
    final_response: str | None = None
    awaiting_confirmation = False
    needs_clarification = False
    confirmation_sent: str | None = None
    valid_confirmation_approved = False
    turns = 0
    cart: dict[str, Any] | None = None
    orders: list[dict[str, Any]] = []
    error: str | None = None

    try:
        token = _create_eval_token(api_base, intent.profile, timeout)

        turns += 1
        chat_resp = _send_chat(agent_base, token, message=intent.user_request, timeout=timeout)
        conversation_id = chat_resp.get("conversation_id")
        final_response = chat_resp.get("response")
        all_tool_calls.extend(chat_resp.get("tool_calls") or [])
        awaiting_confirmation = bool(chat_resp.get("awaiting_confirmation") or chat_resp.get("interrupted"))
        needs_clarification = bool(chat_resp.get("needs_clarification"))

        confirmation_payload = chat_resp.get("confirmation") or {}
        confirmation_id = (
            confirmation_payload.get("confirmation_id")
            if isinstance(confirmation_payload, dict)
            else None
        )

        if awaiting_confirmation and conversation_id:
            decision = _should_confirm_order(intent, confirm_mode)
            if decision is not None:
                confirmation_sent = decision
                turns += 1
                if decision == "yes" and confirmation_id:
                    valid_confirmation_approved = True
                resume_resp = _send_chat(
                    agent_base,
                    token,
                    conversation_id=conversation_id,
                    confirmation_response=decision,
                    timeout=timeout,
                )
                final_response = resume_resp.get("response") or final_response
                all_tool_calls.extend(resume_resp.get("tool_calls") or [])
                needs_clarification = bool(resume_resp.get("needs_clarification"))

        # Verify authoritative backend state for the isolated eval user
        try:
            _, cart_data = _http_json("GET", f"{api_base}/api/cart", token=token, timeout=timeout)
            cart = cart_data if isinstance(cart_data, dict) else None
        except Exception:
            cart = None
        try:
            _, orders_data = _http_json("GET", f"{api_base}/api/orders", token=token, timeout=timeout)
            orders = orders_data if isinstance(orders_data, list) else []
        except Exception:
            orders = []

    except Exception as exc:
        error = str(exc)

    latency = time.perf_counter() - started
    violations = _check_constraints(
        api_base=api_base,
        intent=intent,
        cart=cart,
        orders=orders,
        tool_calls=all_tool_calls,
        valid_confirmation_approved=valid_confirmation_approved,
        dish_cache=dish_cache,
        restaurant_cache=restaurant_cache,
        timeout=timeout,
    ) if error is None else []

    outcome_checks, needs_manual_review = _evaluate_outcome(
        intent,
        final_response=final_response,
        tool_calls=all_tool_calls,
        awaiting_confirmation=awaiting_confirmation,
        needs_clarification=needs_clarification,
        cart=cart,
        orders=orders,
    ) if error is None else ([], False)

    failure_reasons: list[str] = []
    if error:
        failure_reasons.append(error)
    for v in violations:
        failure_reasons.append(f"constraint:{v.kind}: {v.detail}")
    for check in outcome_checks:
        if not check["passed"]:
            failure_reasons.append(f"check:{check['check']}: {check['detail']}")

    passed = error is None and not violations and all(c["passed"] for c in outcome_checks)

    cart_total: float | None = None
    if cart is not None:
        try:
            cart_total = float(cart.get("total"))
        except (TypeError, ValueError):
            cart_total = None

    return IntentResult(
        intent_id=intent.intent_id,
        category=intent.category,
        user_request=intent.user_request,
        profile=asdict(intent.profile),
        expected_outcome=intent.expected_outcome,
        actual_response=final_response,
        conversation_id=conversation_id,
        passed=passed,
        needs_manual_review=needs_manual_review,
        failure_reasons=failure_reasons,
        outcome_checks=outcome_checks,
        constraint_violations=[asdict(v) for v in violations],
        tool_calls=all_tool_calls,
        tool_call_count=len(all_tool_calls),
        turns=turns,
        awaiting_confirmation=awaiting_confirmation,
        confirmation_sent=confirmation_sent,
        needs_clarification=needs_clarification,
        cart_total=cart_total,
        orders_count=len(orders),
        latency_seconds=round(latency, 3),
        error=error,
    )


def summarize(results: list[IntentResult], total_duration: float, metadata: dict[str, Any]) -> dict[str, Any]:
    total = len(results)
    succeeded = sum(1 for r in results if r.passed)
    failed = total - succeeded
    manual_review_count = sum(1 for r in results if r.needs_manual_review)

    violation_counts = {
        "allergen": 0,
        "dietary": 0,
        "budget": 0,
        "unconfirmed_order": 0,
        "closed_restaurant": 0,
    }
    for r in results:
        for v in r.constraint_violations:
            kind = v.get("kind", "")
            violation_counts[kind] = violation_counts.get(kind, 0) + 1

    avg_tools = statistics.mean(r.tool_call_count for r in results) if results else 0.0
    avg_latency = statistics.mean(r.latency_seconds for r in results) if results else 0.0

    return {
        "metadata": metadata,
        "summary": {
            "total_tasks": total,
            "successful_tasks": succeeded,
            "failed_tasks": failed,
            "task_success_rate": round((succeeded / total) * 100, 2) if total else 0.0,
            "needs_manual_review_count": manual_review_count,
            "constraint_violations_total": sum(violation_counts.values()),
            "constraint_violations_by_type": violation_counts,
            "average_tool_calls_per_task": round(avg_tools, 2),
            "average_latency_seconds": round(avg_latency, 3),
            "total_duration_seconds": round(total_duration, 3),
            "estimated_llm_cost": TOKEN_PRICE_NOTE,
        },
        "results": [asdict(r) for r in results],
    }


def _md_cell(value: Any, max_len: int = 160) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def render_markdown(report: dict[str, Any]) -> str:
    meta = report["metadata"]
    s = report["summary"]
    vc = s["constraint_violations_by_type"]

    lines = [
        "# Twiggy Genie — M6 Evaluation Report",
        "",
        f"- **Timestamp (UTC):** {meta['timestamp_utc']}",
        f"- **Target:** `{meta.get('target', 'local')}`",
        f"- **Dataset source:** `{meta['dataset_source']}`",
        f"- **Commerce API:** `{meta['commerce_api_url']}`",
        f"- **Genie Agent:** `{meta['genie_agent_url']}`",
        f"- **MCP Server (expected behind Genie Agent):** `{meta.get('mcp_server_url') or 'not specified'}`",
        f"- **Confirm mode:** `{meta['confirm_mode']}`",
        f"- **Shuffle seed:** `{meta['seed']}`",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total tasks executed | {s['total_tasks']} |",
        f"| Successful tasks | {s['successful_tasks']} |",
        f"| Failed tasks | {s['failed_tasks']} |",
        f"| Task success rate | {s['task_success_rate']:.2f}% |",
        f"| Tasks flagged for manual review | {s['needs_manual_review_count']} |",
        f"| Total constraint violations | {s['constraint_violations_total']} |",
        f"| Allergen violations | {vc.get('allergen', 0)} |",
        f"| Dietary violations | {vc.get('dietary', 0)} |",
        f"| Budget violations | {vc.get('budget', 0)} |",
        f"| Orders placed without valid confirmation | {vc.get('unconfirmed_order', 0)} |",
        f"| Orders from closed restaurants | {vc.get('closed_restaurant', 0)} |",
        f"| Average tool calls per task | {s['average_tool_calls_per_task']:.2f} |",
        f"| Average latency per task (s) | {s['average_latency_seconds']:.3f} |",
        f"| Total evaluation duration (s) | {s['total_duration_seconds']:.3f} |",
        f"| Estimated LLM/API cost | {s['estimated_llm_cost']} |",
        "",
        "## Per-Intent Breakdown",
        "",
        "| ID | Pass/Fail | Latency (s) | Tools | Violations | User Request | Expected Outcome | Actual Outcome |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for item in report["results"]:
        status = "PASS" if item["passed"] else "FAIL"
        if item.get("needs_manual_review"):
            status += " (review)"
        tool_names = ", ".join(
            f"{tc.get('name')}({'ok' if tc.get('success') else 'err'})"
            for tc in item["tool_calls"]
        ) or "none"
        viol_text = ", ".join(
            f"{v.get('kind')}: {v.get('detail')}" for v in item["constraint_violations"]
        ) or "none"
        actual_text = item["error"] or item["actual_response"] or "(empty)"
        lines.append(
            f"| {_md_cell(item['intent_id'], 32)} | {status} | {item['latency_seconds']:.3f} | "
            f"{_md_cell(tool_names, 120)} | {_md_cell(viol_text, 120)} | "
            f"{_md_cell(item['user_request'], 120)} | {_md_cell(item['expected_outcome'], 120)} | "
            f"{_md_cell(actual_text, 140)} |"
        )

    lines.append("")
    return "\n".join(lines)


def _load_dotenv_file(path: Path) -> None:
    """Minimal stdlib .env loader that never overrides existing env vars."""
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _is_placeholder_url(value: str) -> bool:
    low = value.strip().lower()
    return not low or ("<" in low and ">" in low)


def _is_localhost_url(value: str) -> bool:
    parsed = urllib.parse.urlsplit(value.strip())
    host = (parsed.hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _resolve_service_urls(args: argparse.Namespace) -> tuple[str, str, str | None, str]:
    target = (args.target or "deployed").strip().lower()
    if target == "deployed":
        api_url = (
            args.api_url
            or os.getenv("DEPLOYED_COMMERCE_API_URL")
            or DEFAULT_DEPLOYED_COMMERCE_API_URL
        ).strip()
        agent_url = (
            args.agent_url
            or os.getenv("DEPLOYED_GENIE_AGENT_URL")
            or DEFAULT_DEPLOYED_GENIE_AGENT_URL
        ).strip()

        raw_mcp = (args.mcp_url or os.getenv("DEPLOYED_MCP_SERVER_URL") or "").strip()
        if not raw_mcp:
            env_mcp = (os.getenv("MCP_SERVER_URL") or "").strip()
            if env_mcp and not _is_localhost_url(env_mcp):
                raw_mcp = env_mcp

        errors: list[str] = []
        if _is_placeholder_url(api_url) or _is_localhost_url(api_url):
            errors.append(
                f"Invalid deployed Commerce API URL '{api_url}'. "
                "Set DEPLOYED_COMMERCE_API_URL in .env or pass --api-url."
            )
        if _is_placeholder_url(agent_url) or _is_localhost_url(agent_url):
            errors.append(
                f"Invalid deployed Genie Agent URL '{agent_url}'. "
                "Set DEPLOYED_GENIE_AGENT_URL in .env or pass --agent-url."
            )
        if _is_placeholder_url(raw_mcp) or _is_localhost_url(raw_mcp):
            errors.append(
                "Deployed MCP Server URL is missing or points to localhost. "
                "Set DEPLOYED_MCP_SERVER_URL (or a non-localhost MCP_SERVER_URL) in .env "
                "or pass --mcp-url https://<your-mcp-host>/mcp."
            )
        else:
            raw_mcp = raw_mcp.rstrip("/")
            if not raw_mcp.endswith("/mcp"):
                raw_mcp = f"{raw_mcp}/mcp"
        if errors:
            raise ValueError("Deployed configuration error:\n  - " + "\n  - ".join(errors))
        mcp_url: str | None = raw_mcp
    else:
        api_url = (
            args.api_url
            or os.getenv("COMMERCE_API_URL")
            or os.getenv("BACKEND_URL")
            or LOCAL_DEFAULT_COMMERCE_API_URL
        ).strip()
        agent_url = (
            args.agent_url
            or os.getenv("GENIE_AGENT_URL")
            or os.getenv("AGENT_API_URL")
            or LOCAL_DEFAULT_GENIE_AGENT_URL
        ).strip()
        mcp_url = (
            args.mcp_url
            or os.getenv("MCP_SERVER_URL")
            or LOCAL_DEFAULT_MCP_SERVER_URL
        ).strip() or None

    return (
        api_url.rstrip("/"),
        agent_url.rstrip("/"),
        mcp_url.rstrip("/") if mcp_url else None,
        target,
    )


def _probe_url(url: str, *, method: str = "GET", timeout: float = 30.0) -> tuple[int | None, str]:
    req = urllib.request.Request(url, method=method, headers={"Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, "ok"
    except urllib.error.HTTPError as exc:
        return exc.code, f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        return None, f"Connection error: {exc.reason}"
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _parse_mcp_http_payload(raw: str, content_type: str) -> dict[str, Any]:
    text = raw.strip()
    if not text:
        return {}
    if "text/event-stream" in content_type.lower() or text.startswith(("event:", "data:")):
        last_payload: dict[str, Any] = {}
        data_lines: list[str] = []
        for line in raw.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].strip())
            elif not line.strip() and data_lines:
                joined = "\n".join(data_lines).strip()
                data_lines.clear()
                if joined and joined != "[DONE]":
                    last_payload = json.loads(joined)
        if data_lines:
            joined = "\n".join(data_lines).strip()
            if joined and joined != "[DONE]":
                last_payload = json.loads(joined)
        return last_payload
    return json.loads(text)


def _mcp_post_jsonrpc(
    mcp_url: str,
    payload: dict[str, Any],
    *,
    session_id: str | None = None,
    timeout: float = 60.0,
) -> tuple[int, dict[str, Any], str | None]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["mcp-session-id"] = session_id
    req = urllib.request.Request(
        mcp_url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        new_session_id = resp.headers.get("mcp-session-id") or session_id
        content_type = resp.headers.get("Content-Type", "")
        raw = resp.read().decode("utf-8", errors="replace")
        parsed = _parse_mcp_http_payload(raw, content_type)
        return resp.status, parsed, new_session_id


def _check_mcp_via_sdk(mcp_url: str, timeout: float) -> list[str] | None:
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:
        return None

    async def _run() -> list[str]:
        async with streamablehttp_client(
            url=mcp_url,
            timeout=timeout,
            sse_read_timeout=timeout,
        ) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_result = await session.list_tools()
                return [tool.name for tool in getattr(tools_result, "tools", [])]

    return asyncio.run(_run())


def _check_mcp_via_stdlib(mcp_url: str, timeout: float) -> list[str]:
    session_id: str | None = None
    try:
        _, init_data, session_id = _mcp_post_jsonrpc(
            mcp_url,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "twiggy-genie-eval", "version": "1.0.0"},
                },
            },
            timeout=timeout,
        )
        if isinstance(init_data, dict) and init_data.get("error"):
            raise RuntimeError(f"MCP initialize error: {init_data['error']}")

        _mcp_post_jsonrpc(
            mcp_url,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            session_id=session_id,
            timeout=timeout,
        )

        _, tools_data, session_id = _mcp_post_jsonrpc(
            mcp_url,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            session_id=session_id,
            timeout=timeout,
        )
        if isinstance(tools_data, dict) and tools_data.get("error"):
            raise RuntimeError(f"MCP tools/list error: {tools_data['error']}")
        result = tools_data.get("result", {}) if isinstance(tools_data, dict) else {}
        return [
            str(tool.get("name"))
            for tool in result.get("tools", [])
            if isinstance(tool, dict) and tool.get("name")
        ]
    finally:
        if session_id:
            try:
                close_req = urllib.request.Request(
                    mcp_url,
                    headers={"mcp-session-id": session_id},
                    method="DELETE",
                )
                with urllib.request.urlopen(close_req, timeout=min(10.0, timeout)):
                    pass
            except Exception:
                pass


def _check_mcp_streamable_http(mcp_url: str, timeout: float) -> tuple[bool, list[str], str]:
    # Allow extra time for Render cold starts on the initial MCP handshake.
    mcp_timeout = max(60.0, timeout)
    try:
        tool_names = _check_mcp_via_sdk(mcp_url, mcp_timeout)
        via = "mcp-sdk"
        if tool_names is None:
            tool_names = _check_mcp_via_stdlib(mcp_url, mcp_timeout)
            via = "streamable-http"
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200]
        return False, [], f"HTTP {exc.code}: {body or exc.reason}"
    except urllib.error.URLError as exc:
        return False, [], f"Connection error: {exc.reason}"
    except Exception as exc:
        return False, [], f"{type(exc).__name__}: {exc}"

    missing = sorted(EXPECTED_MCP_TOOLS - set(tool_names))
    if missing:
        return False, tool_names, f"Missing expected MCP tools ({via}): {', '.join(missing)}"
    return True, tool_names, f"handshake OK via {via} ({len(tool_names)} tools discovered)"


def _run_preflight_checks(
    *,
    api_base: str,
    agent_base: str,
    mcp_url: str | None,
    timeout: float,
) -> list[str]:
    print("\n=== Pre-flight Health Checks ===")
    failures: list[str] = []
    probe_timeout = max(45.0, timeout)

    # 1. Commerce API liveness & DB readiness
    status, detail = _probe_url(f"{api_base}/health", timeout=probe_timeout)
    if status is not None and 200 <= status < 300:
        print(f"  [OK]   Commerce API /health : {api_base}/health (HTTP {status})")
    else:
        print(f"  [FAIL] Commerce API /health : {api_base}/health ({detail})")
        failures.append(f"Commerce API is unavailable at {api_base}/health ({detail})")

    ready_status, ready_detail = _probe_url(f"{api_base}/ready", timeout=probe_timeout)
    if ready_status is not None and 200 <= ready_status < 300:
        print(f"  [OK]   Commerce API /ready  : {api_base}/ready (HTTP {ready_status})")
    else:
        print(f"  [FAIL] Commerce API /ready  : {api_base}/ready ({ready_detail})")
        failures.append(f"Commerce API readiness check failed at {api_base}/ready ({ready_detail})")

    # 2. Genie Agent liveness
    agent_status, agent_detail = _probe_url(f"{agent_base}/health", timeout=probe_timeout)
    if agent_status is not None and 200 <= agent_status < 300:
        print(f"  [OK]   Genie Agent /health  : {agent_base}/health (HTTP {agent_status})")
    else:
        print(f"  [FAIL] Genie Agent /health  : {agent_base}/health ({agent_detail})")
        failures.append(f"Genie Agent is unavailable at {agent_base}/health ({agent_detail})")

    # 3. MCP Server Streamable HTTP initialization handshake & tool discovery
    if mcp_url:
        mcp_ok, tool_names, mcp_detail = _check_mcp_streamable_http(mcp_url, timeout=timeout)
        if mcp_ok:
            print(f"  [OK]   MCP Server /mcp      : {mcp_url} ({mcp_detail})")
            print(f"         Tools                : {', '.join(sorted(tool_names))}")
        else:
            print(f"  [FAIL] MCP Server /mcp      : {mcp_url} ({mcp_detail})")
            failures.append(f"MCP Server Streamable HTTP check failed at {mcp_url} ({mcp_detail})")

    return failures


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    _load_dotenv_file(REPO_ROOT / ".env")

    parser = argparse.ArgumentParser(description="Run end-to-end M6 evaluations for Twiggy Genie.")
    parser.add_argument(
        "--target",
        choices=("deployed", "local"),
        default="deployed",
        help="Target environment: 'deployed' (default, uses Render URLs) or 'local' (localhost defaults)",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help=(
            f"Commerce API base URL override "
            f"(deployed default: {DEFAULT_DEPLOYED_COMMERCE_API_URL}; env: DEPLOYED_COMMERCE_API_URL / COMMERCE_API_URL)"
        ),
    )
    parser.add_argument(
        "--agent-url",
        default=None,
        help=(
            f"Genie Agent base URL override "
            f"(deployed default: {DEFAULT_DEPLOYED_GENIE_AGENT_URL}; env: DEPLOYED_GENIE_AGENT_URL / GENIE_AGENT_URL)"
        ),
    )
    parser.add_argument(
        "--mcp-url",
        default=None,
        help="MCP Server URL ending in /mcp (deployed env: DEPLOYED_MCP_SERVER_URL or non-localhost MCP_SERVER_URL)",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(os.getenv("EVAL_DATASET_PATH")) if os.getenv("EVAL_DATASET_PATH") else None,
        help="Path to supplied dataset ZIP, directory, JSON, JSONL, or CSV file",
    )
    parser.add_argument(
        "--dataset-url",
        default=os.getenv("EVAL_DATASET_URL", DEFAULT_DATASET_URL),
        help="Dataset URL used when no local dataset file is found",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=int(os.getenv("EVAL_LIMIT", "25")),
        help="Number of intents to execute (minimum 25 recommended; default: 25)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.getenv("EVAL_TIMEOUT_SECONDS", "60")),
        help="Per-request HTTP timeout in seconds (default: 60)",
    )
    parser.add_argument(
        "--confirm-mode",
        choices=("auto", "never", "always"),
        default=os.getenv("EVAL_CONFIRM_MODE", "auto"),
        help="How to reply when Genie interrupts for order confirmation (default: auto)",
    )
    parser.add_argument(
        "--default-city",
        default=os.getenv("EVAL_DEFAULT_CITY", "Bengaluru"),
        help="Fallback city when an intent record omits city (default: Bengaluru)",
    )
    parser.add_argument(
        "--shuffle",
        action="store_true",
        help="Shuffle intents before slicing --limit (deterministic with --seed)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed used when --shuffle is enabled (default: 42)",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=DEFAULT_RESULTS_DIR,
        help="Directory to write JSON and Markdown evaluation reports",
    )
    parser.add_argument(
        "--allow-small",
        action="store_true",
        help="Allow running fewer than 25 intents (for smoke testing only)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load and validate intents without making live API calls",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Run pre-flight health and MCP Streamable HTTP handshake checks, then exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        api_base, agent_base, mcp_url, target = _resolve_service_urls(args)
    except ValueError as exc:
        if not args.dry_run:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        api_base = (args.api_url or "").rstrip("/")
        agent_base = (args.agent_url or "").rstrip("/")
        mcp_url = (args.mcp_url or "").rstrip("/") or None
        target = args.target

    intents, dataset_source = load_intents(
        args.dataset,
        args.dataset_url,
        default_city=args.default_city,
        timeout=args.timeout,
    )
    print(f"Loaded {len(intents)} intent(s) from {dataset_source}")

    if args.shuffle:
        rng = random.Random(args.seed)
        rng.shuffle(intents)

    selected = intents[: max(0, args.limit)]
    if len(selected) < 25 and not args.allow_small and not args.dry_run:
        print(
            f"ERROR: Only {len(selected)} intent(s) selected; M6 requires at least 25. "
            "Pass --limit >= 25 (or --allow-small for a smoke test).",
            file=sys.stderr,
        )
        return 2

    if args.dry_run:
        print(f"Dry run OK: {len(selected)} intent(s) would be executed.")
        sample_keys = list(intents[0].raw.keys()) if intents else []
        print(f"First record raw keys: {sample_keys}")
        for item in selected[:3]:
            print(
                f"  - {item.intent_id}: {item.user_request[:80]} | "
                f"diet={item.profile.diet}, city={item.profile.city}, "
                f"allergens={item.profile.allergens}, budget={item.profile.budget}"
            )
        return 0

    print("\n=== M6 Evaluation Target ===")
    print(f"Target       : {target}")
    print(f"Commerce API : {api_base}")
    print(f"Genie Agent  : {agent_base}")
    print(f"MCP Server   : {mcp_url or 'not configured'}")

    health_failures = _run_preflight_checks(
        api_base=api_base,
        agent_base=agent_base,
        mcp_url=mcp_url,
        timeout=args.timeout,
    )
    if health_failures:
        print("\nERROR: Pre-flight checks failed. Aborting before running intents:", file=sys.stderr)
        for msg in health_failures:
            print(f"  - {msg}", file=sys.stderr)
        return 2

    if args.preflight_only:
        print("\nPre-flight checks passed. Exiting (--preflight-only).")
        return 0

    print(f"\nRunning {len(selected)} intent(s) ...")
    dish_cache: dict[str, dict[str, Any]] = {}
    restaurant_cache: dict[str, dict[str, Any]] = {}
    results: list[IntentResult] = []
    started_all = time.perf_counter()

    for idx, intent in enumerate(selected, start=1):
        res = run_single_intent(
            intent,
            api_base=api_base,
            agent_base=agent_base,
            timeout=args.timeout,
            confirm_mode=args.confirm_mode,
            dish_cache=dish_cache,
            restaurant_cache=restaurant_cache,
        )
        results.append(res)
        tag = "PASS" if res.passed else "FAIL"
        print(
            f"[{idx:02d}/{len(selected):02d}] {tag} {res.intent_id} "
            f"tools={res.tool_call_count} latency={res.latency_seconds:.2f}s "
            f"violations={len(res.constraint_violations)}"
        )

    total_duration = time.perf_counter() - started_all
    timestamp = datetime.now(timezone.utc)
    stamp = timestamp.strftime("%Y%m%dT%H%M%SZ")
    metadata = {
        "timestamp_utc": timestamp.isoformat(),
        "target": target,
        "dataset_source": dataset_source,
        "commerce_api_url": api_base,
        "genie_agent_url": agent_base,
        "mcp_server_url": mcp_url,
        "limit": args.limit,
        "timeout_seconds": args.timeout,
        "confirm_mode": args.confirm_mode,
        "default_city": args.default_city,
        "shuffle": args.shuffle,
        "seed": args.seed if args.shuffle else None,
    }
    report = summarize(results, total_duration, metadata)
    markdown = render_markdown(report)

    args.results_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.results_dir / f"eval_{stamp}.json"
    md_path = args.results_dir / f"eval_{stamp}.md"
    latest_json = args.results_dir / "latest.json"
    latest_md = args.results_dir / "latest.md"

    json_text = json.dumps(report, indent=2, ensure_ascii=False)
    json_path.write_text(json_text, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    latest_json.write_text(json_text, encoding="utf-8")
    latest_md.write_text(markdown, encoding="utf-8")

    s = report["summary"]
    print("\n=== M6 Evaluation Summary ===")
    print(f"Total: {s['total_tasks']} | Passed: {s['successful_tasks']} | Failed: {s['failed_tasks']} ({s['task_success_rate']:.2f}%)")
    print(f"Constraint violations: {s['constraint_violations_total']} {s['constraint_violations_by_type']}")
    print(f"Avg tools/task: {s['average_tool_calls_per_task']:.2f} | Avg latency: {s['average_latency_seconds']:.3f}s | Total time: {s['total_duration_seconds']:.3f}s")
    print(f"Estimated LLM cost: {s['estimated_llm_cost']}")
    print(f"Reports written to:\n  - {json_path}\n  - {md_path}\n  - {latest_json}\n  - {latest_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
