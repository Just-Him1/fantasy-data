"""Lineup, pickup and trade analysis. Standard library only (Python 3.9+).

Everything here is built from ESPN's own projections for your league's scoring.
"""
import math

INJ_FACTOR = {"OUT": 0.0, "INJURY_RESERVE": 0.0, "SUSPENSION": 0.0,
              "DOUBTFUL": 0.5, "QUESTIONABLE": 0.9}
ELIG = {"QB": {"QB"}, "RB": {"RB"}, "WR": {"WR"}, "TE": {"TE"}, "D/ST": {"D/ST"},
        "K": {"K"}, "W/R": {"RB", "WR"}, "W/T": {"WR", "TE"},
        "FLEX": {"RB", "WR", "TE"}, "OP": {"QB", "RB", "WR", "TE"}}
RISKY = ("OUT", "INJURY_RESERVE", "SUSPENSION", "DOUBTFUL", "QUESTIONABLE")


def factor(p):
    return INJ_FACTOR.get(p.get("injury") or "ACTIVE", 1.0)


def eff(p):
    """Points to expect this week. A finished game counts as its real score."""
    if p.get("locked") and p.get("actual") is not None:
        return p["actual"]
    return (p.get("proj") or 0.0) * factor(p)


def ros(p):
    """Rough forward-looking value for trades: blend of projection and season average."""
    proj = p.get("proj") or 0.0
    ppg = p.get("ppg")
    base = proj if ppg is None else (proj + ppg) / 2.0
    return base * (0.5 + 0.5 * factor(p))


def optimize(players, slots, val, respect_locks=True):
    """Best lineup. Returns (total, [(slot, player), ...]).

    Players whose games already started stay where they are and can't be moved.
    """
    chosen = []
    remaining = dict(slots)
    pool = []
    for p in players:
        if respect_locks and p.get("locked"):
            s = p.get("slot")
            if s in remaining and remaining[s] > 0:
                chosen.append((s, p))
                remaining[s] -= 1
            continue
        pool.append(p)
    for slot in sorted(remaining, key=lambda s: len(ELIG[s])):
        cands = sorted([p for p in pool if p["pos"] in ELIG[slot]], key=val, reverse=True)
        for p in cands[:remaining[slot]]:
            chosen.append((slot, p))
            pool = [q for q in pool if q is not p]
    return sum(val(p) for _, p in chosen), chosen


def _brief(p):
    return {k: p.get(k) for k in ("name", "pos", "team", "slot", "proj", "actual",
                                  "ppg", "injury", "pct_owned", "locked")}


def _keep(p):
    return ros(p)


def _pick_drop(players, chosen, taken=()):
    used = {id(p) for _, p in chosen}
    options = [p for p in players
               if p.get("slot") == "BE" and not p.get("locked")
               and id(p) not in used and id(p) not in taken]
    return min(options, key=_keep) if options else None


def lineup_report(me, slots):
    players = me["players"]
    current = [p for p in players if p.get("slot") in ELIG]
    cur_total = sum(eff(p) for p in current)
    opt_total, chosen = optimize(players, slots, eff)
    locked_pts = sum(eff(p) for p in current if p.get("locked"))

    cur_by, opt_by = {}, {}
    for p in current:
        if not p.get("locked"):
            cur_by.setdefault(p["slot"], []).append(p)
    for s, p in chosen:
        if not p.get("locked"):
            opt_by.setdefault(s, []).append(p)
    swaps = []
    for s in set(cur_by) | set(opt_by):
        cur_ids = {id(p) for p in cur_by.get(s, [])}
        opt_ids = {id(p) for p in opt_by.get(s, [])}
        sit = [p for p in cur_by.get(s, []) if id(p) not in opt_ids]
        start = [p for p in opt_by.get(s, []) if id(p) not in cur_ids]
        for a, b in zip(start, sit):
            swaps.append({"slot": s, "start": _brief(a), "sit": _brief(b),
                          "gain": round(eff(a) - eff(b), 2)})
    swaps.sort(key=lambda x: -x["gain"])

    warnings = []
    for p in current:
        if not p.get("locked") and (p.get("injury") or "ACTIVE") in RISKY:
            warnings.append({"name": p["name"], "slot": p["slot"], "injury": p["injury"]})

    order = list(ELIG)
    starters = sorted(current, key=lambda p: (order.index(p["slot"]) if p["slot"] in order else 99))
    bench = sorted([p for p in players if p.get("slot") not in ELIG],
                   key=lambda p: -(p.get("proj") or 0))
    return {
        "current_total": round(cur_total, 2),
        "optimal_total": round(opt_total, 2),
        "locked_points": round(locked_pts, 2),
        "potential_gain": round(max(0.0, opt_total - cur_total), 2),
        "swaps": swaps,
        "warnings": warnings,
        "starters": [_brief(p) for p in starters],
        "bench": [_brief(p) for p in bench],
    }, opt_total


