"""
capture_entitlements.py — mitmproxy script to capture Six Flags entitlement API responses.

Usage:
    mitmproxy -s capture_entitlements.py

This will intercept Six Flags app traffic and save entitlement-related
responses to the captures/ directory for comparison.
"""

import json
import os
from datetime import datetime
from mitmproxy import http

# Keywords that suggest entitlement-related endpoints
ENTITLEMENT_KEYWORDS = [
    "entitlement",
    "membership",
    "pass",
    "season",
    "benefit",
    "access",
    "privilege",
    "redemption",
    "guest",
    "ticket",
]

# Post-merger: Six Flags Entertainment Corporation operates both legacy
# Six Flags parks and former Cedar Fair parks. Include domains for both.
SIX_FLAGS_DOMAINS = [
    # Legacy Six Flags
    "sixflags.com",
    "sixflags-api",
    "sfmm",             # Magic Mountain shorthand sometimes used in API subdomains
    # Legacy Cedar Fair (still active post-merger during IT transition)
    "cedarfair.com",
    "cedarpoint.com",
    "kingsisland.com",
    "canadaswonderland.com",
    "carowinds.com",
    "valleyfair.com",
    "worldsoffun.com",
    "knotts.com",
    "michigansadventure.com",
    "visitkingsdominioncom",
    "dorneyfark.com",
    # Merged entity — possible new domains
    "sfec.com",
    "sixflagsent.com",
]

# Directory to save captures — relative to this script's location
CAPTURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")


def is_six_flags_request(flow: http.HTTPFlow) -> bool:
    host = flow.request.pretty_host.lower()
    return any(domain in host for domain in SIX_FLAGS_DOMAINS)


def is_entitlement_related(flow: http.HTTPFlow) -> bool:
    url = flow.request.pretty_url.lower()
    body = ""
    if flow.response and flow.response.content:
        try:
            body = flow.response.content.decode("utf-8", errors="ignore").lower()
        except Exception:
            pass
    return any(kw in url or kw in body for kw in ENTITLEMENT_KEYWORDS)


def redact_auth(headers: dict) -> dict:
    """Return headers with sensitive values redacted for safe logging."""
    sensitive = {"authorization", "x-auth-token", "cookie", "x-session-token", "x-api-key"}
    redacted = {}
    for k, v in headers.items():
        if k.lower() in sensitive:
            # Keep prefix to help identify token type/format, redact the rest
            redacted[k] = v[:20] + "…[REDACTED]" if len(v) > 20 else "[REDACTED]"
        else:
            redacted[k] = v
    return redacted


def detect_park_from_url(url: str) -> str | None:
    """Try to extract a park identifier from the URL path."""
    import re
    # Common patterns: /parks/{parkId}, /park/{name}, ?parkId=, ?park=
    for pattern in [
        r"/parks?/([^/?&]+)",
        r"[?&]park(?:Id|_id|ID)?=([^&]+)",
    ]:
        m = re.search(pattern, url, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


def save_capture(flow: http.HTTPFlow):
    os.makedirs(CAPTURES_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    park = detect_park_from_url(flow.request.pretty_url)
    park_slug = f"_{park}" if park else ""
    filename = f"{timestamp}{park_slug}_{flow.request.pretty_host}.json"
    filepath = os.path.join(CAPTURES_DIR, filename)

    # Try to pretty-print JSON response body
    response_body = None
    if flow.response and flow.response.content:
        try:
            response_body = json.loads(flow.response.content)
        except Exception:
            response_body = flow.response.content.decode("utf-8", errors="ignore")

    # Try to parse request body
    request_body = None
    if flow.request.content:
        try:
            request_body = json.loads(flow.request.content)
        except Exception:
            request_body = flow.request.content.decode("utf-8", errors="ignore")

    capture = {
        "timestamp": timestamp,
        "detected_park": park,
        "request": {
            "method": flow.request.method,
            "url": flow.request.pretty_url,
            "headers": redact_auth(dict(flow.request.headers)),
            "body": request_body,
        },
        "response": {
            "status_code": flow.response.status_code if flow.response else None,
            "headers": dict(flow.response.headers) if flow.response else {},
            "body": response_body,
        },
    }

    with open(filepath, "w") as f:
        json.dump(capture, f, indent=2, default=str)

    park_label = f" [park={park}]" if park else ""
    print(f"[+] Captured{park_label}: {flow.request.pretty_url} → {filepath}")

    # Print a quick summary of any park/entitlement-related fields in the response
    if response_body and isinstance(response_body, dict):
        _print_entitlement_summary(response_body)


def _print_entitlement_summary(data: dict, depth=0, max_depth=4):
    """Recursively look for park/entitlement-related keys and print them."""
    if depth > max_depth:
        return
    interesting_keys = ["park", "parkId", "entitlement", "valid", "parks", "access", "status", "memberships"]
    for key, val in data.items():
        if any(k.lower() in key.lower() for k in interesting_keys):
            print(f"    {'  ' * depth}[entitlement field] {key}: {val}")
        elif isinstance(val, dict):
            _print_entitlement_summary(val, depth + 1, max_depth)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    _print_entitlement_summary(item, depth + 1, max_depth)


def response(flow: http.HTTPFlow):
    """Called by mitmproxy for each completed request/response pair."""
    if not is_six_flags_request(flow):
        return

    if is_entitlement_related(flow):
        save_capture(flow)
    else:
        # Still log all Six Flags URLs so you can spot interesting endpoints
        print(f"[~] Six Flags (non-entitlement): {flow.request.method} {flow.request.pretty_url}")
