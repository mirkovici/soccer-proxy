"""Unit tests for decision_mapper.py — validate(), normalize(), and helpers."""

import pytest

from decision_mapper import (
    OPERATION_MAP,
    OperationDef,
    _extract_final_score,
    normalize,
    validate,
)

# ---------------------------------------------------------------------------
# OPERATION_MAP structure
# ---------------------------------------------------------------------------

class TestOperationMap:
    def test_all_four_operations_registered(self):
        assert set(OPERATION_MAP) == {"ListLeagues", "GetLeagueMatches", "GetTeam", "GetMatch"}

    def test_each_entry_is_operation_def(self):
        for name, op in OPERATION_MAP.items():
            assert isinstance(op, OperationDef), f"{name} is not an OperationDef"

    def test_provider_method_names(self):
        assert OPERATION_MAP["ListLeagues"].provider_method == "list_leagues"
        assert OPERATION_MAP["GetLeagueMatches"].provider_method == "get_league_matches"
        assert OPERATION_MAP["GetTeam"].provider_method == "get_team"
        assert OPERATION_MAP["GetMatch"].provider_method == "get_match"

    def test_required_fields(self):
        assert OPERATION_MAP["ListLeagues"].required_fields == ()
        assert set(OPERATION_MAP["GetLeagueMatches"].required_fields) == {"leagueShortcut", "leagueSeason"}
        assert set(OPERATION_MAP["GetTeam"].required_fields) == {"teamId", "leagueShortcut", "leagueSeason"}
        assert OPERATION_MAP["GetMatch"].required_fields == ("matchId",)


# ---------------------------------------------------------------------------
# validate()
# ---------------------------------------------------------------------------