def pickup_report(me, fas, slots, base_total):
    cands = sorted([f for f in fas if not f.get("locked") and eff(f) > 0],
                   key=eff, reverse=True)[:60]
    found = []
    for f in cands:
        fa = dict(f)
        fa["slot"] = "BE"
        pool = me["players"] + [fa]
        total, chosen = optimize(pool, slots, eff)
        gain = total - base_total
        if gain < 0.3:
            continue
        found.append({"fa": fa, "chosen": chosen, "pool": pool, "add": _brief(f),
                      "gain": round(gain, 2)})
    found.sort(key=lambda x: -x["gain"])
    # one idea per position, and never the same player dropped twice
    out, seen, taken = [], set(), set()
    for x in found:
        if x["add"]["pos"] in seen:
            continue
        drop = _pick_drop(x["pool"], x["chosen"], taken)
        if drop is not None:
            taken.add(id(drop))
        seen.add(x["add"]["pos"])
        out.append({"add": x["add"], "drop": _brief(drop) if drop else None,
                    "gain": x["gain"]})
    watch = {}
    for f in sorted(fas, key=lambda p: -(p.get("proj") or 0)):
        lst = watch.setdefault(f["pos"], [])
        if len(lst) < 3:
            lst.append(_brief(f))
    return out[:5], watch


def drop_report(me, slots):
    _, chosen = optimize(me["players"], slots, eff)
    used = {id(p) for _, p in chosen}
    options = [p for p in me["players"]
               if p.get("slot") == "BE" and not p.get("locked") and id(p) not in used]
    options.sort(key=_keep)
    out = []
    for p in options[:3]:
        why = "Listed %s" % p["injury"] if (p.get("injury") or "ACTIVE") in INJ_FACTOR and factor(p) == 0 \
            else "Low projection"
        out.append({"player": _brief(p), "value": round(eff(p), 2), "why": why})
    return out


def trade_report(me, others, slots):
    base_mine, _ = optimize(me["players"], slots, ros, respect_locks=False)
    ideas = []
    for t in others:
        base_theirs, _ = optimize(t["players"], slots, ros, respect_locks=False)
        per_team = []
        for a in me["players"]:
            if a["pos"] in ("K", "D/ST") or a.get("locked"):
                continue
            for b in t["players"]:
                if b["pos"] in ("K", "D/ST") or b.get("locked") or ros(b) <= 0:
                    continue
                mine_after = [b if p is a else p for p in me["players"]]
                theirs_after = [a if p is b else p for p in t["players"]]
                g1 = optimize(mine_after, slots, ros, respect_locks=False)[0] - base_mine
                g2 = optimize(theirs_after, slots, ros, respect_locks=False)[0] - base_theirs
                if g1 >= 1.0 and g2 >= 0.5:
                    per_team.append({"team": t["name"], "give": _brief(a), "get": _brief(b),
                                     "you_gain": round(g1, 2), "they_gain": round(g2, 2)})
        per_team.sort(key=lambda x: -x["you_gain"])
        picked, targets = [], set()
        for x in per_team:
            if x["get"]["name"] in targets:
                continue
            targets.add(x["get"]["name"])
            picked.append(x)
        ideas.extend(picked[:2])
    ideas.sort(key=lambda x: -x["you_gain"])
    return ideas[:5]


POS_ORDER = ["QB", "RB", "WR", "TE", "D/ST", "K"]
STARTER = set(ELIG)


def _phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _ord(n):
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suf)


def _lineup_of(team, slots):
    """Starters as currently set on ESPN; if none are set (sample data), best lineup."""
    ps = team.get("players") or []
    set_ = [(p["slot"], p) for p in ps if p.get("slot") in STARTER]
    if set_:
        return set_
    return optimize(ps, slots, eff, respect_locks=False)[1]


