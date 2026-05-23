# Moonlight – Generic Reverse Proxy

A FastAPI service that acts as a generic reverse proxy to external sports APIs.  
A single `POST /proxy/execute` endpoint routes requests by `operationType` through a **Decision Mapper** to a provider adapter (currently OpenLiga DB), normalises the response, and emits structured audit logs.

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Optional: copy `.env.example` → `.env` and override any settings before starting.

---

## API

### `POST /proxy/execute`

```json
{
  "operationType": "<string>",
  "payload": { "...operation-specific fields..." }
}
```

---

## Operations

### 1. ListLeagues

Returns all leagues available in the upstream.

**Payload** – no required fields:

```json
{}
```

**Normalized response:**

```json
{
  "leagues": [
    {
      "leagueId": 4500,
      "leagueName": "Bundesliga 2021/22",
      "leagueShortcut": "bl1",
      "leagueSeason": "2021",
      "sport": "Football"
    }
  ]
}
```

**Example request:**

```bash
curl -X POST http://localhost:8000/proxy/execute \
  -H "Content-Type: application/json" \
  -d '{"operationType":"ListLeagues","payload":{}}'
```

---

### 2. GetLeagueMatches

Returns all matches for a given league and season.

**Payload:**

| Field            | Type    | Required | Description                    |
| ---------------- | ------- | :------: | ------------------------------ |
| `leagueShortcut` | string  |    ✓     | League code, e.g. `"bl1"`      |
| `leagueSeason`   | integer |    ✓     | Season start year, e.g. `2023` |

```json
{ "leagueShortcut": "bl1", "leagueSeason": 2023 }
```

**Normalized response:**

```json
{
  "matches": [
    {
      "matchId": 66715,
      "matchDateTime": "2023-08-18T20:30:00",
      "team1": { "id": 40, "name": "FC Bayern München" },
      "team2": { "id": 131, "name": "Werder Bremen" },
      "score": { "team1": 4, "team2": 0 },
      "isFinished": true
    }
  ]
}
```

**Example request:**

```bash
curl -X POST http://localhost:8000/proxy/execute \
  -H "Content-Type: application/json" \
  -d '{"operationType":"GetLeagueMatches","payload":{"leagueShortcut":"bl1","leagueSeason":2023}}'
```

---

### 3. GetTeam

Returns information for a single team.  
OpenLiga has no direct "team by ID" endpoint, so this calls `GET /getavailableteams/{leagueShortcut}/{leagueSeason}` and filters by `teamId`.

**Payload:**

| Field            | Type    | Required | Description               |
| ---------------- | ------- | :------: | ------------------------- |
| `teamId`         | integer |    ✓     | Team identifier           |
| `leagueShortcut` | string  |    ✓     | League code, e.g. `"bl1"` |
| `leagueSeason`   | integer |    ✓     | Season start year         |

```json
{ "teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023 }
```

**Normalized response:**

```json
{
  "teamId": 40,
  "teamName": "FC Bayern München",
  "shortName": "FCB",
  "teamIconUrl": "https://www.openligadb.de/images/teams/fc-bayern-munchen.png"
}
```

**Example request:**

```bash
curl -X POST http://localhost:8000/proxy/execute \
  -H "Content-Type: application/json" \
  -d '{"operationType":"GetTeam","payload":{"teamId":40,"leagueShortcut":"bl1","leagueSeason":2023}}'
```

---

### 4. GetMatch

Returns a single match by ID.

**Payload:**

| Field     | Type    | Required | Description      |
| --------- | ------- | :------: | ---------------- |
| `matchId` | integer |    ✓     | Match identifier |

```json
{ "matchId": 66715 }
```

**Normalized response:**

```json
{
  "matchId": 66715,
  "matchDateTime": "2023-08-18T20:30:00",
  "team1": { "id": 40, "name": "FC Bayern München" },
  "team2": { "id": 131, "name": "Werder Bremen" },
  "score": { "team1": 4, "team2": 0 },
  "isFinished": true,
  "league": {
    "id": 4621,
    "name": "Bundesliga 2023/2024",
    "shortcut": "bl1"
  }
}
```

**Example request:**

```bash
curl -X POST http://localhost:8000/proxy/execute \
  -H "Content-Type: application/json" \
  -d '{"operationType":"GetMatch","payload":{"matchId":66715}}'
```

---

## Architecture

### How the Decision Mapper Works (`decision_mapper.py`)

`OPERATION_MAP` maps each `operationType` string to an `OperationDef`:

```
OPERATION_MAP = {
  "ListLeagues":      OperationDef(required_fields=(),                               provider_method="list_leagues"),
  "GetLeagueMatches": OperationDef(required_fields=("leagueShortcut","leagueSeason"), provider_method="get_league_matches"),
  "GetTeam":          OperationDef(required_fields=("teamId","leagueShortcut","leagueSeason"), provider_method="get_team"),
  "GetMatch":         OperationDef(required_fields=("matchId",),                     provider_method="get_match"),
}
```

Request flow inside `POST /proxy/execute`:

```
Incoming request
      │
      ▼
OPERATION_MAP.get(operationType)  ──► 400  {"error": "Unknown operationType"}
      │
      ▼
validate(required_fields, payload) ──► 400  {"error": "Payload validation failed", "details": {...}}
      │
      ▼
provider.<provider_method>(payload)──► 429/502/404  upstream error responses
      │
      ▼
normalize(operationType, raw_data)
      │
      ▼
200  Stable JSON response
```

