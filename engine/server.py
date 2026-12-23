#!/usr/bin/env python3
"""Fantasy Data: local engine. Standard library only (Python 3.9+).

  server.py --serve [--port N]    run the dashboard server (127.0.0.1 only)
  server.py --refresh [--notify]  fetch + analyze once, then exit (used by the weekly schedule)
"""
import argparse
import datetime
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze  # noqa: E402
import demo  # noqa: E402
import coach  # noqa: E402
import espn  # noqa: E402

WEB = os.path.join(os.path.dirname(HERE), "web")
HOME = os.environ.get("FD_HOME") or os.path.expanduser("~")
SUPPORT = os.path.join(HOME, "Library", "Application Support", "FantasyData")
CONFIG = os.path.join(SUPPORT, "config.json")
LATEST = os.path.join(SUPPORT, "latest.json")
SECRETS_FILE = os.path.join(SUPPORT, "secrets.json")  # only used where there is no Keychain
LAUNCH_DIR = os.path.join(HOME, "Library", "LaunchAgents")
LABEL = "com.fantasydata.refresh"
PLIST = os.path.join(LAUNCH_DIR, LABEL + ".plist")
LOG = os.path.join(HOME, "Library", "Logs", "FantasyData.log")
STALE_HOURS = 6
VERSION = "1.0"
IDLE_EXIT_SECONDS = 600

_lock = threading.Lock()
_last_ping = time.time()


# ---------- small helpers ----------
def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, obj, private=False):
    _ensure_dir(os.path.dirname(path))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    if private:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


# ---------- secrets (macOS Keychain) ----------
def _has_keychain():
    return sys.platform == "darwin" and shutil.which("security") is not None


def secret_set(name, value):
    if _has_keychain():
        subprocess.run(["security", "add-generic-password", "-U", "-a", "FantasyData",
                        "-s", "FantasyData-" + name, "-w", value],
                       check=True, capture_output=True)
    else:
        d = _read_json(SECRETS_FILE, {})
        d[name] = value
        _write_json(SECRETS_FILE, d, private=True)