def _side(pairs):
    total, var, by = 0.0, 0.0, {}
    for slot, p in pairs:
        v = eff(p)
        total += v
        by[slot] = by.get(slot, 0.0) + v
        if not (p.get("locked") and p.get("actual") is not None) and factor(p) > 0:
            var += max(2.5, 0.42 * (p.get("proj") or 0.0)) ** 2
    return total, math.sqrt(var), by


def matchup_report(data):
    sched, me, slots = data.get("schedule") or [], data["my_team"], data["slots"]
    wk = data.get("matchup_period") or data["meta"].get("week")
    mine_id = me.get("id")
    cur = None
    for m in sched:
        if m.get("week") != wk or not m.get("home") or not m.get("away"):
            continue
        if mine_id in (m["home"]["id"], m["away"]["id"]):
            cur = m
            break
    if not cur:
        return None
    opp_id = cur["away"]["id"] if cur["home"]["id"] == mine_id else cur["home"]["id"]
    opp = next((t for t in data.get("other_teams", []) if t.get("id") == opp_id), None)
    if not opp:
        return None
    mt, ms, mb = _side(optimize(me["players"], slots, eff)[1])
    ot, os_, ob = _side(_lineup_of(opp, slots))
    sd = math.sqrt(ms ** 2 + os_ ** 2)
    wp = _phi((mt - ot) / sd) if sd > 0 else (1.0 if mt > ot else 0.0 if mt < ot else 0.5)
    final = cur.get("winner") not in (None, "UNDECIDED")
    mine_home = cur["home"]["id"] == mine_id
    live_you = (cur["home"] if mine_home else cur["away"]).get("points")
    live_them = (cur["away"] if mine_home else cur["home"]).get("points")
    order = [x for x in slots if x in mb or x in ob]
    return {"week": wk, "opponent": opp["name"], "you": round(mt, 1), "them": round(ot, 1),
            "win_prob": round(wp, 3), "win_pct": int(wp * 100 + 0.5), "final": final,
            "live_you": None if live_you is None else round(live_you, 1),
            "live_them": None if live_them is None else round(live_them, 1),
            "by_slot": [{"slot": k, "you": round(mb.get(k, 0), 1), "them": round(ob.get(k, 0), 1)}
                        for k in order]}


def league_report(data):
    me, slots = data["my_team"], data["slots"]
    teams = [me] + list(data.get("other_teams") or [])
    rows = []
    for t in teams:
        tot, pairs = optimize(t["players"], slots, ros, respect_locks=False)
        by = {}
        for _, p in pairs:
            by[p["pos"]] = by.get(p["pos"], 0.0) + ros(p)
        rows.append({"name": t["name"], "mine": t is me, "power": round(tot, 1),
                     "by_pos": {k: round(v, 1) for k, v in by.items()}})
    rows.sort(key=lambda r: -r["power"])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    mine = next(r for r in rows if r["mine"])
    n = len(rows)
    positions = []
    for pos in POS_ORDER:
        vals = sorted([r["by_pos"].get(pos, 0.0) for r in rows], reverse=True)
        if not vals or vals[0] == 0:
            continue
        mv = mine["by_pos"].get(pos, 0.0)
        positions.append({"pos": pos, "you": mv, "rank": 1 + sum(1 for v in vals if v > mv),
                          "min": vals[-1], "max": vals[0], "avg": round(sum(vals) / n, 1)})
    lines = ["You rank %s of %d in overall roster strength." % (_ord(mine["rank"]), n)]
    if positions:
        best = min(positions, key=lambda x: (x["rank"], -x["you"]))
        worst = max(positions, key=lambda x: (x["rank"], -x["you"]))
        lines.append("Strongest spot: %s (%s of %d)." % (best["pos"], _ord(best["rank"]), n))
        if worst["pos"] != best["pos"]:
            lines.append("Weakest spot: %s (%s of %d)." % (worst["pos"], _ord(worst["rank"]), n))
    return {"power": rows, "positions": positions, "summary": lines, "teams": n}


