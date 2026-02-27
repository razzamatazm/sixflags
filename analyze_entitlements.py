"""
analyze_entitlements.py — Summarize entitlement data from a single captures directory.

Usage:
    python analyze_entitlements.py captures/

Useful for a first-pass inspection of what the app is actually receiving before
you have a second park to compare against.

Things it surfaces:
  - All endpoints hit
  - Which park IDs appeared
  - Whether entitlement arrays are present and non-empty
  - Pass types found in any response
  - Auth token prefixes (to spot if tokens are park-scoped)
  - Any explicit "valid: false" / "access: denied" signals
"""

import json
import sys
import re
from pathlib import Path
from collections import defaultdict


# ── helpers ──────────────────────────────────────────────────────────────────

def load_captures(directory: str) -> list[dict]:
    captures = []
    for filepath in sorted(Path(directory).glob("*.json")):
        with open(filepath) as f:
            try:
                captures.append({"file": str(filepath), "data": json.load(f)})
            except json.JSONDecodeError as e:
                print(f"  [warn] Could not parse {filepath}: {e}")
    return captures


def walk(obj, path=""):
    """Yield (dotted_path, value) for every scalar in a nested JSON structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def find_values_for_keys(obj, *keys) -> list:
    """Return all values whose path contains any of the given key names."""
    results = []
    keys_lower = [k.lower() for k in keys]
    for path, val in walk(obj):
        path_lower = path.lower()
        if any(k in path_lower for k in keys_lower):
            results.append((path, val))
    return results


def extract_auth_prefix(headers: dict) -> str | None:
    for h in ("authorization", "x-auth-token", "x-session-token"):
        val = headers.get(h) or headers.get(h.title())
        if val:
            # Show up to first 30 chars to identify token type without leaking it
            return val[:30] + ("…" if len(val) > 30 else "")
    return None


# ── main analysis ─────────────────────────────────────────────────────────────

def analyze(directory: str):
    captures = load_captures(directory)
    if not captures:
        print(f"No .json captures found in: {directory}")
        sys.exit(1)

    print(f"\n{'='*64}")
    print(f"  Entitlement Analysis: {directory}")
    print(f"  {len(captures)} capture(s)")
    print(f"{'='*64}\n")

    # ── 1. All endpoints ──────────────────────────────────────────────────────
    print("── 1. Endpoints observed ──")
    for c in captures:
        req = c["data"]["request"]
        status = c["data"]["response"].get("status_code", "?")
        print(f"  [{status}] {req['method']} {req['url']}")

    # ── 2. Park IDs seen in URLs and response bodies ──────────────────────────
    print("\n── 2. Park IDs detected ──")
    park_id_pattern = re.compile(
        r"/parks?/([^/?&\s]{2,})|[?&]park(?:Id|_id|ID)?=([^&\s]+)",
        re.IGNORECASE,
    )
    all_park_ids: set[str] = set()

    for c in captures:
        url = c["data"]["request"]["url"]
        for m in park_id_pattern.finditer(url):
            pid = m.group(1) or m.group(2)
            all_park_ids.add(pid)

        body = c["data"]["response"].get("body")
        if body:
            for path, val in find_values_for_keys(body, "parkId", "park_id", "parkCode", "park"):
                if isinstance(val, (str, int)) and str(val).strip():
                    all_park_ids.add(str(val))

    if all_park_ids:
        for pid in sorted(all_park_ids):
            print(f"  {pid}")
    else:
        print("  (none detected — park context may be in headers or cookies)")

    # ── 3. Entitlement arrays ─────────────────────────────────────────────────
    print("\n── 3. Entitlement / membership data ──")
    for c in captures:
        body = c["data"]["response"].get("body")
        if not body:
            continue
        hits = find_values_for_keys(body, "entitlement", "membership", "pass", "season", "benefit")
        if hits:
            print(f"\n  {Path(c['file']).name}")
            for path, val in hits:
                if isinstance(val, list):
                    print(f"    {path}: [{len(val)} item(s)]")
                    for i, item in enumerate(val[:5]):   # show first 5
                        print(f"      [{i}] {json.dumps(item, default=str)[:200]}")
                    if len(val) > 5:
                        print(f"      … and {len(val) - 5} more")
                elif isinstance(val, dict):
                    print(f"    {path}: {{ {len(val)} key(s) }}")
                    for k, v in list(val.items())[:8]:
                        print(f"      {k}: {v}")
                else:
                    print(f"    {path}: {val}")

    # ── 4. Access / validity signals ─────────────────────────────────────────
    print("\n── 4. Access / validity signals ──")
    flag_keys = ["valid", "access", "status", "allowed", "denied", "blocked", "active", "enabled"]
    found_any = False
    for c in captures:
        body = c["data"]["response"].get("body")
        if not body:
            continue
        hits = find_values_for_keys(body, *flag_keys)
        if hits:
            found_any = True
            print(f"\n  {Path(c['file']).name}")
            for path, val in hits:
                # Highlight potential problems
                marker = ""
                if isinstance(val, bool) and not val:
                    marker = "  ← !! FALSE"
                elif isinstance(val, str) and val.lower() in ("false", "denied", "blocked", "inactive", "disabled", "0"):
                    marker = "  ← !! DENIED/INACTIVE"
                print(f"    {path}: {val}{marker}")
    if not found_any:
        print("  (no explicit valid/access/status fields found)")

    # ── 5. Auth token prefixes (to spot park-scoped tokens) ──────────────────
    print("\n── 5. Auth token prefixes (first 30 chars, for scoping checks) ──")
    seen_tokens: set[str] = set()
    for c in captures:
        headers = c["data"]["request"].get("headers", {})
        prefix = extract_auth_prefix(headers)
        if prefix:
            seen_tokens.add(prefix)
    if seen_tokens:
        for t in sorted(seen_tokens):
            print(f"  {t}")
        if len(seen_tokens) > 1:
            print("  !! Multiple distinct token prefixes — tokens may be park-scoped !!")
        else:
            print("  (single token prefix — consistent across requests, good)")
    else:
        print("  (no Authorization / x-auth-token headers found in captures)")

    print()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python analyze_entitlements.py <captures-dir>")
        sys.exit(1)
    analyze(sys.argv[1])
