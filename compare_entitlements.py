"""
compare_entitlements.py — Compare captured API responses between parks.

Usage:
    python compare_entitlements.py captures/park-working/ captures/park-not-working/

This will diff the entitlement-related fields between two sets of captures
to identify what's different between a park where your pass works vs. doesn't.
"""

import json
import os
import re
import sys
from pathlib import Path

# Park identifier segments commonly embedded in URL paths or query strings.
# These will be normalized to {PARK_ID} so equivalent endpoints at different
# parks can be matched against each other.
_PARK_ID_PATTERNS = [
    re.compile(r"/parks?/([^/?&]+)", re.IGNORECASE),
    re.compile(r"[?&]park(?:Id|_id|ID)?=([^&]+)", re.IGNORECASE),
]


def normalize_url(url: str) -> str:
    """
    Strip park-specific segments from a URL so the same logical endpoint at
    two different parks produces an identical normalized key.

    e.g.
      /api/v2/parks/magic-mountain/entitlements?foo=bar
      /api/v2/parks/great-adventure/entitlements?foo=bar
    both become:
      /api/v2/parks/{PARK_ID}/entitlements?foo=bar
    """
    for pattern in _PARK_ID_PATTERNS:
        url = pattern.sub(lambda m: m.group(0).replace(m.group(1), "{PARK_ID}"), url)
    return url


def load_captures(directory: str) -> list[dict]:
    captures = []
    for filepath in sorted(Path(directory).glob("*.json")):
        with open(filepath) as f:
            captures.append({"file": str(filepath), "data": json.load(f)})
    return captures


def extract_entitlement_fields(body, path="") -> dict:
    """Recursively extract fields that look entitlement-related."""
    results = {}
    interesting = ["park", "entitlement", "valid", "access", "status", "membership", "benefit", "pass"]

    if isinstance(body, dict):
        for key, val in body.items():
            full_path = f"{path}.{key}" if path else key
            if any(k in key.lower() for k in interesting):
                results[full_path] = val
            if isinstance(val, (dict, list)):
                results.update(extract_entitlement_fields(val, full_path))
    elif isinstance(body, list):
        for i, item in enumerate(body):
            results.update(extract_entitlement_fields(item, f"{path}[{i}]"))

    return results


def compare_captures(dir_a: str, dir_b: str):
    captures_a = load_captures(dir_a)
    captures_b = load_captures(dir_b)

    print(f"\n{'='*60}")
    print(f"  Comparing entitlement captures")
    print(f"  WORKING:     {dir_a} ({len(captures_a)} files)")
    print(f"  NOT WORKING: {dir_b} ({len(captures_b)} files)")
    print(f"{'='*60}\n")

    # Print all unique endpoints seen in each
    print("── Endpoints in WORKING captures ──")
    for c in captures_a:
        print(f"  {c['data']['request']['method']} {c['data']['request']['url']}")

    print("\n── Endpoints in NOT-WORKING captures ──")
    for c in captures_b:
        print(f"  {c['data']['request']['method']} {c['data']['request']['url']}")

    print("\n── Entitlement Field Comparison ──")

    # For each capture, extract and display entitlement fields
    print("\n[WORKING park entitlement fields]")
    for c in captures_a:
        body = c["data"]["response"].get("body")
        if body:
            fields = extract_entitlement_fields(body)
            if fields:
                print(f"\n  From: {c['file']}")
                for k, v in fields.items():
                    print(f"    {k}: {v}")

    print("\n[NOT-WORKING park entitlement fields]")
    for c in captures_b:
        body = c["data"]["response"].get("body")
        if body:
            fields = extract_entitlement_fields(body)
            if fields:
                print(f"\n  From: {c['file']}")
                for k, v in fields.items():
                    print(f"    {k}: {v}")

    # Match endpoints across both sets using normalized URLs so park-specific
    # path segments don't prevent matching (e.g. /parks/magic-mountain/ vs
    # /parks/great-adventure/ are treated as the same endpoint).
    print("\n── Diffing matched endpoints (URLs normalized for park segments) ──")

    def keyed(captures):
        result = {}
        for c in captures:
            raw_url = c["data"]["request"]["url"]
            key = normalize_url(raw_url)
            result[key] = c
        return result

    keyed_a = keyed(captures_a)
    keyed_b = keyed(captures_b)
    common = set(keyed_a.keys()) & set(keyed_b.keys())

    if not common:
        print("  No matching endpoint URLs found between the two sets.")
        print("  Tip: Make sure you navigate to the same screens in both parks.")
        print()
        print("  Normalized URLs in WORKING captures:")
        for k in keyed_a:
            print(f"    {k}")
        print("  Normalized URLs in NOT-WORKING captures:")
        for k in keyed_b:
            print(f"    {k}")
    else:
        for norm_url in sorted(common):
            ca = keyed_a[norm_url]
            cb = keyed_b[norm_url]
            print(f"\n  Endpoint (normalized): {norm_url}")
            print(f"    WORKING actual URL:     {ca['data']['request']['url']}")
            print(f"    NOT-WORKING actual URL: {cb['data']['request']['url']}")
            fields_a = extract_entitlement_fields(ca["data"]["response"].get("body") or {})
            fields_b = extract_entitlement_fields(cb["data"]["response"].get("body") or {})
            all_keys = set(fields_a.keys()) | set(fields_b.keys())

            diffs = []
            same = []
            for key in sorted(all_keys):
                val_a = fields_a.get(key, "<missing>")
                val_b = fields_b.get(key, "<missing>")
                if val_a != val_b:
                    diffs.append((key, val_a, val_b))
                else:
                    same.append((key, val_a))

            if diffs:
                print(f"  !! {len(diffs)} difference(s) found !!")
                for key, val_a, val_b in diffs:
                    print(f"    DIFF  {key}:")
                    print(f"      WORKING:     {val_a}")
                    print(f"      NOT-WORKING: {val_b}")
            else:
                print("  No differences in entitlement fields for this endpoint.")

            if same:
                print(f"  ({len(same)} field(s) identical — run with --verbose to see them)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python compare_entitlements.py <working-dir> <not-working-dir>")
        sys.exit(1)
    compare_captures(sys.argv[1], sys.argv[2])
