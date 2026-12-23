# Fantasy Data: instructions for Claude Code

Fantasy Data is a macOS app (local Python engine plus a web page in its own window) that reads a user's ESPN fantasy football team and gives advice. Standard library only. No package installs are needed.

## If the user says "install this"

Do these steps in order and report what you did in plain words.

1. **Check the platform.** Run `uname -s`. The app is for macOS (`Darwin`). If it is anything else, tell the user it only runs on a Mac and stop.
2. **Check Python.** Run `/usr/bin/python3 -c 'import sys; print(sys.version_info[:2] >= (3, 9))'`. If it fails or prints `False`, tell the user to run `xcode-select --install` in Terminal, wait for it to finish, then continue. That install needs their click, so do not try to script it.
3. **Get the code.** If you are not already in this repo, clone it: `git clone https://github.com/Just-Him1/fantasy-data.git && cd fantasy-data`.
4. **Run the tests.** `python3 tests/test_engine.py`. Expect `OK`. If a test fails, stop and tell the user.
5. **Build.** `./packaging/build_app.sh`. This creates `dist/Fantasy Data.app`.
6. **Install.** Run `mkdir -p ~/Applications`, then `rm -rf ~/Applications/"Fantasy Data.app"`, then `cp -R "dist/Fantasy Data.app" ~/Applications/`. If a Fantasy Data window is already open, tell the user to quit it first (Command-Q).
7. **Open it.** `open ~/Applications/"Fantasy Data.app"`. A locally built app does not trigger the Gatekeeper warning. If macOS does show one, point the user to the "First open" section of `README.md`.
8. **Hand over.** Tell the user the app is open, that they can click **Try it with demo data** or **Connect my ESPN team**, and that the README has the steps for finding their ESPN values.

## Credentials: rules you must follow

- **Never ask the user to paste their `espn_s2` cookie, `SWID` cookie or Anthropic API key into the chat.** They type those into the app's own form. If the user volunteers one, do not repeat it, store it or put it in any file or command.
- **Do not read, print or copy** the Keychain items named `FantasyData-*`, anything in `~/Library/Application Support/FantasyData`, or `~/Library/Logs/FantasyData.log`. These hold the user's private data.
- **Never commit** cookies, keys, league IDs, real team or owner names, cached ESPN responses, logs, or build output. `.gitignore` covers the usual files, but check `git status` before every commit.
- **Do not make network calls with the user's credentials.** The app does that itself, on their machine.
- If asked to push, release or change anything on GitHub, confirm with the user first.

## Layout

| Path | What it is |
|---|---|
| `engine/espn.py` | ESPN client: fetches and parses team, free agents, other teams, schedule |
| `engine/analyze.py` | Lineup optimizer, pickups, trades, matchup, league, history |
| `engine/coach.py` | Builds context and calls the Claude API for Ask coach |
| `engine/server.py` | Local server on `127.0.0.1:47615`, Keychain secrets, launchd schedule, notifications |
| `engine/demo.py` | Entirely fictional demo data |
| `web/index.html` | The whole interface, plain HTML, CSS and JavaScript |
| `packaging/` | App bundle pieces and `build_app.sh` |
| `tests/test_engine.py` | Unit tests; no network needed |

## Working on the code

- Keep it dependency-free: Python standard library only, no frameworks in the page.
- Run `python3 tests/test_engine.py` after every engine change.
- The version lives in two places that must match: `VERSION` in `engine/server.py` and `WANT` in `packaging/FantasyData`. `build_app.sh` fails if they differ. Bump both when shipping a change, because the launcher uses the version to restart an old background engine after an update.
- Demo data must stay fictional. Never put a real roster, league or person in it, in tests, or in screenshots.
- ESPN's API is unofficial and can change. Keep the schedule fetch isolated so a failure there cannot break the rest of a refresh.
- To release: bump the version, run `./packaging/build_app.sh --zip`, and attach `dist/FantasyData-<version>.zip` to a GitHub Release. Do not commit `dist/`.
