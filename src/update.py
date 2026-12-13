"""Daily NBA player prop projections and player/defence data.

1. Pulls player game logs for the season from NBA.com (via the nba_api package).
2. Projects each stat (points, rebounds, assists, threes) from recent form and season average.
3. Compares projections to the prop lines in lines.csv (you update this file).
4. Pulls opponent defence stats for every team and ranks them for each stat.
5. Writes docs/data.json, which the web page in docs/ reads.
"""

import csv
import datetime as dt
import json
import os
import time

import pandas as pd
from nba_api.stats.endpoints import leaguedashteamstats, playergamelogs
from nba_api.stats.static import teams as nba_teams

SEASON = os.environ.get("NBA_SEASON", "2026-27")
STATS = ["PTS", "REB", "AST", "FG3M"]
RECENT_GAMES = 10
GAME_LOG_LENGTH = 25   # past games shown per player on the detail page
MIN_GAMES = 5          # skip players with too few games to project
RECENT_WEIGHT = 0.6    # projection = 60% recent form + 40% season average

LINES_PATH = "lines.csv"
OUT_PATH = os.path.join("docs", "data.json")


def with_retries(label, func):
    """Call func(), retrying on network errors, rate limits or site changes."""
    for attempt in range(3):
        try:
            return func()
        except Exception as exc:
            print(f"{label} attempt {attempt + 1} failed: {exc}")
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"Could not fetch {label} after 3 attempts")


def fetch_logs(season):
    def call():
        df = playergamelogs.PlayerGameLogs(
            season_nullable=season,
            season_type_nullable="Regular Season",
            timeout=60,
        ).get_data_frames()[0]
        df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
        return df

    return with_retries("player game logs", call)


def fetch_defence(season):
    """Opponent stats allowed per game for every team."""
    def call():
        return leaguedashteamstats.LeagueDashTeamStats(
            season=season,
            season_type_all_star="Regular Season",
            measure_type_detailed_defense="Opponent",
            per_mode_detailed="PerGame",
            timeout=60,
        ).get_data_frames()[0]

    return with_retries("team defence stats", call)


def team_lookup():
    """Map team id to abbreviation, and abbreviation to team id."""
    teams = nba_teams.get_teams()
    by_id = {t["id"]: t["abbreviation"] for t in teams}
    by_abbr = {t["abbreviation"]: t["id"] for t in teams}
    return by_id, by_abbr


def build_defence(defence_df, by_id):
    """For each team and stat, the average allowed and its rank (1 = toughest defence)."""
    result = {abbr: {} for abbr in by_id.values()}
    for stat in STATS:
        col = f"OPP_{stat}"
        if col not in defence_df.columns:
            continue
        ranked = defence_df.sort_values(col).reset_index(drop=True)
        for rank, row in enumerate(ranked.itertuples(index=False), start=1):
            abbr = by_id.get(row.TEAM_ID)
            if abbr is None:
                continue
            result[abbr][stat] = {
                "allowed": round(float(getattr(row, col)), 1),
                "rank": rank,
                "teams": len(ranked),
            }
    return result


def project_player_stat(games, stat):
    """Return a projection and averages for one player and one stat."""
    games = games.sort_values("GAME_DATE", ascending=False)
    season_avg = games[stat].mean()
    recent_avg = games[stat].head(RECENT_GAMES).mean()
    projection = RECENT_WEIGHT * recent_avg + (1 - RECENT_WEIGHT) * season_avg
    return {
        "projection": round(float(projection), 1),
        "season_avg": round(float(season_avg), 1),
        "recent_avg": round(float(recent_avg), 1),
    }


def build_player_profiles(df):
    """Season averages and recent game logs for every player, keyed by name."""
    profiles = {}
    for name, games in df.groupby("PLAYER_NAME"):
        games = games.sort_values("GAME_DATE", ascending=False)
        season = {"GP": int(len(games)), "MIN": round(float(games["MIN"].mean()), 1)}
        for stat in STATS + ["STL", "BLK", "TOV"]:
            if stat in games.columns:
                season[stat] = round(float(games[stat].mean()), 1)

        log = []
        for g in games.head(GAME_LOG_LENGTH).itertuples(index=False):
            matchup = str(g.MATCHUP)
            log.append({
                "date": g.GAME_DATE.strftime("%Y-%m-%d"),
                "matchup": matchup,
                "opponent": matchup.split()[-1],
                "min": round(float(g.MIN), 1),
                "PTS": int(g.PTS),
                "REB": int(g.REB),
                "AST": int(g.AST),
                "FG3M": int(g.FG3M),
                "won": str(g.WL) == "W",
            })

        profiles[name] = {
            "team": str(games["TEAM_ABBREVIATION"].iloc[0]),
            "season": season,
            "games": log,
        }
    return profiles


def load_lines(path):
    """Read prop lines. Columns: player,stat,line,over_odds,under_odds."""
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [row for row in csv.DictReader(f) if row.get("player")]


def evaluate_line(row, df, defence):
    """Compare one prop line to the player's projection and recent results."""
    player = row["player"].strip()
    stat = row["stat"].strip().upper()
    if stat not in STATS:
        return None

    games = df[df["PLAYER_NAME"] == player]
    if len(games) < MIN_GAMES:
        return None

    line = float(row["line"])
    stats = project_player_stat(games, stat)
    edge = stats["projection"] - line
    pick = "OVER" if edge > 0 else "UNDER"

    recent = games.sort_values("GAME_DATE", ascending=False)[stat].head(RECENT_GAMES)
    if pick == "OVER":
        hits = int((recent > line).sum())
    else:
        hits = int((recent < line).sum())

    team = str(games["TEAM_ABBREVIATION"].iloc[0])
    return {
        "player": player,
        "team": team,
        "stat": stat,
        "line": line,
        "pick": pick,
        "projection": stats["projection"],
        "edge": round(float(edge), 1),
        "season_avg": stats["season_avg"],
        "recent_avg": stats["recent_avg"],
        "hit_rate_last_10": f"{hits}/{len(recent)}",
        "over_odds": row.get("over_odds", ""),
        "under_odds": row.get("under_odds", ""),
    }


def main():
    print(f"Fetching {SEASON} player game logs...")
    df = fetch_logs(SEASON)
    print(f"Got {len(df)} player-game rows.")

    print("Fetching team defence stats...")
    by_id, _ = team_lookup()
    defence = build_defence(fetch_defence(SEASON), by_id)

    profiles = build_player_profiles(df)

    lines = load_lines(LINES_PATH)
    results = [r for r in (evaluate_line(row, df, defence) for row in lines) if r]
    results.sort(key=lambda r: abs(r["edge"]), reverse=True)

    output = {
        "season": SEASON,
        "updated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "lines_evaluated": len(results),
        "props": results,
        "players": profiles,
        "defence": defence,
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Wrote {len(results)} props, {len(profiles)} players and {len(defence)} teams to {OUT_PATH}")


if __name__ == "__main__":
    main()