Each normalizer (`_normalize_leagues`, `_normalize_matches`, `_normalize_team`, `_normalize_match`) extracts only the stable fields the caller cares about, hiding all upstream-specific naming from the consumer.

To **add a new operation**: add one `OperationDef` to `OPERATION_MAP` and one `_normalize_<name>` function — no changes to the proxy/routing layer.

---

### Adapter Interface (`providers/base.py`)

```python
class SportsProvider(ABC):
    async def list_leagues(self, payload: dict)       -> tuple[Any, str]: ...
    async def get_league_matches(self, payload: dict) -> tuple[Any, str]: ...
    async def get_team(self, payload: dict)           -> tuple[Any, str]: ...
    async def get_match(self, payload: dict)          -> tuple[Any, str]: ...
```

Every method returns `(raw_data, target_url)`. `target_url` is the exact URL called upstream and is included in the audit log (never contains secrets).

### OpenLiga Adapter (`providers/openliga.py`)

`OpenLigaAdapter` maps the four interface methods to OpenLiga endpoints:

| Method               | OpenLiga URL                                                                    |
| -------------------- | ------------------------------------------------------------------------------- |
| `list_leagues`       | `GET /getavailableleagues`                                                      |
| `get_league_matches` | `GET /getmatchdata/{leagueShortcut}/{leagueSeason}`                             |
| `get_team`           | `GET /getavailableteams/{leagueShortcut}/{leagueSeason}` → filtered by `teamId` |
| `get_match`          | `GET /getmatchdata/{matchId}` (integer ID disambiguates from league shortcut)   |

**Swapping providers:** implement `SportsProvider`, register the class in `providers/registry.py`, set `PROVIDER=<name>` in the environment. Zero changes to the proxy or decision-mapper code.

---

## Rate Limits & Backoff Configuration

All settings are environment variables (or fields in a `.env` file):

| Variable               | Default    | Description                              |
| ---------------------- | ---------- | ---------------------------------------- |
| `PROVIDER`             | `openliga` | Active provider name                     |
| `RATE_LIMIT_MAX_CALLS` | `60`       | Max upstream calls allowed in the window |
| `RATE_LIMIT_PERIOD`    | `60.0`     | Sliding-window length in seconds         |
| `RETRY_MAX_ATTEMPTS`   | `3`        | Max attempts before returning 502        |
| `RETRY_BASE_DELAY`     | `0.5`      | Initial backoff delay in seconds         |
| `RETRY_MAX_DELAY`      | `10.0`     | Maximum backoff cap in seconds           |

**Rate limiter** – sliding window using a `deque` of timestamps protected by a `threading.Lock`. Raises `RateLimitError` (→ 429) immediately when the window is full.

**Backoff formula** – on 429, 5xx, or timeout:

```
delay = min(RETRY_BASE_DELAY × 2^attempt, RETRY_MAX_DELAY) + uniform(0, 0.5s)
```

---

## Log Format

All logs go to **stdout** as newline-delimited JSON. Two log types per request:

### Middleware – request in

```json
{
  "log_type": "middleware",
  "event": "request_in",
  "request_id": "a1b2c3d4-e5f6-...",
  "method": "POST",
  "path": "/proxy/execute",
  "headers": {
    "host": "localhost:8000",
    "content-type": "application/json",
    "content-length": "58"
  },
  "body_size": "58"
}
```

### Middleware – response out

```json
{
  "log_type": "middleware",
  "event": "response_out",
  "request_id": "a1b2c3d4-e5f6-...",
  "status_code": 200,
  "body_size": 1842,
  "body_preview": "{\"matches\": [{\"matchId\": 66715, ..."
}
```

### Audit – success

```json
{
  "log_type": "audit",
  "request_id": "a1b2c3d4-e5f6-...",
  "timestamp": "2026-05-21T10:00:00.123456+00:00",
  "operation_type": "GetLeagueMatches",
  "validation_outcome": "pass",
  "validation_errors": [],
  "provider": "openliga",
  "target_url": "https://api.openligadb.de/getmatchdata/bl1/2023",
  "upstream_status": 200,
  "latency_ms": 312.47,
  "outcome": "success",
  "error_detail": null
}
```

### Audit – validation failure

```json
{
  "log_type": "audit",
  "request_id": "b2c3d4e5-...",
  "timestamp": "2026-05-21T10:00:01.000000+00:00",
  "operation_type": "GetLeagueMatches",
  "validation_outcome": "fail",
  "validation_errors": ["Missing required field: leagueSeason"],
  "provider": "openliga",
  "target_url": null,
  "upstream_status": null,
  "latency_ms": null,
  "outcome": "error",
  "error_detail": "validation_failure"
}
```

---

## Error Responses

| Scenario                       | HTTP | Body                                                                                      |
| ------------------------------ | ---- | ----------------------------------------------------------------------------------------- |
| Unknown `operationType`        | 400  | `{"error": "Unknown operationType: 'Foo'"}`                                               |
| Missing required field         | 400  | `{"error": "Payload validation failed", "details": {"missing_fields": ["leagueSeason"]}}` |
| Rate limit exceeded            | 429  | `{"error": "Rate limit exceeded for upstream provider"}`                                  |
| Upstream 404                   | 404  | `{"error": "Resource not found"}`                                                         |
| Upstream failure after retries | 502  | `{"error": "Upstream API failed"}`                                                        |
