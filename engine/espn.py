"""ESPN Fantasy Football reader. Standard library only (Python 3.9+).

Uses ESPN's unofficial API. Read-only: it never makes a move on your team.
"""
import datetime
import json
import urllib.error
import urllib.request

API = ("https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/"
       "seasons/{season}/segments/0/leagues/{league}")

POS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "D/ST"}
SLOT = {0: "QB", 2: "RB", 3: "W/R", 4: "WR", 5: "W/T", 6: "TE", 7: "OP",
        16: "D/ST", 17: "K", 20: "BE", 21: "IR", 23: "FLEX"}
STARTER_SLOTS = {"QB", "RB", "W/R", "WR", "W/T", "TE", "OP", "D/ST", "K", "FLEX"}
NFL = {0: "FA", 1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE", 6: "DAL",
       7: "DEN", 8: "DET", 9: "GB", 10: "TEN", 11: "IND", 12: "KC", 13: "LV",
       14: "LAR", 15: "MIA", 16: "MIN", 17: "NE", 18: "NO", 19: "NYG",
       20: "NYJ", 21: "PHI", 22: "ARI", 23: "PIT", 24: "LAC", 25: "SF",
       26: "SEA", 27: "TB", 28: "WSH", 29: "CAR", 30: "JAX", 33: "BAL",
       34: "HOU"}


class EspnError(Exception):
    pass


class EspnAuthError(EspnError):
    pass


def current_season(today=None):
    t = today or datetime.date.today()
    return t.year if t.month >= 3 else t.year - 1


def _get(url, cookies, headers=None):
    h = {"User-Agent": "Mozilla/5.0 (Macintosh) FantasyData/1.0",
         "Accept": "application/json"}
    if cookies and cookies.get("espn_s2") and cookies.get("swid"):
        h["Cookie"] = "espn_s2=%s; SWID=%s" % (cookies["espn_s2"], cookies["swid"])
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise EspnAuthError("ESPN rejected your login cookies. They may have "
                                "expired. Paste fresh ones in Settings.")
        if e.code == 404:
            raise EspnError("ESPN can't find that league ID for this season.")
        raise EspnError("ESPN answered with an error (HTTP %d)." % e.code)
    except urllib.error.URLError as e:
        raise EspnError("Couldn't reach ESPN: %s" % e.reason)
    except ValueError:
        raise EspnError("ESPN sent back a web page instead of data, which "
                        "usually means the login cookies are missing or wrong.")


def _num(x):
    return None if x is None else round(float(x), 2)


def _stats(stats, week):
    proj = actual = ppg = None
    for s in stats or []:
        sp, src, split = s.get("scoringPeriodId"), s.get("statSourceId"), s.get("statSplitTypeId")
        if sp == week and split == 1:
            if src == 1:
                proj = s.get("appliedTotal")
            elif src == 0:
                actual = s.get("appliedTotal")
        elif sp == 0 and split == 0 and src == 0:
            ppg = s.get("appliedAverage")
    return _num(proj), _num(actual), _num(ppg)


def parse_player(entry, week):
    pe = entry.get("playerPoolEntry", entry)
    pl = pe.get("player", {})
    proj, actual, ppg = _stats(pl.get("stats"), week)
    own = pl.get("ownership") or {}
    if "lineupSlotId" in entry:
        slot = SLOT.get(entry["lineupSlotId"], "BE")
    else:
        slot = "FA"
    return {
        "id": pl.get("id"),
        "name": pl.get("fullName", "Unknown"),
        "pos": POS.get(pl.get("defaultPositionId"), "?"),
        "team": NFL.get(pl.get("proTeamId"), "?"),
        "slot": slot,
        "proj": proj,
        "actual": actual,
        "ppg": ppg,
        "injury": pl.get("injuryStatus") or "ACTIVE",
        "pct_owned": _num(own.get("percentOwned")),
        "locked": actual is not None,
    }


def _team_name(t):
    name = t.get("name")
    if not name:
        name = ("%s %s" % (t.get("location", ""), t.get("nickname", ""))).strip()
    return name or "Team %s" % t.get("id")


def parse_schedule(raw):
    """Flatten ESPN's schedule into [{week, home:{id,points}, away:{id,points}|None, winner}]."""
    out = []
    for m in (raw or {}).get("schedule", []) or []:
        def side(k):
            x = m.get(k)
            if not x:
                return None
            pts = x.get("totalPoints")
            if pts is None:
                pts = x.get("rosterForCurrentScoringPeriod", {}).get("appliedStatTotal")
            return {"id": x.get("teamId"), "points": pts}
        out.append({"week": m.get("matchupPeriodId"), "home": side("home"),
                    "away": side("away"), "winner": m.get("winner", "UNDECIDED")})
    return out



def fetch(cfg, cookies):
    """Return the league in the app's own shape. cfg: league_id, team_id, season?"""
    season = int(cfg.get("season") or current_season())
    league = str(cfg["league_id"]).strip()
    team_id = int(cfg["team_id"])
    base = API.format(season=season, league=league)

    first = _get(base + "?view=mSettings&view=mTeam", cookies)
    week = first.get("scoringPeriodId") or (first.get("status") or {}).get("currentMatchupPeriod") or 1
    week = max(1, min(int(week), 18))

    full = _get(base + "?view=mRoster&view=mTeam&view=mSettings&scoringPeriodId=%d" % week, cookies)
    counts = ((full.get("settings") or {}).get("rosterSettings") or {}).get("lineupSlotCounts") or {}
    slots = {}
    for k, v in counts.items():
        name = SLOT.get(int(k))
        if name in STARTER_SLOTS and v:
            slots[name] = int(v)
    if not slots:
        raise EspnError("Couldn't read this league's lineup settings.")

    teams = []
    for t in full.get("teams", []):
        players = [parse_player(e, week) for e in (t.get("roster") or {}).get("entries", [])]
        teams.append({"id": t.get("id"), "name": _team_name(t), "players": players})
    mine = next((t for t in teams if t["id"] == team_id), None)
    if mine is None:
        raise EspnError("Team ID %d isn't in that league. Check the number in the URL." % team_id)

    fa_filter = {"players": {
        "filterStatus": {"value": ["FREEAGENT", "WAIVERS"]},
        "filterSlotIds": {"value": [0, 2, 4, 6, 16, 17]},
        "limit": 150,
        "sortPercOwned": {"sortPriority": 1, "sortAsc": False}}}
    fa_raw = _get(base + "?view=kona_player_info&scoringPeriodId=%d" % week, cookies,
                  {"X-Fantasy-Filter": json.dumps(fa_filter)})
    free_agents = [parse_player(p, week) for p in fa_raw.get("players", [])]

    schedule = []
    try:
        sraw = _get(base + "?view=mMatchupScore&view=mTeam&scoringPeriodId=%d" % week, cookies)
        schedule = parse_schedule(sraw)
    except EspnAuthError:
        raise
    except Exception:
        schedule = []   # extra insight only; never let it break the refresh
    matchup_period = (first.get("status") or {}).get("currentMatchupPeriod") or week

    return {
        "schedule": schedule,
        "matchup_period": matchup_period,
        "meta": {"source": "espn", "season": season, "week": week,
                 "league_name": (full.get("settings") or {}).get("name") or "Your league",
                 "team_name": mine["name"],
                 "fetched_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
        "slots": slots,
        "my_team": mine,
        "free_agents": free_agents,
        "other_teams": [t for t in teams if t["id"] != team_id],
    }
