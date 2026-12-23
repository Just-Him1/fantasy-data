"""Ask-the-coach: sends your analyzed team to Claude and returns its answer.
Standard library only. Your ESPN login is never sent; only roster/projection text."""
import json
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"

SYSTEM = """You are the fantasy football specialist built into the user's Fantasy Data Mac app.
Answer questions about THEIR team using the data below. Be direct, specific and short: name players,
give the reason in a sentence, and say what to do first. The user is chasing a better starting lineup,
not just a better bench, so look for real upgrades at starting spots: trades (offer what you would give
and get, and why the other manager would accept), waiver pickups that beat a current starter, and
start/sit calls. Projections come from ESPN and are noisy; say so when a call is close. Do not invent
players, stats, injuries or news that are not in the data. If the data can't answer something, say so.
Tone: dry, a little witty, never long-winded. Address the user as Mr. Stark.

TEAM DATA
"""


def _pl(p):
    bits = [p["name"], p["pos"]]
    if p.get("team"):
        bits.append(p["team"])
    s = " ".join(str(b) for b in bits)
    if p.get("actual") is not None and p.get("locked"):
        s += " final %.1f" % p["actual"]
    elif p.get("proj") is not None:
        s += " proj %.1f" % p["proj"]
    if p.get("injury") and p["injury"] != "ACTIVE":
        s += " [%s]" % p["injury"]
    return s


def build_context(result):
    r = result or {}
    m, L = r.get("meta") or {}, r.get("lineup") or {}
    out = ["%s, %s, week %s." % (m.get("team_name"), m.get("league_name"), m.get("week"))]
    if m.get("source") == "demo":
        out.append("NOTE: demo mode. Free agents and opposing teams are made-up samples; the user's roster is real.")
    out.append("Starters: " + "; ".join("%s: %s" % (p["slot"], _pl(p)) for p in L.get("starters", [])))
    out.append("Bench: " + "; ".join(_pl(p) for p in L.get("bench", [])))
    out.append("Projected total %.1f; best lineup %.1f." % (L.get("current_total", 0), L.get("optimal_total", 0)))
    mu = r.get("matchup")
    if mu:
        out.append("Matchup vs %s: you %.1f, them %.1f, win chance %d%%." % (
            mu["opponent"], mu["you"], mu["them"], round(mu["win_prob"] * 100)))
    lg = r.get("league")
    if lg:
        out.append("Power rank %s of %s. Position ranks: %s." % (
            next((t["rank"] for t in lg["power"] if t["mine"]), "?"), lg["teams"],
            ", ".join("%s %d/%d" % (p["pos"], p["rank"], lg["teams"]) for p in lg["positions"])))
    h = r.get("history")
    if h:
        out.append("Record %d-%d; all-play expected wins %.1f; %s" % (h["record"][0], h["record"][1], h["expected_wins"], h["summary"]))
    if r.get("pickups"):
        out.append("App's pickup ideas: " + "; ".join("add %s for %s (+%.1f)" % (
            x["add"]["name"], (x["drop"] or {}).get("name", "nobody"), x["gain"]) for x in r["pickups"]))
    for pos, ps in (r.get("watchlist") or {}).items():
        out.append("Top free agents %s: %s" % (pos, "; ".join(_pl(p) for p in ps[:5])))
    for t in r.get("trades") or []:
        out.append("Trade idea found by app: %s" % json.dumps(t, default=str)[:400])
    for t in r.get("others") or []:
        out.append("Team %s: %s" % (t["name"], "; ".join(_pl(p) for p in t["players"])))
    return "\n".join(out)


def ask(api_key, result, messages):
    msgs = [{"role": m["role"], "content": str(m["content"])[:4000]}
            for m in messages[-12:] if m.get("role") in ("user", "assistant") and m.get("content")]
    if not msgs or msgs[0]["role"] != "user":
        raise ValueError("Ask a question first.")
    body = json.dumps({"model": MODEL, "max_tokens": 6000,
                       "system": SYSTEM + build_context(result), "messages": msgs}).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "content-type": "application/json", "x-api-key": api_key, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise PermissionError("That API key was rejected. Check it in Settings.")
        if e.code == 429:
            raise RuntimeError("Rate limited. Try again in a minute.")
        raise RuntimeError("The AI service returned an error (%d)." % e.code)
    except (urllib.error.URLError, OSError):
        raise RuntimeError("Couldn't reach the AI service. Check your internet connection.")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    if not text.strip():
        why = data.get("stop_reason") or "unknown"
        kinds = ",".join(sorted({b.get("type", "?") for b in data.get("content", [])})) or "none"
        raise RuntimeError("The AI sent back no text (stop reason: %s, blocks: %s). Try again; if it repeats, send me this message." % (why, kinds))
    return text.strip()
