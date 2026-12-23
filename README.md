# Fantasy Data

A small Mac app that reads your ESPN fantasy football team and the free agents in your league, then tells you each week who to start, who to add or drop, and which trades make sense. It also shows your matchup odds and how you stack up against the rest of the league, and it has an optional chat where you can ask a Claude-powered coach about your team.

It only gives advice. It never makes a move in ESPN for you.

![This week](docs/screenshots/this-week.png)

*Screenshots show built-in demo data. Every name and number in them is made up.*

## Features

- **Lineup, pickup and trade advice.** Builds the best legal lineup from ESPN's projections, with injury adjustments (OUT counts as zero, doubtful as half, questionable at 90%) and players who already played counted at their real score. It tries each free agent on your roster and suggests one-for-one trades that help both sides.
- **Matchup and league view.** A win-probability estimate against this week's opponent, a slot-by-slot points breakdown, power rankings for every team, your strength at each position, a season score chart, and a check on whether your record is lucky or unlucky.
- **Ask coach.** A chat (optional) where you ask questions in plain English, such as "how do I improve my starting lineup?". It answers using your roster, opponent, league rosters and top free agents. It needs your own Anthropic API key.
- **Weekly refresh.** Optionally refreshes on Tuesday, Thursday and Sunday and sends a Mac notification with your brief.
- **Demo mode.** Look around with made-up data before you connect ESPN.

| Matchup | League |
|---|---|
| ![Matchup](docs/screenshots/matchup.png) | ![League](docs/screenshots/league.png) |

## Install

### Option 1: Download the app

1. Go to the [Releases page](../../releases) and download `FantasyData-1.0.zip`.
2. Double-click the zip to unpack it, then drag **Fantasy Data** into your Applications folder (or `~/Applications`).
3. Follow **First open** below. The app is not signed with an Apple developer certificate, so macOS blocks it the first time.

### Option 2: Let Claude Code install it

