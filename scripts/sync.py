#!/usr/bin/env python3
"""Fetch ziyuanzu CMS interfaces and adapt them into EdNovas/e-show db.json.

Zero external dependencies (Python 3.8+ stdlib only).
Designed to run both locally and in GitHub Actions every 2 hours.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SOURCE_URL = os.environ.get(
    "SOURCE_URL", "https://www.ziyuanzu.com/download/ziyuanzu-cms-interfaces.json"
)
ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = int(os.environ.get("HTTP_TIMEOUT", "25"))
RETRIES = int(os.environ.get("HTTP_RETRIES", "5"))
MIN_SITES = int(os.environ.get("MIN_SITES", "5"))

SPEED_RANK = {"fast": 0, "medium": 1, "slow": 2}
BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
USER_AGENT = (
    "Mozilla/5.0 (compatible; e-show-sites-sync/1.0; "
    "+https://github.com/EdNovas/e-show)"
)


def fetch(url: str) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json,text/plain,*/*",
                    "Cache-Control": "no-cache",
                },
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = resp.read()
            if not data.strip():
                raise ValueError("empty response")
            return data
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last_error = exc
            print(f"[fetch] attempt {attempt}/{RETRIES} failed: {exc}", file=sys.stderr)
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(f"failed to fetch {url}: {last_error}")


def normalize_api(url: str) -> str:
    return url.strip().rstrip("/")


def api_dedup_key(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return (parsed.scheme.lower() + "://" + parsed.netloc.lower() + parsed.path.rstrip("/"))


def make_key(url: str) -> str:
    """Stable, unique, ASCII-only key derived from the API host/path + hash."""
    parsed = urllib.parse.urlsplit(url)
    host = re.sub(r"[^a-z0-9]+", "_", parsed.netloc.lower()).strip("_")
    path = re.sub(r"[^a-z0-9]+", "_", parsed.path.lower()).strip("_")
    slug = "_".join(part for part in (host, path) if part)[:48] or "site"
    digest = hashlib.sha1(api_dedup_key(url).encode("utf-8")).hexdigest()[:8]
    return f"{slug}_{digest}"


def make_moontv_key(url: str) -> str:
    """MoonTVPlus requires lowercase alphanumeric keys."""
    return re.sub(r"[^a-z0-9]", "", make_key(url))[:64]


def base58_encode(data: bytes) -> str:
    """Bitcoin Base58 encoding (matches the `bs58` npm package used by MoonTVPlus)."""
    leading_zeros = len(data) - len(data.lstrip(b"\x00"))
    num = int.from_bytes(data, "big")
    chars = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(BASE58_ALPHABET[rem])
    return BASE58_ALPHABET[0] * leading_zeros + "".join(reversed(chars))


def uptime_value(value: object) -> float:
    try:
        return float(str(value).rstrip("%"))
    except (TypeError, ValueError):
        return 0.0


def resource_value(value: object) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def adapt(raw: bytes) -> tuple[list[dict], list[dict]]:
    try:
        source = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"source is not valid JSON: {exc}") from exc

    if not isinstance(source, list):
        raise ValueError("expected a top-level JSON array")

    seen_api: set[str] = set()
    candidates: list[dict] = []
    for item in source:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        api = str(item.get("api") or "").strip()
        api_type = str(item.get("apiType") or "json").strip().lower()
        if not name or not api:
            continue
        if api_type != "json":
            continue
        parsed = urllib.parse.urlsplit(api)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            continue
        # e-show appends "?ac=..." to api, so drop any leftover query/fragment.
        clean_api = f"{parsed.scheme.lower()}://{parsed.netloc}{parsed.path}".rstrip("/")
        dedup = api_dedup_key(clean_api)
        if dedup in seen_api:
            continue
        seen_api.add(dedup)
        candidates.append(
            {
                "name": name,
                "api": clean_api,
                "key": make_key(clean_api),
                "apiType": api_type,
                "uptime": str(item.get("uptime") or ""),
                "speed": str(item.get("speed") or "medium"),
                "totalResources": resource_value(item.get("totalResources")),
                "categories": item.get("categories") if isinstance(item.get("categories"), list) else [],
            }
        )

    if len(candidates) < MIN_SITES:
        raise ValueError(f"only {len(candidates)} valid sites parsed (< {MIN_SITES}); refusing to overwrite")

    # Disambiguate duplicate display names (keep e-show site names recognizable).
    name_counts = Counter(item["name"] for item in candidates)
    name_seen: Counter = Counter()
    for item in candidates:
        if name_counts[item["name"]] > 1:
            name_seen[item["name"]] += 1
            item["name"] = f"{item['name']} ({name_seen[item['name']]})"

    # Fast, large, high-uptime sources first: e-show processes sites in order.
    candidates.sort(
        key=lambda s: (
            SPEED_RANK.get(s["speed"].lower(), 99),
            -s["totalResources"],
            -uptime_value(s["uptime"]),
            s["name"],
        )
    )

    db_sites = [
        {"key": s["key"], "name": s["name"], "api": s["api"]}
        for s in candidates
    ]
    meta = [
        {
            "key": s["key"],
            "name": s["name"],
            "api": s["api"],
            "apiType": s["apiType"],
            "uptime": s["uptime"],
            "speed": s["speed"],
            "totalResources": s["totalResources"],
            "categories": s["categories"],
        }
        for s in candidates
    ]
    return db_sites, meta


def write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    # UTF-8 without BOM: e-show explicitly strips BOM, but avoiding it is cleaner.
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    print(f"[sync] source: {SOURCE_URL}")
    raw = fetch(SOURCE_URL)
    sites, meta = adapt(raw)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    source_sha = hashlib.sha256(raw).hexdigest()

    # Keep metadata stable while the source hash is unchanged (avoids timestamp-only commits).
    meta_path = ROOT / "sites-meta.json"
    generated_at = now
    if meta_path.exists():
        try:
            previous = json.loads(meta_path.read_text(encoding="utf-8"))
            if previous.get("sourceSha256") == source_sha and previous.get("generatedAt"):
                generated_at = previous["generatedAt"]
        except (OSError, json.JSONDecodeError):
            pass

    # MoonTVPlus: { cache_time, api_site: { key: { key, name, api } } }
    api_site: dict[str, dict[str, str]] = {}
    used_moontv_keys: set[str] = set()
    for site in sites:
        key = make_moontv_key(site["api"])
        if key in used_moontv_keys:
            key = f"{key}{hashlib.sha1(site['api'].encode('utf-8')).hexdigest()[:4]}"
        used_moontv_keys.add(key)
        api_site[key] = {
            "key": key,
            "name": site["name"],
            "api": site["api"],
        }
    moontv_config = {"cache_time": 7200, "api_site": api_site}
    moontv_content = json.dumps(moontv_config, ensure_ascii=False, indent=2) + "\n"
    moontv_b58 = base58_encode(json.dumps(moontv_config, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    db_content = json.dumps({"sites": sites}, ensure_ascii=False, indent=2) + "\n"
    meta_content = (
        json.dumps(
            {
                "generatedAt": generated_at,
                "sourceUrl": SOURCE_URL,
                "sourceSha256": source_sha,
                "count": len(meta),
                "sites": meta,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    raw_text = raw.decode("utf-8-sig")
    if not raw_text.endswith("\n"):
        raw_text += "\n"

    changed = [
        write_if_changed(ROOT / "db.json", db_content),
        write_if_changed(ROOT / "moontvplus-config.json", moontv_content),
        # No trailing newline: bs58.decode() rejects characters outside the Base58 alphabet.
        write_if_changed(ROOT / "moontvplus-subscription.b58", moontv_b58),
        write_if_changed(ROOT / "sites-meta.json", meta_content),
        write_if_changed(ROOT / "source" / "ziyuanzu-cms-interfaces.json", raw_text),
    ]
    print(
        f"[sync] {now}: {len(sites)} sites adapted "
        f"(e-show + MoonTVPlus), changed files: {sum(changed)}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[sync] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