def secret_get(name):
    if _has_keychain():
        r = subprocess.run(["security", "find-generic-password", "-a", "FantasyData",
                            "-s", "FantasyData-" + name, "-w"], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    return _read_json(SECRETS_FILE, {}).get(name)


def secret_delete(name):
    if _has_keychain():
        subprocess.run(["security", "delete-generic-password", "-a", "FantasyData",
                        "-s", "FantasyData-" + name], capture_output=True)
    else:
        d = _read_json(SECRETS_FILE, {})
        d.pop(name, None)
        _write_json(SECRETS_FILE, d, private=True)


# ---------- state ----------
def load_config():
    return _read_json(CONFIG, {})


def is_configured(cfg=None):
    cfg = cfg if cfg is not None else load_config()
    return bool(cfg.get("league_id") and cfg.get("team_id")
                and secret_get("espn_s2") and secret_get("swid"))


def refresh():
    """Fetch (or use demo data), analyze, save. Returns the saved record."""
    with _lock:
        cfg = load_config()
        prev = _read_json(LATEST, {})
        try:
            if cfg.get("demo") or not is_configured(cfg):
                data = demo.demo()
            else:
                data = espn.fetch(cfg, {"espn_s2": secret_get("espn_s2"),
                                        "swid": secret_get("swid")})
            rec = {"result": analyze.analyze(data), "error": None, "updated": now_iso()}
        except espn.EspnError as e:
            rec = {"result": prev.get("result"), "error": str(e), "updated": prev.get("updated")}
        except Exception as e:  # keep the app alive whatever happens
            rec = {"result": prev.get("result"),
                   "error": "Something unexpected went wrong: %s" % e,
                   "updated": prev.get("updated")}
        _write_json(LATEST, rec)
        return rec


def _stale(updated):
    if not updated:
        return True
    try:
        t = datetime.datetime.fromisoformat(updated)
        return (datetime.datetime.now().astimezone() - t).total_seconds() > STALE_HOURS * 3600
    except ValueError:
        return True


def schedule_wanted():
    py = sys.executable or "/usr/bin/python3"
    return {
        "Label": LABEL,
        "ProgramArguments": [py, os.path.join(HERE, "server.py"), "--refresh", "--notify"],
        "StartCalendarInterval": [
            {"Weekday": 2, "Hour": 10, "Minute": 0},   # Tuesday: waivers just cleared
            {"Weekday": 4, "Hour": 12, "Minute": 0},   # Thursday: before the night game
            {"Weekday": 0, "Hour": 9, "Minute": 0},    # Sunday: before kickoff
        ],
        "StandardErrorPath": LOG,
        "StandardOutPath": LOG,
    }


def schedule_installed():
    try:
        with open(PLIST, "rb") as f:
            return plistlib.load(f) == schedule_wanted()
    except Exception:
        return False


def install_schedule():
    if sys.platform != "darwin":
        return False
    _ensure_dir(LAUNCH_DIR)
    _ensure_dir(os.path.dirname(LOG))
    with open(PLIST, "wb") as f:
        plistlib.dump(schedule_wanted(), f)
    uid = str(os.getuid())
    subprocess.run(["launchctl", "bootout", "gui/%s/%s" % (uid, LABEL)], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", "gui/" + uid, PLIST], capture_output=True)
    if r.returncode != 0:
        subprocess.run(["launchctl", "load", "-w", PLIST], capture_output=True)
    return schedule_installed()


def notify(lines):
    if sys.platform != "darwin" or not lines:
        return
    msg = "; ".join(lines[:3]).replace("\\", " ").replace('"', "'")[:230]
    subprocess.run(["osascript", "-e",
                    'display notification "%s" with title "Fantasy Data" subtitle "Your weekly brief"' % msg],
                   capture_output=True)


def state():
    cfg = load_config()
    rec = _read_json(LATEST, {})
    configured = is_configured(cfg)
    demo_on = bool(cfg.get("demo"))
    return {
        "configured": configured,
        "demo": demo_on,
        "started": configured or demo_on or bool(rec.get("result")),
        "config": {"league_id": cfg.get("league_id"), "team_id": cfg.get("team_id")},
        "result": rec.get("result"),
        "error": rec.get("error"),
        "updated": rec.get("updated"),
        "stale": _stale(rec.get("updated")) or (
            bool(rec.get("result")) and (rec["result"].get("schema") or 0) < 3
            and (rec["result"].get("meta") or {}).get("source") != "demo"),
        "schedule": schedule_installed(),
        "ai": bool(secret_get("anthropic_key")),
        "scheduling_possible": sys.platform == "darwin",
    }


# ---------- setup input ----------
def clean_swid(v):
    v = urllib.parse.unquote(str(v)).strip().strip('"').strip("'")
    v = v.strip("{}")
    return "{%s}" % v if v else ""


def clean_s2(v):
    v = str(v).strip().strip('"').strip("'")
    if v.lower().startswith("espn_s2="):
        v = v[8:]
    return v.strip().rstrip(";")


def do_setup(body):
    league = re.sub(r"\D", "", str(body.get("league_id", "")))
    team = re.sub(r"\D", "", str(body.get("team_id", "")))
    s2 = clean_s2(body.get("espn_s2", ""))
    swid = clean_swid(body.get("swid", ""))
    if not league or not team:
        return {"ok": False, "error": "League ID and team ID should be numbers, like 12345678 and 4."}
    if len(s2) < 40 or len(swid) < 10:
        return {"ok": False, "error": "The espn_s2 and SWID values look too short. Copy the whole value of each cookie."}
    old_cfg, old_latest = _read_json(CONFIG, None), _read_json(LATEST, None)
    old_s2, old_swid = secret_get("espn_s2"), secret_get("swid")
    secret_set("espn_s2", s2)
    secret_set("swid", swid)
    _write_json(CONFIG, {"league_id": league, "team_id": team, "demo": False})
    rec = refresh()
    if rec.get("error"):
        # Connecting failed: put back exactly what was there before.
        for name, val in (("espn_s2", old_s2), ("swid", old_swid)):
            secret_set(name, val) if val else secret_delete(name)
        for path, val in ((CONFIG, old_cfg), (LATEST, old_latest)):
            if val is None:
                try:
                    os.remove(path)
                except OSError:
                    pass
            else:
                _write_json(path, val)
        return {"ok": False, "error": rec["error"]}
    try:
        install_schedule()
    except Exception:
        pass
    return {"ok": True}


# ---------- http ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "FantasyData"
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").lower()
        port = self.server.server_address[1]
        return host in ("127.0.0.1:%d" % port, "localhost:%d" % port)

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'")
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def do_GET(self):
        global _last_ping
        if not self._host_ok():
            return self._json({"error": "forbidden"}, 403)
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/ping":
            _last_ping = time.time()
            return self._json({"ok": True, "version": VERSION})
        if path == "/api/state":
            _last_ping = time.time()
            return self._json(state())
        if path in ("/", "/index.html"):
            try:
                with open(os.path.join(WEB, "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html")
            except OSError:
                return self._send(500, "index.html is missing", "text/plain")
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-FD") != "1":
            return self._json({"error": "forbidden"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 60000)).decode("utf-8") or "{}") if n else {}
        except ValueError:
            return self._json({"ok": False, "error": "bad request"}, 400)
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/setup":
            out = do_setup(body)
        elif path == "/api/refresh":
            rec = refresh()
            out = {"ok": not rec.get("error"), "error": rec.get("error")}
        elif path == "/api/demo":
            cfg = load_config()
            cfg["demo"] = True
            _write_json(CONFIG, cfg)
            refresh()
            out = {"ok": True}
        elif path == "/api/reset":
            for k in ("espn_s2", "swid"):
                secret_delete(k)
            for p in (CONFIG, LATEST):
                try:
                    os.remove(p)
                except OSError:
                    pass
            out = {"ok": True}
        elif path == "/api/ai_key":
            key = str(body.get("key") or "").strip()
            if not key:
                secret_delete("anthropic_key")
                out = {"ok": True}
            elif not re.match(r"^sk-ant-[A-Za-z0-9_\-]{20,}$", key):
                out = {"ok": False, "error": "That doesn't look like an Anthropic key. It starts with sk-ant-."}
            else:
                secret_set("anthropic_key", key)
                out = {"ok": True}
        elif path == "/api/chat":
            key = secret_get("anthropic_key")
            if not key:
                out = {"ok": False, "error": "Add your Anthropic API key first."}
            else:
                try:
                    rec = _read_json(LATEST, {})
                    out = {"ok": True, "reply": coach.ask(key, rec.get("result"), body.get("messages") or [])}
                except (ValueError, PermissionError, RuntimeError) as e:
                    out = {"ok": False, "error": str(e)}
        elif path == "/api/quit":
            self._json({"ok": True})
            threading.Timer(0.3, lambda: os._exit(0)).start()
            return
        elif path == "/api/schedule":
            try:
                out = {"ok": bool(install_schedule())}
            except Exception as e:
                out = {"ok": False, "error": str(e)}
        else:
            return self._json({"error": "not found"}, 404)
        self._json(out)


def idle_watch():
    while True:
        time.sleep(30)
        if time.time() - _last_ping > IDLE_EXIT_SECONDS:
            os._exit(0)


def serve(port):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=idle_watch, daemon=True).start()
    cfg = load_config()
    if is_configured(cfg) and not schedule_installed():
        try:
            install_schedule()
        except Exception:
            pass
    srv.serve_forever()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--port", type=int, default=47615)
    a = ap.parse_args()
    if a.refresh:
        cfg = load_config()
        if not is_configured(cfg):
            return 0
        rec = refresh()
        if a.notify:
            if rec.get("error"):
                notify(["Couldn't refresh: " + rec["error"]])
            elif rec.get("result"):
                notify(rec["result"]["brief"])
        return 0
    serve(a.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