Open [Claude Code](https://claude.com/claude-code), paste this repo's link, and say **"install this"**. `CLAUDE.md` tells it how to build and install the app for you. It will not ask you to paste your ESPN login into the chat. You type that into the app yourself.

### Option 3: Build it yourself

```bash
git clone https://github.com/Just-Him1/fantasy-data.git
cd fantasy-data
python3 tests/test_engine.py          # optional: run the tests
./packaging/build_app.sh              # builds dist/Fantasy Data.app
cp -R "dist/Fantasy Data.app" ~/Applications/
open ~/Applications/"Fantasy Data.app"
```

An app you build yourself is not downloaded from the internet, so macOS does not show the warning below.

### Requirements

- A Mac. It was built and tested on an Apple Silicon Mac on a current version of macOS. The app declares macOS 11 as its minimum, but older versions have not been tested.
- Python 3.9 or newer from Apple's Command Line Tools. If they are missing, the app tells you to run `xcode-select --install`. There is nothing else to install, because the app uses only Python's standard library.
- Google Chrome is optional. If it is installed, the app opens in its own Chrome window. Otherwise it opens in your default browser.

## First open (the "Open Anyway" steps)

Apple shows a warning for apps that are downloaded and not notarized. This is expected for this app. You only do this once.

1. Double-click **Fantasy Data**. macOS says it can't verify the app. Click **Done** (do not click "Move to Bin").
2. Open **System Settings, then Privacy & Security**, and scroll down to the **Security** section.
3. Find the message that **"Fantasy Data" was blocked**, and click **Open Anyway**.
4. Enter your password or use Touch ID, then click **Open** in the final prompt.

The wording and layout differ a little between macOS versions. On older versions you can instead **right-click the app, choose Open, then click Open**.

If you would rather use Terminal, this removes the download flag from the app:

```bash
xattr -dr com.apple.quarantine "/Applications/Fantasy Data.app"
```

The first time it runs, macOS may also offer to install the Command Line Tools. Click **Install**, wait for it to finish, then open the app again.

## Connect your ESPN team

Fantasy Data uses your own ESPN login, so it can see your private league. Click **Try it with demo data** first if you want to look around.

1. In Chrome, open `fantasy.espn.com/football`, sign in, and open your team. The address ends like `?leagueId=12345678&teamId=4`. Those are your league ID and team ID.
2. Press **Option-Command-I** to open Developer Tools. Click the **Application** tab, then **Cookies**, then `https://fantasy.espn.com`.
3. Find the cookies named `espn_s2` and `SWID`. Copy each value.
4. In Fantasy Data, click **Connect my ESPN team** and paste the four values.

The cookies expire after a while. If the app says ESPN rejected your login, go to **Settings, then Update login** and paste fresh ones. Treat these two values like a password, and never share or post them.

## Ask coach (optional)

1. Create an API key at [console.anthropic.com](https://console.anthropic.com) and add a few dollars of credit. The API is billed separately from a Claude subscription.
2. Open the **Ask coach** tab and paste the key.

## How it works

```
 ESPN's unofficial fantasy API  -->  engine (Python, standard library)  -->  local web page
     your cookies, read-only         analysis + a small local server        HTML/CSS/JS, SVG charts
```

- **Data source.** ESPN's unofficial, undocumented fantasy API, read with your own `espn_s2` and `SWID` cookies. It is not an official or supported interface, so ESPN can change or block it at any time.
- **Engine.** Plain Python 3 with no third-party packages. `engine/espn.py` fetches and parses data, `engine/analyze.py` does the lineup, pickup, trade, matchup and league analysis, `engine/coach.py` talks to Claude, and `engine/server.py` runs a small server on `127.0.0.1:47615` (your machine only).
- **Interface.** A single page in `web/index.html` (plain JavaScript, no frameworks).
- **The app bundle.** `packaging/build_app.sh` assembles a macOS `.app` without Xcode. The launcher starts the engine if it isn't running and opens the window.
- **Credentials.** Your ESPN cookies and Anthropic key are stored in the macOS Keychain.
- **Weekly refresh.** Uses a macOS launchd job and system notifications.

**The advice model, briefly.** A player's value is their ESPN projection (or real score if the game is done), reduced for injury status. The lineup is the best legal lineup under your league's slot rules. A free agent is suggested only if adding them actually improves your lineup. A trade is suggested only if it improves both teams' lineups. Win probability and the lucky/unlucky score are rough estimates, not ESPN's numbers.

## Privacy and security

- **Stays on your Mac:** your league data, roster, cached results and logs live in `~/Library/Application Support/FantasyData` and `~/Library/Logs/FantasyData.log`. None of it is in this repo.
- **Sent to ESPN:** your cookies, to read your league. Nothing else.
- **Sent to Anthropic:** only if you use Ask coach. Your roster, matchup and league text goes with each question. Your ESPN cookies are never sent.
- **The local server** only accepts requests from your own machine, checks the host header, and requires a custom header on every change.
- **Known limitation.** On macOS the app saves secrets by calling the system `security` tool, which briefly places the value on that command's argument list. Other programs running as your user could see it for that moment. This is a limitation of that approach, not a network exposure.

To uninstall completely, delete the app and run:

```bash
launchctl bootout "gui/$(id -u)/com.fantasydata.refresh" 2>/dev/null
rm -f ~/Library/LaunchAgents/com.fantasydata.refresh.plist
rm -rf ~/Library/Application\ Support/FantasyData ~/Library/Logs/FantasyData.log
for k in espn_s2 swid anthropic_key; do security delete-generic-password -a FantasyData -s "FantasyData-$k" 2>/dev/null; done
```

## What it does not do

- It does not make lineup changes, claims or trades in ESPN. You do that yourself.
- It does not read waiver priority or FAAB budgets, so check them before you claim a player.
- It does not update live during games. Press **Refresh** for new scores.
- It does not use news, weather or betting lines. Its inputs are ESPN's projections and injury tags.
- It is not tested on every league format. It reads your league's lineup slots from ESPN, but scoring settings and unusual formats may produce odd advice.

## Development

```bash
python3 tests/test_engine.py     # 19 tests, no network needed
```

The tests use made-up data and a fake ESPN response. Contributions are welcome. Please keep the engine dependency-free, and keep all demo data fictional.

## Built with Claude

This project was designed and written with Claude (Anthropic) in a Claude Code session, and the Ask coach feature runs on Claude. It is an independent project, not made by or affiliated with ESPN, Anthropic or the NFL.

## License

[MIT](LICENSE)
