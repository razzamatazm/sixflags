# Six Flags Entitlement Investigation

## Problem
All-Parks season pass entitlements are only appearing at certain parks in the Six Flags app/backend, but should be valid at all parks.

## Pass Info
- Pass Type: All Parks
- Issue: Entitlements missing at some parks but present at others
- Context: Post-merger (Six Flags + Cedar Fair) — both legacy chains' parks should be covered

## Hypothesis
The entitlement data returned from the Six Flags API likely varies by park context (e.g., a park-specific endpoint or a `parkId` parameter). The backend may be filtering or misconfiguring entitlements per park rather than applying them globally — or former Cedar Fair parks are using a different entitlement system that hasn't been fully unified post-merger.

## Investigation Method
Using **mitmproxy** to intercept HTTP traffic from the Six Flags mobile app, comparing API responses between parks where entitlements show correctly vs. where they don't.

## Setup

### Prerequisites
```bash
pip install mitmproxy requests
```

### Capturing Traffic
1. Install mitmproxy on your machine
2. Configure your phone's WiFi proxy to point to your machine's IP on port 8080
3. Install the mitmproxy CA cert on your phone (visit http://mitm.it on the phone)
4. Run the capture script **from the project root**:
```bash
mitmproxy -s capture_entitlements.py
```
5. Open the Six Flags app and navigate to each park's page
6. Captured responses will be saved to `captures/` (created automatically)

### Analyzing a Single Park's Captures (start here)
```bash
python analyze_entitlements.py captures/magic-mountain/
```
This shows: park IDs found, entitlement arrays, access/validity flags, and auth token prefixes.

### Comparing Two Parks
```bash
python compare_entitlements.py captures/working-park/ captures/broken-park/
```

## What to Look For

### Strong signals
- **Entitlement array empty vs. non-empty** at the same endpoint — backend is filtering by park
- **`valid: false`** or **`status: denied`** in broken-park responses — explicit rejection
- **Different auth token prefixes** across parks — tokens may be park-scoped

### Likely root causes (post-merger)
1. **Park-scoped entitlement lookup**: Backend queries `WHERE park_id = X AND pass_id = Y` instead of just `WHERE pass_id = Y`, so only parks where the entitlement row explicitly exists return results
2. **Legacy system mismatch**: Cedar Fair parks use a different `parkId` namespace; the All-Parks pass was created in the Six Flags system and doesn't have matching rows in the Cedar Fair entitlement table
3. **Incomplete data migration**: Some parks' entitlement mappings weren't migrated when the systems merged
4. **Auth scope on token**: The JWT/session token issued at login encodes a park list; if that list is incomplete, the backend silently drops entitlements for unlisted parks

## Parks Status
| Park | Entitlements Showing? | Notes |
|------|-----------------------|-------|
|      |                       |       |

## Findings
See `notes.md` for observations and conclusions.
