#!/usr/bin/env python3
"""Query Wayback Machine CDX & Availability APIs for verified HTTP 200 snapshots and backfill archive_url.

Safety invariant: NEVER fabricates an archive_url. Only verified HTTP 200 snapshots explicitly returned
by https://web.archive.org/cdx/search/cdx or https://archive.org/wayback/available are accepted.
Default mode is dry-run; pass --write to mutate JSON files in place.
"""

from __future__ import annotations

import argparse
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    import certifi  # type: ignore

    _CAFILE = certifi.where()
except Exception:
    _CAFILE = None

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ID_DIR = DATA_DIR / "identifiers"
REG_DIR = DATA_DIR / "registries"
CDX_API = "https://web.archive.org/cdx/search/cdx"
WAYBACK_API = "https://archive.org/wayback/available?url="
HEADERS = {
    "User-Agent": "global-corporate-identifiers/1.0 (+https://github.com/86hc-compliance/global-corporate-identifiers)"
}
FRAGILE_CATEGORIES = {"TLS_ERROR", "TIMEOUT_OR_CONN", "WAF_OR_RATE_LIMIT", "SERVER_5XX_TRANSIENT"}


def _ssl_ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CAFILE) if _CAFILE else ssl.create_default_context()


def _strip_fragment(url: str) -> str:
    return urllib.parse.urldefrag(url)[0]


def _fetch_json_with_backoff(url: str, timeout: float = 15.0) -> object:
    delays = (3.0, 6.0)
    last_err: BaseException | None = None
    for attempt in range(len(delays) + 1):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 503) and attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            raise
    assert last_err is not None
    raise last_err


def lookup_cdx_snapshot(url: str, timeout: float = 15.0) -> str | None:
    clean_url = _strip_fragment(url)
    params = urllib.parse.urlencode(
        {
            "url": clean_url,
            "output": "json",
            "filter": "statuscode:200",
            "limit": "-1",
            "fl": "timestamp,original",
        }
    )
    rows = _fetch_json_with_backoff(f"{CDX_API}?{params}", timeout=timeout)
    if isinstance(rows, list) and len(rows) >= 2 and isinstance(rows[-1], list) and len(rows[-1]) == 2:
        ts, orig = str(rows[-1][0]).strip(), str(rows[-1][1]).strip()
        if ts.isdigit() and len(ts) == 14 and orig.startswith(("http://", "https://")):
            return f"https://web.archive.org/web/{ts}/{orig}"
    return None


def lookup_available_snapshot(url: str, timeout: float = 15.0) -> str | None:
    clean_url = _strip_fragment(url)
    payload = _fetch_json_with_backoff(WAYBACK_API + urllib.parse.quote(clean_url, safe=""), timeout=timeout)
    if not isinstance(payload, dict):
        return None
    closest = (payload.get("archived_snapshots") or {}).get("closest")
    if closest and closest.get("available") and str(closest.get("status")) == "200":
        snap_url = str(closest.get("url", ""))
        if snap_url.startswith("http://web.archive.org/"):
            snap_url = "https://" + snap_url[len("http://") :]
        if snap_url.startswith("https://web.archive.org/web/"):
            return snap_url
    return None


def lookup_wayback_snapshot(url: str, timeout: float = 15.0) -> tuple[str | None, str]:
    cdx_err: BaseException | None = None
    try:
        snap = lookup_cdx_snapshot(url, timeout=timeout)
        if snap:
            return snap, "cdx"
    except Exception as e:
        cdx_err = e

    try:
        snap = lookup_available_snapshot(url, timeout=timeout)
        if snap:
            return snap, "available"
    except Exception as e:
        if cdx_err is not None:
            raise RuntimeError(f"CDX={type(cdx_err).__name__}: {cdx_err}; AVAIL={type(e).__name__}: {e}") from e
        raise

    if cdx_err is not None:
        return None, f"cdx_err_avail_miss({type(cdx_err).__name__})"
    return None, "miss"


def _row_target_url(row: dict[str, Any], is_registry: bool) -> str | None:
    if is_registry:
        return row.get("search_url") or row.get("legal_source_url")
    return row.get("source_url")


