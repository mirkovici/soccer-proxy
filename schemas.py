"""
schemas.py – Pydantic models for all normalised API responses and per-operation
request payload shapes.  Consumed by main.py to enrich the OpenAPI/Swagger spec.
"""

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Per-operation request payload models (documentation only – the live endpoint
# accepts a freeform dict; these models describe the expected shapes.)
# ---------------------------------------------------------------------------

class ListLeaguesPayload(BaseModel):
    """No required fields."""
    model_config = {"extra": "allow"}


class GetLeagueMatchesPayload(BaseModel):
    leagueShortcut: str = Field(..., description="League code, e.g. 'bl1'", examples=["bl1"])
    leagueSeason: int = Field(..., description="Season start year, e.g. 2023", examples=[2023])


class GetTeamPayload(BaseModel):
    teamId: int = Field(..., description="Numeric team identifier", examples=[40])
    leagueShortcut: str = Field(..., description="League code, e.g. 'bl1'", examples=["bl1"])
    leagueSeason: int = Field(..., description="Season start year", examples=[2023])


class GetMatchPayload(BaseModel):
    matchId: int = Field(..., description="Numeric match identifier", examples=[66630])


# ---------------------------------------------------------------------------
# Normalised response models
# ---------------------------------------------------------------------------

class LeagueItem(BaseModel):
    leagueId: int | None
    leagueName: str | None
    leagueShortcut: str | None
    leagueSeason: str | None
    sport: str | None


class ListLeaguesResponse(BaseModel):
    leagues: list[LeagueItem]


class TeamRef(BaseModel):
    id: int | None
    name: str | None


class Score(BaseModel):
    team1: int | None
    team2: int | None


class MatchSummary(BaseModel):
    matchId: int | None
    matchDateTime: str | None
    team1: TeamRef
    team2: TeamRef
    score: Score
    isFinished: bool | None


class GetLeagueMatchesResponse(BaseModel):
    matches: list[MatchSummary]


class GetTeamResponse(BaseModel):
    teamId: int | None
    teamName: str | None
    shortName: str | None
    teamIconUrl: str | None


class LeagueRef(BaseModel):
    id: int | None
    name: str | None
    shortcut: str | None


class GetMatchResponse(MatchSummary):
    league: LeagueRef


class ErrorResponse(BaseModel):
    error: str


class ValidationErrorResponse(BaseModel):
    error: str
    details: dict


# ---------------------------------------------------------------------------
# OpenAPI extras – request body examples wired into /proxy/execute
# ---------------------------------------------------------------------------

_REQUEST_EXAMPLES = {
    "ListLeagues": {
        "summary": "List all available leagues",
        "description": "No payload fields required.",
        "value": {"operationType": "ListLeagues", "payload": {}},
    },
    "GetLeagueMatches": {
        "summary": "Get all matches for Bundesliga 2023/24",
        "value": {
            "operationType": "GetLeagueMatches",
            "payload": {"leagueShortcut": "bl1", "leagueSeason": 2023},
        },
    },
    "GetTeam": {
        "summary": "Get FC Bayern München (id=40) from Bundesliga 2023/24",
        "value": {
            "operationType": "GetTeam",
            "payload": {"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023},
        },
    },
    "GetMatch": {
        "summary": "Get a single match by ID",
        "value": {"operationType": "GetMatch", "payload": {"matchId": 66630}},
    },
}

_RESPONSE_200_EXAMPLES = {
    "ListLeagues": {
        "summary": "ListLeagues success",
        "value": {
            "leagues": [
                {
                    "leagueId": 3,
                    "leagueName": "1. Fußball-Bundesliga 2023/2024",
                    "leagueShortcut": "bl1",
                    "leagueSeason": "2023",
                    "sport": "Fußball",
                }
            ]
        },
    },
    "GetLeagueMatches": {
        "summary": "GetLeagueMatches success",
        "value": {
            "matches": [
                {
                    "matchId": 66630,
                    "matchDateTime": "2023-08-18T20:30:00",
                    "team1": {"id": 134, "name": "SV Werder Bremen"},
                    "team2": {"id": 40, "name": "FC Bayern München"},
                    "score": {"team1": 0, "team2": 4},
                    "isFinished": True,
                }
            ]
        },
    },
    "GetTeam": {
        "summary": "GetTeam success",
        "value": {
            "teamId": 40,
            "teamName": "FC Bayern München",
            "shortName": "Bayern",
            "teamIconUrl": "https://upload.wikimedia.org/wikipedia/commons/1/1f/Logo_FC_Bayern.svg",
        },
    },
    "GetMatch": {
        "summary": "GetMatch success",
        "value": {
            "matchId": 66630,
            "matchDateTime": "2023-08-18T20:30:00",
            "team1": {"id": 134, "name": "SV Werder Bremen"},
            "team2": {"id": 40, "name": "FC Bayern München"},
            "score": {"team1": 0, "team2": 4},
            "isFinished": True,
            "league": {"id": 4608, "name": "1. Fußball-Bundesliga 2023/2024", "shortcut": "bl1"},
        },
    },
}

# FastAPI `responses` dict – passed to the route decorator
RESPONSES: dict = {
    200: {
        "description": "Normalised upstream response (shape varies by `operationType`).",
        "content": {"application/json": {"examples": _RESPONSE_200_EXAMPLES}},
    },
    400: {
        "description": "Unknown `operationType` or missing required payload field.",
        "content": {
            "application/json": {
                "examples": {
                    "UnknownOperation": {
                        "summary": "Unknown operationType",
                        "value": {"error": "Unknown operationType: 'Foo'"},
                    },
                    "MissingField": {
                        "summary": "Missing required field",
                        "value": {
                            "error": "Payload validation failed",
                            "details": {"missing_fields": ["leagueSeason"]},
                        },
                    },
                }
            }
        },
    },
    404: {
        "description": "Requested resource was not found upstream.",
        "content": {
            "application/json": {"example": {"error": "Resource not found"}}
        },
    },
    429: {
        "description": "Per-process upstream rate limit exceeded.",
        "content": {
            "application/json": {
                "example": {"error": "Rate limit exceeded for upstream provider"}
            }
        },
    },
    502: {
        "description": "Upstream provider failed after all retry attempts.",
        "content": {
            "application/json": {"example": {"error": "Upstream API failed"}}
        },
    },
}

# FastAPI `openapi_extra` – merged into the operation object to add request examples
OPENAPI_EXTRA: dict = {
    "requestBody": {
        "content": {
            "application/json": {"examples": _REQUEST_EXAMPLES}
        }
    }
}
