# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

This repo investigates why Six Flags All-Parks season pass entitlements only appear at certain parks in the Six Flags app. It uses **mitmproxy** to intercept and capture API traffic from the mobile app, then compares responses across parks.

## Dependencies

```bash
pip install mitmproxy requests
```

## Workflow

### 1. Capture traffic from a park

Configure your phone's WiFi proxy to your machine IP on port 8080, install the mitmproxy CA cert (visit http://mitm.it on the phone), then:

```bash
mitmproxy -s capture_entitlements.py
```

Captured JSON responses are saved to `captures/`. Organize captures by park into subdirectories (e.g., `captures/park-working/`, `captures/park-not-working/`).

### 2. Compare captures between parks

```bash
python compare_entitlements.py captures/park-working/ captures/park-not-working/
```

## Architecture

- **`capture_entitlements.py`** — mitmproxy addon script. Hooks into `response()` for each completed request. Filters to Six Flags domains (`sixflags.com`, `sixflags-api`, `sfmm`), then checks if the URL or response body contains entitlement-related keywords. Matching responses are saved as timestamped JSON to `captures/`.

- **`compare_entitlements.py`** — Standalone script that loads two directories of capture JSONs, extracts entitlement-related fields recursively, and diffs matching endpoints side-by-side to highlight what differs between working and non-working parks.

- **`captures/`** — Output directory (not committed). Organize by park subdirectory before running comparisons.

- **`notes.md`** — Investigation findings template (parks tested, observed endpoints, key differences, conclusions).
