#!/usr/bin/env python3
"""Audit HTTP reachability, TLS hygiene, and placeholder rules for cited URLs in global-corporate-identifiers."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import certifi  # type: ignore
    _CAFILE = certifi.where()
except Exception:
    _CAFILE = None

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

FORBIDDEN_HOSTS = {"example.com", "www.example.com", "example.org", "www.example.org", "localhost", "127.0.0.1"}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def is_forbidden_url(url: str) -> str | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in FORBIDDEN_HOSTS:
        return f"forbidden placeholder host '{host}'"
    if host == "wikipedia.org" or host.endswith(".wikipedia.org"):
        return "Wikipedia is not permitted"
    if host in {"un.org", "www.un.org"} and parsed.path.strip("/") == "":
        return "bare un.org homepage not permitted"
    return None


def collect_urls(files_filter: list[Path] | None = None, include_archives: bool = False) -> tuple[dict[str, list[str]], dict[str, set[str]], dict[str, list[str]]]:
    url_sources: dict[str, list[str]] = {}
    url_tiers: dict[str, set[str]] = {}
    archive_only: dict[str, list[str]] = {}
    target_set = {p.resolve() for p in files_filter} if files_filter else None

    def reg(url: str | None, src: str, bucket_name: str) -> None:
        if not url:
            return
        url_sources.setdefault(url, [])
        if src not in url_sources[url]:
            url_sources[url].append(src)
        url_tiers.setdefault(url, set()).add(bucket_name)

    def reg_arch(url: str | None, src: str) -> None:
        if not url:
            return
        if include_archives:
            reg(url, src, "archive")
        else:
            archive_only.setdefault(url, [])
            if src not in archive_only[url]:
                archive_only[url].append(src)

    jp = DATA_DIR / "jurisdictions.json"
    if jp.is_file() and (target_set is None or jp.resolve() in target_set):
        for j in json.loads(jp.read_text(encoding="utf-8")):
            reg(j.get("crs_oecd_tin_portal_url"), f"jurisdictions[{j['code']}]", "oecd_portal")

    for sub, url_fields in (
        ("identifiers", ("source_url",)),
        ("registries", ("search_url", "api_docs_url", "legal_source_url")),
    ):
        d = DATA_DIR / sub
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.json")):
            if target_set is not None and f.resolve() not in target_set:
                continue
            for row in json.loads(f.read_text(encoding="utf-8")):
                tier = row.get("verification_tier", sub)
                for uf in url_fields:
                    reg(row.get(uf), f"{sub}/{f.name}:{uf}", tier)
                reg_arch(row.get("archive_url"), f"{sub}/{f.name}:archive_url")

    return url_sources, url_tiers, archive_only


def classify_error(err: BaseException) -> str:
    msg = str(err).lower()
    if "errno 11002" in msg or "temporary failure in name resolution" in msg or "try again" in msg:
        return "TIMEOUT_OR_CONN"
    if "getaddrinfo failed" in msg or "name or service not known" in msg or "nodename nor servname" in msg:
        return "DNS_NXDOMAIN"
    if "ssl" in msg or "certificate" in msg or isinstance(err, ssl.SSLError):
        return "TLS_ERROR"
    return "TIMEOUT_OR_CONN"


def _doh_rcode(host: str, ctx: ssl.SSLContext) -> int | None:
    """Disambiguate local DNS blocks/SERVFAIL (0/2) from true NXDOMAIN (3) via DoH JSON."""
    if not host:
        return None
    doh_headers = {"User-Agent": HEADERS["User-Agent"], "Accept": "application/dns-json"}
    for endpoint in (
        f"https://dns.google/resolve?name={host}&type=A",
        f"https://223.5.5.5/resolve?name={host}&type=A",
    ):
        try:
            req = urllib.request.Request(endpoint, method="GET", headers=doh_headers)
            with urllib.request.urlopen(req, timeout=6.0, context=ctx) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                status = payload.get("Status")
                if isinstance(status, int):
                    return status
        except Exception:
            continue
    return None


def probe_url(url: str, timeout: float = 15.0, retries: int = 1) -> dict[str, Any]:
    forb = is_forbidden_url(url)
    if forb:
        return {"url": url, "category": "FORBIDDEN_PLACEHOLDER", "status": None, "final_url": url, "plain_http": url.startswith("http://"), "error": forb}
    ctx = ssl.create_default_context(cafile=_CAFILE) if _CAFILE else ssl.create_default_context()
    last: dict[str, Any] | None = None
    for attempt in range(max(1, retries + 1)):
        req = urllib.request.Request(url, method="GET", headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                try:
                    resp.read(512)
                except Exception:
                    pass
                return {"url": url, "category": "OK", "status": resp.status, "final_url": resp.geturl(), "plain_http": url.startswith("http://"), "error": None}
        except urllib.error.HTTPError as e:
            code = e.code
            cat = (
                "WAF_OR_RATE_LIMIT"
                if code in (307, 308, 401, 403, 405, 406, 429, 503, 521)
                else ("SERVER_5XX_TRANSIENT" if 500 <= code < 600 else "HTTP_HARD_ERROR")
            )
            last = {"url": url, "category": cat, "status": code, "final_url": getattr(e, "url", url), "plain_http": url.startswith("http://"), "error": f"HTTP {code}"}
            if cat == "HTTP_HARD_ERROR" and code in (400, 404, 410):
                break
        except Exception as e:
            cat = classify_error(e)
            err_msg = f"{type(e).__name__}: {str(e)[:160]}"
            if cat == "TLS_ERROR" and "unable to get local issuer certificate" in err_msg.lower():
                err_msg = f"{err_msg} [missing intermediate CA chain on server]"
            last = {"url": url, "category": cat, "status": None, "final_url": url, "plain_http": url.startswith("http://"), "error": err_msg}
        if attempt < retries:
            time.sleep(0.5)
    assert last is not None
    if last["category"] == "DNS_NXDOMAIN":
        host = (urlparse(url).hostname or "").lower()
        rcode = _doh_rcode(host, ctx)
        if rcode in (0, 2):
            last["category"] = "TIMEOUT_OR_CONN"
            last["error"] = f"{last['error']} [DoH RCODE={rcode}: regional DNS/SERVFAIL]"
        elif rcode == 3:
            last["error"] = f"{last['error']} [DoH RCODE=3: confirmed NXDOMAIN]"
    return last


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Audit HTTP reachability of cited URLs.")
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--fail-on-hard-errors", action="store_true")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--files", nargs="+", type=Path, default=None)
    parser.add_argument("--include-archives", action="store_true")
    args = parser.parse_args()
    socket.setdefaulttimeout(args.timeout)

    url_sources, url_tiers, archive_only = collect_urls(args.files, args.include_archives)
    urls = sorted(url_sources.keys())
    ca_label = "certifi" if _CAFILE else "system"
    print(f"Auditing {len(urls)} unique cited URLs (GET, ca={ca_label}, workers={args.workers}, timeout={args.timeout}s, retries={args.retries})...", flush=True)
    if archive_only:
        print(f"Performing local hygiene checks only on {len(archive_only)} archive_url snapshot(s) (pass --include-archives to HTTP-probe them).", flush=True)

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for res in ex.map(lambda u: probe_url(u, timeout=args.timeout, retries=args.retries), urls):
            res["sources"] = url_sources[res["url"]]
            res["tiers"] = sorted(url_tiers[res["url"]])
            results.append(res)

    archive_hygiene_errors: list[dict[str, Any]] = []
    for aurl, asrcs in sorted(archive_only.items()):
        reason = is_forbidden_url(aurl)
        if reason:
            archive_hygiene_errors.append({
                "url": aurl,
                "category": "FORBIDDEN_PLACEHOLDER",
                "status": None,
                "final_url": aurl,
                "plain_http": aurl.startswith("http://"),
                "error": reason,
                "sources": asrcs,
                "tiers": ["archive"],
            })
        elif aurl.startswith("http://"):
            archive_hygiene_errors.append({
                "url": aurl,
                "category": "PLAIN_HTTP_ARCHIVE",
                "status": None,
                "final_url": aurl,
                "plain_http": True,
                "error": "plain http:// archive_url",
                "sources": asrcs,
                "tiers": ["archive"],
            })

    buckets: dict[str, list[dict[str, Any]]] = {
        "OK": [], "WAF_OR_RATE_LIMIT": [], "SERVER_5XX_TRANSIENT": [], "HTTP_HARD_ERROR": [],
        "DNS_NXDOMAIN": [], "TLS_ERROR": [], "TIMEOUT_OR_CONN": [], "FORBIDDEN_PLACEHOLDER": [],
    }
    plain_http_urls: list[dict[str, Any]] = []
    tier_breakdown: dict[str, Counter[str]] = {}
    for r in results:
        buckets[r["category"]].append(r)
        if r["plain_http"]:
            plain_http_urls.append(r)
        for t in r["tiers"]:
            tier_breakdown.setdefault(t, Counter())[r["category"]] += 1
    for item in archive_hygiene_errors:
        if item["category"] == "FORBIDDEN_PLACEHOLDER":
            buckets["FORBIDDEN_PLACEHOLDER"].append(item)
        if item["plain_http"]:
            plain_http_urls.append(item)

    summary = {k: len(v) for k, v in buckets.items()}
    print("Summary: " + " | ".join(f"{k}={summary[k]}" for k in buckets), flush=True)
    if plain_http_urls:
        print(f"Warning: {len(plain_http_urls)} plain http:// URL(s) detected.", flush=True)

    print("\n=== Per-Tier Reachability ===")
    for t in sorted(tier_breakdown):
        c = tier_breakdown[t]
        print(f"  {t:<28}: " + ", ".join(f"{k}={c[k]}" for k in sorted(c)))

    for cat in ("FORBIDDEN_PLACEHOLDER", "HTTP_HARD_ERROR", "DNS_NXDOMAIN", "SERVER_5XX_TRANSIENT", "TLS_ERROR", "TIMEOUT_OR_CONN", "WAF_OR_RATE_LIMIT"):
        if buckets[cat]:
            print(f"\n=== {cat} ({len(buckets[cat])}) ===")
            for item in buckets[cat]:
                st = item["status"] if item["status"] is not None else "ERR"
                print(f"  [{st}] {item['url']} | {item['error'] or ''} :: {item['sources']}")

    if plain_http_urls:
        print(f"\n=== PLAIN_HTTP_WARNING ({len(plain_http_urls)}) ===")
        for item in plain_http_urls:
            print(f"  [HTTP] {item['url']} :: {item['sources']}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "total": len(urls),
            "ca_bundle": ca_label,
            "summary": summary,
            "plain_http_count": len(plain_http_urls),
            "tier_breakdown": {t: dict(c) for t, c in sorted(tier_breakdown.items())},
            "results": results,
        }
        args.json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nWrote URL audit report to {args.json_out}")

    hard_fails = summary["FORBIDDEN_PLACEHOLDER"] + summary["HTTP_HARD_ERROR"] + summary["DNS_NXDOMAIN"]
    if args.fail_on_hard_errors and hard_fails > 0:
        print(f"\nFAILED: {hard_fails} hard URL error(s) detected.", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
