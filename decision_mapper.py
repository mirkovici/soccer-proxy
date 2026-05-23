"""
Decision Mapper – the single source of truth for all supported operations.

Adding a new operation requires:
  1. One entry in OPERATION_MAP (required_fields + provider_method name).
  2. One normalizer function (_normalize_<name>) registered in _NORMALIZERS.
"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OperationDef:
    required_fields: tuple[str, ...]  # payload keys that must be present and non-None
    provider_method: str              # method name on SportsProvider to invoke


OPERATION_MAP: dict[str, OperationDef] = {
    "ListLeagues": OperationDef(
        required_fields=(),
        provider_method="list_leagues",
    ),
    "GetLeagueMatches": OperationDef(
        required_fields=("leagueShortcut", "leagueSeason"),
        provider_method="get_league_matches",
    ),
    "GetTeam": OperationDef(
        required_fields=("teamId", "leagueShortcut", "leagueSeason"),
        provider_method="get_team",
    ),
    "GetMatch": OperationDef(
        required_fields=("matchId",),
        provider_method="get_match",
    ),
}


def validate(operation_type: str, payload: dict) -> list[str]:
    """
    Return the list of required field names that are missing or None in *payload*.
    Assumes *operation_type* is already present in OPERATION_MAP.
    """
    op = OPERATION_MAP[operation_type]
    return [f for f in op.required_fields if payload.get(f) is None]


# ---------------------------------------------------------------------------
# Normalizers – map raw upstream JSON → stable output schema
# ---------------------------------------------------------------------------

def _extract_final_score(match_results: list) -> dict:
    """Pick the result with the highest resultOrderID (= final score snapshot)."""
    if not match_results:
        return {"team1": None, "team2": None}
    final = max(match_results, key=lambda r: r.get("resultOrderID", 0))
    return {"team1": final.get("pointsTeam1"), "team2": final.get("pointsTeam2")}


def _normalize_leagues(raw: list) -> dict:
    return {
        "leagues": [
            {
                "leagueId": item.get("leagueId"),
                "leagueName": item.get("leagueName"),
                "leagueShortcut": item.get("leagueShortcut"),
                "leagueSeason": item.get("leagueSeason"),
                "sport": (item.get("sport") or {}).get("sportName"),
            }
            for item in raw
        ]
    }


def _normalize_matches(raw: list) -> dict:
    return {
        "matches": [
            {
                "matchId": item.get("matchID"),
                "matchDateTime": item.get("matchDateTime"),
                "team1": {
                    "id": (item.get("team1") or {}).get("teamId"),
                    "name": (item.get("team1") or {}).get("teamName"),
                },
                "team2": {
                    "id": (item.get("team2") or {}).get("teamId"),
                    "name": (item.get("team2") or {}).get("teamName"),
                },
                "score": _extract_final_score(item.get("matchResults") or []),
                "isFinished": item.get("matchIsFinished"),
            }
            for item in raw
        ]
    }


def _normalize_team(raw: dict) -> dict:
    return {
        "teamId": raw.get("teamId"),
        "teamName": raw.get("teamName"),
        "shortName": raw.get("shortName"),
        "teamIconUrl": raw.get("teamIconUrl"),
    }


def _normalize_match(raw: dict) -> dict:
    return {
        "matchId": raw.get("matchID"),
        "matchDateTime": raw.get("matchDateTime"),
        "team1": {
            "id": (raw.get("team1") or {}).get("teamId"),
            "name": (raw.get("team1") or {}).get("teamName"),
        },
        "team2": {
            "id": (raw.get("team2") or {}).get("teamId"),
            "name": (raw.get("team2") or {}).get("teamName"),
        },
        "score": _extract_final_score(raw.get("matchResults") or []),
        "isFinished": raw.get("matchIsFinished"),
        "league": {
            "id": raw.get("leagueId"),
            "name": raw.get("leagueName"),
            "shortcut": raw.get("leagueShortcut"),
        },
    }


_NORMALIZERS: dict[str, Any] = {
    "ListLeagues": _normalize_leagues,
    "GetLeagueMatches": _normalize_matches,
    "GetTeam": _normalize_team,
    "GetMatch": _normalize_match,
}


def normalize(operation_type: str, raw_data: Any) -> dict:
    """Apply the normalizer for *operation_type* to *raw_data*."""
    return _NORMALIZERS[operation_type](raw_data)