def _load_audit_filter(path: Path) -> set[str]:
    report = json.loads(path.read_text(encoding="utf-8"))
    selected: set[str] = set()
    for item in report.get("results", []):
        if item.get("category") in FRAGILE_CATEGORIES and item.get("url"):
            selected.add(str(item["url"]))
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill confirmed Wayback Machine HTTP 200 snapshots into archive_url."
    )
    parser.add_argument(
        "--urls-from-audit",
        type=Path,
        default=None,
        help="Optional path to url_audit_report.json; restrict queries to TLS_ERROR/TIMEOUT_OR_CONN/WAF_OR_RATE_LIMIT/SERVER_5XX_TRANSIENT URLs.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Inspect all unarchived rows across identifiers and registries (default when --urls-from-audit is omitted).",
    )
    parser.add_argument("--limit", type=int, default=250, help="Maximum unique URLs to query per run (default: 250).")
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between Wayback API calls in seconds (default: 0.5).")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request timeout in seconds (default: 15).")
    parser.add_argument("--write", action="store_true", help="Write confirmed archive_url values back to JSON files.")
    args = parser.parse_args()

    filter_urls: set[str] | None = None
    if args.urls_from_audit is not None:
        filter_urls = _load_audit_filter(args.urls_from_audit)
        print(
            f"Loaded {len(filter_urls)} fragile/non-OK URL(s) from {args.urls_from_audit} "
            f"(categories={sorted(FRAGILE_CATEGORIES)}).",
            flush=True,
        )

    targets: list[tuple[Path, bool]] = [(p, False) for p in sorted(ID_DIR.glob("*.json"))]
    targets += [(p, True) for p in sorted(REG_DIR.glob("*.json"))]

    candidate_urls: list[str] = []
    seen: set[str] = set()
    for path, is_registry in targets:
        for row in json.loads(path.read_text(encoding="utf-8")):
            if row.get("archive_url"):
                continue
            url = _row_target_url(row, is_registry)
            if not url:
                continue
            if filter_urls is not None and url not in filter_urls:
                continue
            if url not in seen:
                seen.add(url)
                candidate_urls.append(url)

    batch = candidate_urls[: args.limit]
    print(f"Found {len(candidate_urls)} unarchived URL(s); querying up to {len(batch)} (write={args.write})...", flush=True)

    found: dict[str, str] = {}
    cdx_hits = 0
    avail_hits = 0
    misses = 0
    errors = 0
    for idx, url in enumerate(batch, 1):
        try:
            snap, src = lookup_wayback_snapshot(url, timeout=args.timeout)
            if snap:
                found[url] = snap
                if src == "cdx":
                    cdx_hits += 1
                else:
                    avail_hits += 1
                print(f"  [{idx}/{len(batch)}] FOUND({src}): {url} -> {snap}", flush=True)
            else:
                misses += 1
                print(f"  [{idx}/{len(batch)}] MISS({src}):  {url}", flush=True)
        except Exception as e:
            errors += 1
            print(f"  [{idx}/{len(batch)}] ERR:   {url} ({type(e).__name__}: {e})", flush=True)
        if idx < len(batch) and args.delay > 0:
            time.sleep(args.delay)

    print(
        f"Summary: queried={len(batch)}, confirmed_200={len(found)} "
        f"(cdx={cdx_hits}, available={avail_hits}), misses={misses}, errors={errors}",
        flush=True,
    )

    if args.write and found:
        updated_id_files = 0
        updated_id_rows = 0
        updated_reg_files = 0
        updated_reg_rows = 0
        for path, is_registry in targets:
            rows = json.loads(path.read_text(encoding="utf-8"))
            changed = False
            for row in rows:
                if row.get("archive_url"):
                    continue
                url = _row_target_url(row, is_registry)
                if url and url in found:
                    row["archive_url"] = found[url]
                    changed = True
                    if is_registry:
                        updated_reg_rows += 1
                    else:
                        updated_id_rows += 1
            if changed:
                path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
                if is_registry:
                    updated_reg_files += 1
                else:
                    updated_id_files += 1
        print(
            f"Updated {updated_id_rows} identifier row(s) across {updated_id_files} file(s) "
            f"and {updated_reg_rows} registry row(s) across {updated_reg_files} file(s). "
            f"Run validate.py and build.py next.",
            flush=True,
        )
    elif not args.write:
        print("Dry-run only. Re-run with --write to persist confirmed snapshots.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
