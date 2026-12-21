from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .models import Observation

logger = logging.getLogger(__name__)

ALLOWED_CPI_FILTERS = {
    "series", "year", "month_code", "state_code", "sector_code", "division_code",
    "group_code", "class_code", "sub_class_code", "imputation_code", "item_code",
    "page", "limit", "viz_req", "isView",
}


class MoSPIError(RuntimeError):
    pass


class MoSPICpiClient:
    """Adapter for the current paginated MoSPI CPI API (base year 2024)."""

    def __init__(self, base_url: str = "https://api.mospi.gov.in", timeout: float = 20.0, root: Path | None = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.root = root or Path(__file__).resolve().parents[1]
        self.last_fetch_run_id: str | None = None
        self.last_fetch_snapshot_files: list[Path] = []

    def fetch_page(self, params: dict[str, Any]) -> dict[str, Any]:
        unknown = set(params) - ALLOWED_CPI_FILTERS
        if unknown:
            raise MoSPIError(f"Unsupported CPI filter(s): {', '.join(sorted(unknown))}")
        query = {"base_year": "2024", "limit": 100, "page": 1, **params}
        if str(query.get("base_year", "2024")) != "2024":
            raise MoSPIError("This source adapter only supports base_year=2024")
        try:
            limit = int(query["limit"])
            page = int(query["page"])
        except (TypeError, ValueError) as exc:
            raise MoSPIError("MoSPI CPI page and limit must be integers") from exc
        if isinstance(query["limit"], bool) or not 10 <= limit <= 100:
            raise MoSPIError("MoSPI CPI limit must be between 10 and 100")
        if isinstance(query["page"], bool) or not 1 <= page <= 20:
            raise MoSPIError("MoSPI CPI page must be between 1 and 20")
        query["limit"], query["page"] = limit, page
        try:
            response = httpx.get(
                f"{self.base_url}/api/cpi/getCPIData", params=query, timeout=self.timeout
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise MoSPIError(f"MoSPI CPI request failed: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise MoSPIError("MoSPI response does not contain a data array")
        if payload.get("statusCode") is not True:
            raise MoSPIError(str(payload.get("msg") or "MoSPI response statusCode is not true"))
        meta = payload.get("meta_data")
        if not isinstance(meta, dict):
            raise MoSPIError("MoSPI response does not contain metadata pagination details")
        try:
            raw_total_pages = meta["totalPages"]
            if isinstance(raw_total_pages, bool):
                raise ValueError("boolean page count")
            total_pages = int(raw_total_pages)
        except (KeyError, TypeError, ValueError) as exc:
            raise MoSPIError("MoSPI response metadata is missing a valid totalPages value") from exc
        if total_pages < 1 or total_pages > 20:
            raise MoSPIError("MoSPI response totalPages must be between 1 and 20")
        try:
            raw_response_page = meta.get("page")
            if isinstance(raw_response_page, bool):
                raise ValueError("boolean page number")
            response_page = int(raw_response_page)
        except (TypeError, ValueError):
            response_page = None
        if response_page != page:
            raise MoSPIError(f"MoSPI response page {response_page!r} does not match requested page {page}")
        payload["_validated_total_pages"] = total_pages
        return payload

    def fetch_all(self, params: dict[str, Any], max_pages: int = 20) -> list[dict[str, Any]]:
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 20:
            raise MoSPIError("max_pages must be an integer between 1 and 20")
        first = self.fetch_page({**params, "page": 1})
        pages = int(first["meta_data"]["totalPages"])
        first.pop("_validated_total_pages", None)
        if pages > max_pages:
            raise MoSPIError(f"Query spans {pages} pages; narrow filters or raise max_pages")
        run_id = uuid.uuid4().hex
        self.last_fetch_run_id = run_id
        self.last_fetch_snapshot_files = []
        records: list[dict[str, Any]] = []
        raw_dir = self.root / "data/raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        for page, payload in [(1, first)]:
            snapshot = {"retrieved_at": datetime.now(timezone.utc).isoformat(),
                        "fetch_run_id": run_id,
                        "endpoint": f"{self.base_url}/api/cpi/getCPIData", "params": {**params, "base_year": "2024", "page": page},
                        "response": payload}
            digest = write_raw_snapshot(raw_dir / f"cpi_api_page_{page}.json", snapshot)
            self.last_fetch_snapshot_files.append(raw_dir / f"cpi_api_page_{page}_{digest[:12]}.json")
            records.extend(payload["data"])
        for page in range(2, pages + 1):
            payload = self.fetch_page({**params, "page": page})
            observed_pages = payload.pop("_validated_total_pages", None)
            if observed_pages != pages:
                raise MoSPIError(
                    f"MoSPI pagination changed during fetch: page 1 declared {pages} pages, "
                    f"page {page} declared {observed_pages}; discarding incomplete fetch run"
                )
            snapshot = {"retrieved_at": datetime.now(timezone.utc).isoformat(),
                        "fetch_run_id": run_id,
                        "endpoint": f"{self.base_url}/api/cpi/getCPIData", "params": {**params, "base_year": "2024", "page": page},
                        "response": payload}
            digest = write_raw_snapshot(raw_dir / f"cpi_api_page_{page}.json", snapshot)
            self.last_fetch_snapshot_files.append(raw_dir / f"cpi_api_page_{page}_{digest[:12]}.json")
            records.extend(payload["data"])
        # De-duplicate across page boundaries using the source's dimensional key.
        unique: dict[tuple[str, ...], dict[str, Any]] = {}
        for row in records:
            key = tuple(str(row.get(field, "")) for field in (
                "base_year", "series", "year", "month", "state", "sector", "division",
                "group", "class", "sub_class", "item", "imputation",
            ))
            unique.setdefault(key, row)
        return list(unique.values())


def load_filter_metadata(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload["data"][0]
    except (OSError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise MoSPIError(f"Invalid CPI filter metadata at {path}: {exc}") from exc


def code_for(metadata: dict[str, Any], collection: str, name_key: str, code_key: str, value: str) -> str:
    matches = [
        row[code_key]
        for row in metadata.get(collection, [])
        if str(row.get(name_key, "")).casefold() == value.casefold()
    ]
    if len(matches) != 1:
        raise MoSPIError(f"Expected exactly one {collection} mapping for {value!r}, found {len(matches)}")
    return str(matches[0])


def normalise_record(
    record: dict[str, Any], *, source_kind: str, source_url: str,
    retrieved_at: str | None = None, release_status: str = "unknown"
) -> Observation:
    required_fields = ("base_year", "series", "year", "month", "state", "sector", "division", "index", "inflation")
    missing = [field for field in required_fields if record.get(field) is None or str(record.get(field)).strip() == ""]
    if missing:
        raise MoSPIError(f"Invalid CPI observation: missing required field(s): {', '.join(missing)}")
    if str(record.get("base_year")) != "2024":
        raise MoSPIError("Invalid CPI observation: only base_year=2024 is supported")
    try:
        year_value = int(record["year"])
    except (TypeError, ValueError) as exc:
        raise MoSPIError("Invalid CPI observation: year must be a calendar year") from exc
    if not 1900 <= year_value <= 2100:
        raise MoSPIError("Invalid CPI observation: year must be between 1900 and 2100")
    if str(record["month"]).strip().casefold() not in {
        "january", "february", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december",
    }:
        raise MoSPIError("Invalid CPI observation: month must be a recognised calendar month")
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    try:
        return Observation(
            id=f"cpi:{record.get('base_year')}:{record.get('series')}:{record.get('year')}:{record.get('month')}:{record.get('state')}:{record.get('sector')}:{record.get('division')}:{record.get('group')}:{record.get('class')}:{record.get('sub_class')}:{record.get('item')}:{record.get('imputation')}",
            base_year=str(record.get("base_year")), series=str(record.get("series")),
            year=int(record.get("year")), month=str(record.get("month")),
            state=str(record.get("state")), sector=str(record.get("sector")),
            division=str(record.get("division")), group=record.get("group"),
            class_name=record.get("class"), sub_class=record.get("sub_class"),
            item=record.get("item"), imputation=record.get("imputation"),
            index=float(record["index"]) if record.get("index") not in (None, "") else None,
            inflation=float(record["inflation"]) if record.get("inflation") not in (None, "") else None,
            release_status=release_status, source_kind=source_kind, source_url=source_url,
            retrieved_at=retrieved_at or datetime.now(timezone.utc).isoformat(),
            source_record_sha256=digest,
        )
    except (ValueError, TypeError, KeyError) as exc:
        raise MoSPIError(f"Invalid CPI observation: {exc}") from exc


def write_raw_snapshot(path: Path, payload: dict[str, Any]) -> str:
    """Write immutable content-addressed raw response; never overwrite different content."""
    encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path.with_name(f"{path.stem}_{digest[:12]}{path.suffix}")
    if target.exists() and target.read_bytes() != encoded:
        raise MoSPIError(f"Content-address collision at {target}")
    target.write_bytes(encoded)
    return digest