def history_report(data):
    sched, mine_id = data.get("schedule") or [], data["my_team"].get("id")
    names = {data["my_team"]["id"]: data["my_team"]["name"]}
    for t in data.get("other_teams") or []:
        names[t.get("id")] = t["name"]
    done = {}
    for m in sched:
        h, a = m.get("home"), m.get("away")
        if not h or not a or m.get("winner") in (None, "UNDECIDED"):
            continue
        if h.get("points") is None or a.get("points") is None:
            continue
        done.setdefault(m["week"], []).append((h, a))
    weeks = sorted(done)
    if not weeks:
        return None
    ids = set(names)
    wins = losses = 0
    pf = pa = 0.0
    exp = 0.0
    aw = al = 0
    series = []
    for w in weeks:
        pts = {}
        for h, a in done[w]:
            pts[h["id"]] = h["points"]
            pts[a["id"]] = a["points"]
        if mine_id not in pts:
            continue
        my = pts[mine_id]
        opp_pts = None
        for h, a in done[w]:
            if h["id"] == mine_id:
                opp_pts = a["points"]
            elif a["id"] == mine_id:
                opp_pts = h["points"]
        others = [v for k, v in pts.items() if k != mine_id]
        beat = sum(1 for v in others if my > v) + 0.5 * sum(1 for v in others if my == v)
        aw += beat
        al += len(others) - beat
        exp += beat / len(others) if others else 0
        if opp_pts is not None:
            pf += my
            pa += opp_pts
            if my > opp_pts:
                wins += 1
            elif my < opp_pts:
                losses += 1
        series.append({"week": w, "you": round(my, 1), "avg": round(sum(pts.values()) / len(pts), 1),
                       "opp": None if opp_pts is None else round(opp_pts, 1)})
    if not series:
        return None
    luck = wins - exp
    if luck >= 1:
        msg = "Lucky: you've won %.1f more games than your scoring deserves." % luck
    elif luck <= -1:
        msg = "Unlucky: you've won %.1f fewer games than your scoring deserves." % -luck
    else:
        msg = "Your record matches your scoring. No luck either way."
    standings = []
    for tid in ids:
        w_ = l_ = 0
        pfs = 0.0
        for w in weeks:
            for h, a in done[w]:
                for x, y in ((h, a), (a, h)):
                    if x["id"] == tid:
                        pfs += x["points"]
                        w_ += x["points"] > y["points"]
                        l_ += x["points"] < y["points"]
        standings.append({"name": names[tid], "mine": tid == mine_id, "w": w_, "l": l_, "pf": round(pfs, 1)})
    standings.sort(key=lambda r: (-r["w"], -r["pf"]))
    return {"series": series, "record": [wins, losses], "all_play": [aw, al],
            "pf": round(pf, 1), "pa": round(pa, 1), "expected_wins": round(exp, 1),
            "luck": round(luck, 1), "summary": msg, "standings": standings}


def build_brief(lineup, pickups, drops, matchup=None):
    lines = []
    if matchup and not matchup.get("final"):
        lines.append("Win chance vs %s: %d%%" % (matchup["opponent"], matchup["win_pct"]))
    for s in lineup["swaps"][:2]:
        lines.append("Start %s over %s (+%.1f)" % (s["start"]["name"], s["sit"]["name"], s["gain"]))
    for w in lineup["warnings"][:2]:
        lines.append("%s is %s" % (w["name"], w["injury"].replace("_", " ").title()))
    for p in pickups[:2]:
        d = (" for " + p["drop"]["name"]) if p["drop"] else ""
        lines.append("Add %s%s (+%.1f)" % (p["add"]["name"], d, p["gain"]))
    if not lines:
        lines.append("Lineup is already optimal. No moves needed.")
    return lines


def analyze(data):
    me, slots = data["my_team"], data["slots"]
    lineup, base_total = lineup_report(me, slots)
    pickups, watch = pickup_report(me, data["free_agents"], slots, base_total)
    drops = drop_report(me, slots)
    trades = trade_report(me, data["other_teams"], slots)
    def safe(f):
        try:
            return f(data)
        except Exception:
            return None
    matchup, league, history = safe(matchup_report), safe(league_report), safe(history_report)
    return {
        "schema": 3,
        "others": [{"name": t["name"], "players": [_brief(p) for p in sorted(
            t["players"], key=lambda p: -ros(p))[:10]]} for t in data.get("other_teams", [])],
        "matchup": matchup, "league": league, "history": history,
        "meta": data["meta"],
        "lineup": lineup,
        "pickups": pickups,
        "watchlist": watch,
        "drops": drops,
        "trades": trades,
        "brief": build_brief(lineup, pickups, drops, matchup),
    }