class TestValidate:
    def test_list_leagues_empty_payload_passes(self):
        assert validate("ListLeagues", {}) == []

    def test_list_leagues_extra_fields_ignored(self):
        assert validate("ListLeagues", {"foo": "bar"}) == []

    def test_get_match_present_passes(self):
        assert validate("GetMatch", {"matchId": 66630}) == []

    def test_get_match_missing_returns_field_name(self):
        assert validate("GetMatch", {}) == ["matchId"]

    def test_get_match_none_value_treated_as_missing(self):
        assert validate("GetMatch", {"matchId": None}) == ["matchId"]

    def test_get_match_zero_value_passes(self):
        # 0 is a valid value (not None); should not be flagged as missing
        assert validate("GetMatch", {"matchId": 0}) == []

    def test_get_league_matches_both_missing(self):
        missing = validate("GetLeagueMatches", {})
        assert set(missing) == {"leagueShortcut", "leagueSeason"}

    def test_get_league_matches_one_missing(self):
        missing = validate("GetLeagueMatches", {"leagueShortcut": "bl1"})
        assert missing == ["leagueSeason"]

    def test_get_league_matches_all_present(self):
        assert validate("GetLeagueMatches", {"leagueShortcut": "bl1", "leagueSeason": 2023}) == []

    def test_get_team_all_present(self):
        payload = {"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023}
        assert validate("GetTeam", payload) == []

    def test_get_team_all_missing(self):
        missing = validate("GetTeam", {})
        assert set(missing) == {"teamId", "leagueShortcut", "leagueSeason"}


# ---------------------------------------------------------------------------
# _extract_final_score()
# ---------------------------------------------------------------------------

class TestExtractFinalScore:
    def test_empty_list_returns_nones(self):
        assert _extract_final_score([]) == {"team1": None, "team2": None}

    def test_single_entry(self):
        results = [{"resultOrderID": 1, "pointsTeam1": 2, "pointsTeam2": 1}]
        assert _extract_final_score(results) == {"team1": 2, "team2": 1}

    def test_picks_highest_order_id(self):
        results = [
            {"resultOrderID": 0, "pointsTeam1": 1, "pointsTeam2": 0},  # half-time
            {"resultOrderID": 1, "pointsTeam1": 3, "pointsTeam2": 1},  # full-time
        ]
        assert _extract_final_score(results) == {"team1": 3, "team2": 1}

    def test_draw(self):
        results = [{"resultOrderID": 1, "pointsTeam1": 2, "pointsTeam2": 2}]
        assert _extract_final_score(results) == {"team1": 2, "team2": 2}

    def test_missing_order_id_defaults_to_zero(self):
        results = [
            {"pointsTeam1": 5, "pointsTeam2": 0},
            {"resultOrderID": 1, "pointsTeam1": 6, "pointsTeam2": 0},
        ]
        assert _extract_final_score(results) == {"team1": 6, "team2": 0}


# ---------------------------------------------------------------------------
# normalize() — ListLeagues
# ---------------------------------------------------------------------------

_RAW_LEAGUE = {
    "leagueId": 3,
    "leagueName": "Bundesliga",
    "leagueShortcut": "bl1",
    "leagueSeason": "2023",
    "sport": {"sportId": 1, "sportName": "Football"},
}


class TestNormalizeListLeagues:
    def test_returns_leagues_key(self):
        result = normalize("ListLeagues", [_RAW_LEAGUE])
        assert "leagues" in result

    def test_correct_count(self):
        result = normalize("ListLeagues", [_RAW_LEAGUE, _RAW_LEAGUE])
        assert len(result["leagues"]) == 2

    def test_all_fields_mapped(self):
        league = normalize("ListLeagues", [_RAW_LEAGUE])["leagues"][0]
        assert league["leagueId"] == 3
        assert league["leagueName"] == "Bundesliga"
        assert league["leagueShortcut"] == "bl1"
        assert league["leagueSeason"] == "2023"
        assert league["sport"] == "Football"

    def test_missing_sport_returns_none(self):
        raw = [{"leagueId": 1, "leagueName": "X", "leagueShortcut": "x", "leagueSeason": "2020"}]
        assert normalize("ListLeagues", raw)["leagues"][0]["sport"] is None

    def test_null_sport_object_returns_none(self):
        raw = [{**_RAW_LEAGUE, "sport": None}]
        assert normalize("ListLeagues", raw)["leagues"][0]["sport"] is None

    def test_empty_list(self):
        assert normalize("ListLeagues", []) == {"leagues": []}


# ---------------------------------------------------------------------------
# normalize() — GetLeagueMatches
# ---------------------------------------------------------------------------

_RAW_MATCH = {
    "matchID": 100,
    "matchDateTime": "2023-08-18T20:30:00",
    "team1": {"teamId": 10, "teamName": "Team A"},
    "team2": {"teamId": 20, "teamName": "Team B"},
    "matchResults": [{"resultOrderID": 1, "pointsTeam1": 2, "pointsTeam2": 1}],
    "matchIsFinished": True,
}


class TestNormalizeGetLeagueMatches:
    def test_returns_matches_key(self):
        assert "matches" in normalize("GetLeagueMatches", [_RAW_MATCH])

    def test_fields_mapped(self):
        match = normalize("GetLeagueMatches", [_RAW_MATCH])["matches"][0]
        assert match["matchId"] == 100
        assert match["matchDateTime"] == "2023-08-18T20:30:00"
        assert match["team1"] == {"id": 10, "name": "Team A"}
        assert match["team2"] == {"id": 20, "name": "Team B"}
        assert match["score"] == {"team1": 2, "team2": 1}
        assert match["isFinished"] is True

    def test_null_teams_handled(self):
        raw = [{**_RAW_MATCH, "team1": None, "team2": None}]
        match = normalize("GetLeagueMatches", raw)["matches"][0]
        assert match["team1"] == {"id": None, "name": None}
        assert match["team2"] == {"id": None, "name": None}

    def test_empty_match_results_gives_null_score(self):
        raw = [{**_RAW_MATCH, "matchResults": []}]
        match = normalize("GetLeagueMatches", raw)["matches"][0]
        assert match["score"] == {"team1": None, "team2": None}

    def test_empty_list(self):
        assert normalize("GetLeagueMatches", []) == {"matches": []}


# ---------------------------------------------------------------------------
# normalize() — GetTeam
# ---------------------------------------------------------------------------

_RAW_TEAM = {
    "teamId": 40,
    "teamName": "FC Bayern",
    "shortName": "FCB",
    "teamIconUrl": "https://example.com/icon.png",
}


class TestNormalizeGetTeam:
    def test_all_fields(self):
        result = normalize("GetTeam", _RAW_TEAM)
        assert result == {
            "teamId": 40,
            "teamName": "FC Bayern",
            "shortName": "FCB",
            "teamIconUrl": "https://example.com/icon.png",
        }

    def test_missing_fields_return_none(self):
        result = normalize("GetTeam", {})
        for key in ("teamId", "teamName", "shortName", "teamIconUrl"):
            assert result[key] is None


# ---------------------------------------------------------------------------
# normalize() — GetMatch
# ---------------------------------------------------------------------------

_RAW_MATCH_SINGLE = {
    "matchID": 200,
    "matchDateTime": "2023-09-01T15:00:00",
    "team1": {"teamId": 10, "teamName": "Home"},
    "team2": {"teamId": 20, "teamName": "Away"},
    "matchResults": [{"resultOrderID": 1, "pointsTeam1": 1, "pointsTeam2": 0}],
    "matchIsFinished": True,
    "leagueId": 4608,
    "leagueName": "Bundesliga 2023/24",
    "leagueShortcut": "bl1",
}


class TestNormalizeGetMatch:
    def test_all_fields(self):
        result = normalize("GetMatch", _RAW_MATCH_SINGLE)
        assert result["matchId"] == 200
        assert result["matchDateTime"] == "2023-09-01T15:00:00"
        assert result["team1"] == {"id": 10, "name": "Home"}
        assert result["team2"] == {"id": 20, "name": "Away"}
        assert result["score"] == {"team1": 1, "team2": 0}
        assert result["isFinished"] is True

    def test_league_info(self):
        league = normalize("GetMatch", _RAW_MATCH_SINGLE)["league"]
        assert league == {"id": 4608, "name": "Bundesliga 2023/24", "shortcut": "bl1"}

    def test_missing_league_fields_return_none(self):
        raw = {**_RAW_MATCH_SINGLE}
        del raw["leagueId"]
        del raw["leagueName"]
        del raw["leagueShortcut"]
        league = normalize("GetMatch", raw)["league"]
        assert league == {"id": None, "name": None, "shortcut": None}
