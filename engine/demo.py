"""Demo data: an entirely made-up roster, free agents, opposing teams and season
history, so the app can be tried before ESPN is connected. Nothing here comes
from a real league."""
import datetime
import math


def _p(name, pos, team, slot, proj, actual=None, injury="ACTIVE", ppg=None, own=None, sample=False):
    return {"id": None, "name": name, "pos": pos, "team": team, "slot": slot,
            "proj": proj, "actual": actual, "ppg": ppg, "injury": injury,
            "pct_owned": own, "locked": actual is not None, "sample": sample}


def _team(name, rows):
    return {"id": None, "name": name,
            "players": [_p(n, pos, "SMP", "BE", proj, ppg=proj - 0.5, sample=True)
                        for n, pos, proj in rows]}


def demo():
    mine = [
        _p("A. Quill", "QB", "DEM", "QB", 23.28),
        _p("B. Rusk", "RB", "DEM", "RB", 14.18, actual=19.5),
        _p("C. Rowe", "RB", "DEM", "RB", 18.06),
        _p("D. Wick", "WR", "DEM", "WR", 13.06, actual=7.5),
        _p("E. Wren", "WR", "DEM", "WR", 15.23),
        _p("F. Tate", "TE", "DEM", "TE", 8.55),
        _p("G. Flint", "RB", "DEM", "FLEX", 15.31),
        _p("Harbor D/ST", "D/ST", "DEM", "D/ST", 6.47),
        _p("H. Kerr", "K", "DEM", "K", 8.71),
        _p("I. Moss", "WR", "DEM", "BE", 8.99, injury="OUT"),
        _p("J. Rook", "RB", "DEM", "BE", 13.82, actual=28.5),
        _p("K. Lane", "RB", "DEM", "BE", 11.43),
        _p("L. Dunn", "TE", "DEM", "BE", 5.36, injury="OUT"),
        _p("M. Pike", "TE", "DEM", "BE", 7.47),
        _p("N. Gray", "RB", "DEM", "BE", 1.71),
        _p("O. Vale", "WR", "DEM", "BE", 14.11),
        _p("P. Shaw", "WR", "DEM", "IR", 0.0, injury="INJURY_RESERVE"),
    ]
    fas = [
        _p("Sample TE (free agent)", "TE", "SMP", "FA", 10.2, own=41.0, sample=True),
        _p("Sample D/ST (free agent)", "D/ST", "SMP", "FA", 9.4, own=35.0, sample=True),
        _p("Sample RB (free agent)", "RB", "SMP", "FA", 9.8, own=28.0, sample=True),
        _p("Sample WR (free agent)", "WR", "SMP", "FA", 10.9, own=33.0, sample=True),
        _p("Sample K (free agent)", "K", "SMP", "FA", 8.0, own=12.0, sample=True),
        _p("Sample QB (free agent)", "QB", "SMP", "FA", 17.5, own=20.0, sample=True),
    ]
    team_a = _team("Sample Team A", [
        ("A QB", "QB", 19.0), ("A RB1", "RB", 17.5), ("A RB2", "RB", 7.0), ("A WR1", "WR", 16.8),
        ("A WR2", "WR", 15.0), ("A TE1", "TE", 13.9), ("A TE2", "TE", 12.0), ("A WR3", "WR", 12.5),
        ("A D/ST", "D/ST", 7.0), ("A K", "K", 8.0), ("A RB3", "RB", 6.0)])
    team_b = _team("Sample Team B", [
        ("B QB", "QB", 21.0), ("B RB1", "RB", 12.0), ("B RB2", "RB", 11.5), ("B WR1", "WR", 14.0),
        ("B WR2", "WR", 9.0), ("B TE1", "TE", 9.0), ("B WR3", "WR", 17.0), ("B WR4", "WR", 16.0),
        ("B D/ST", "D/ST", 8.0), ("B K", "K", 7.5)])
    team_c = _team("Sample Team C", [
        ("C QB", "QB", 18.0), ("C RB1", "RB", 14.0), ("C RB2", "RB", 12.0), ("C WR1", "WR", 13.0),
        ("C WR2", "WR", 12.0), ("C TE1", "TE", 8.0), ("C WR3", "WR", 11.0), ("C D/ST", "D/ST", 6.0),
        ("C K", "K", 7.0)])
    team_d = _team("Sample Team D", [
        ("D QB", "QB", 16.0), ("D RB1", "RB", 15.0), ("D RB2", "RB", 9.0), ("D WR1", "WR", 12.0),
        ("D WR2", "WR", 10.0), ("D TE1", "TE", 6.0), ("D WR3", "WR", 9.0), ("D D/ST", "D/ST", 5.0),
        ("D K", "K", 8.0)])
    team_e = _team("Sample Team E", [
        ("E QB", "QB", 22.0), ("E RB1", "RB", 11.0), ("E RB2", "RB", 8.0), ("E WR1", "WR", 15.0),
        ("E WR2", "WR", 13.0), ("E TE1", "TE", 10.0), ("E WR3", "WR", 10.0), ("E D/ST", "D/ST", 9.0),
        ("E K", "K", 6.5)])
    others = [team_a, team_b, team_c, team_d, team_e]
    for i, t in enumerate(others):
        t["id"] = i + 2
    mine_id = 1
    ids = [mine_id] + [t["id"] for t in others]

    def score(tid, wk):
        base = {1: 118, 2: 112, 3: 119, 4: 104, 5: 98, 6: 110}[tid]
        return round(base + 14 * math.sin(tid * 3.1 + wk * 1.7), 1)
    sched = []
    for wk in range(1, 12):
        rot = ids[1:]
        k = (wk - 1) % 5
        rot = rot[k:] + rot[:k]
        order = [ids[0]] + rot
        for j in range(3):
            a, b = order[j], order[5 - j]
            sched.append({"week": wk, "home": {"id": a, "points": score(a, wk)},
                          "away": {"id": b, "points": score(b, wk)},
                          "winner": "HOME" if score(a, wk) > score(b, wk) else "AWAY"})
    sched.append({"week": 12, "home": {"id": mine_id, "points": 27.0},
                  "away": {"id": 2, "points": 12.4}, "winner": "UNDECIDED"})
    return {
        "schedule": sched, "matchup_period": 12,
        "meta": {"source": "demo", "sample_history": True, "season": 2026, "week": 12,
                 "league_name": "Demo League", "team_name": "Demo Team",
                 "fetched_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
        "slots": {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "D/ST": 1, "K": 1},
        "my_team": {"id": 1, "name": "Demo Team", "players": mine},
        "free_agents": fas,
        "other_teams": others,
    }
