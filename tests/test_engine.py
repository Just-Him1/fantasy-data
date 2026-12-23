import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
import analyze  # noqa: E402
import demo  # noqa: E402
import espn  # noqa: E402


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.res = analyze.analyze(demo.demo())

    def test_totals_match_earlier_hand_analysis(self):
        lu = self.res["lineup"]
        self.assertAlmostEqual(lu["locked_points"], 27.0, places=2)
        self.assertAlmostEqual(lu["current_total"], 122.61, places=2)
        self.assertAlmostEqual(lu["optimal_total"], 122.61, places=2)
        self.assertEqual(lu["swaps"], [])
        self.assertEqual(lu["warnings"], [])

    def test_locked_players_never_suggested(self):
        names = [p["add"]["name"] for p in self.res["pickups"]]
        self.assertNotIn("J. Rook", names)

    def test_drop_candidates_are_the_three_weakest_bench_players(self):
        d = {x["player"]["name"] for x in self.res["drops"]}
        self.assertEqual(d, {"L. Dunn", "I. Moss", "N. Gray"})
        self.assertNotIn("J. Rook", d)
        self.assertNotIn("P. Shaw", d)

    def test_pickups_have_positive_gain_and_a_drop(self):
        self.assertTrue(self.res["pickups"])
        for p in self.res["pickups"]:
            self.assertGreater(p["gain"], 0)
        te = [p for p in self.res["pickups"] if p["add"]["pos"] == "TE"][0]
        self.assertAlmostEqual(te["gain"], 10.2 - 8.55, places=2)
        self.assertIsNotNone(te["drop"])

    def test_trades_help_both_sides(self):
        self.assertTrue(self.res["trades"])
        for t in self.res["trades"]:
            self.assertGreaterEqual(t["you_gain"], 1.0)
            self.assertGreaterEqual(t["they_gain"], 0.5)

    def test_out_starter_gets_flagged_and_swapped(self):
        data = demo.demo()
        for p in data["my_team"]["players"]:
            if p["name"] == "E. Wren":
                p["injury"] = "OUT"
        res = analyze.analyze(data)
        self.assertEqual([w["name"] for w in res["lineup"]["warnings"]], ["E. Wren"])
        self.assertEqual(res["lineup"]["swaps"][0]["start"]["name"], "O. Vale")
        self.assertEqual(res["lineup"]["swaps"][0]["sit"]["name"], "E. Wren")

    def test_json_serialisable(self):
        json.dumps(self.res)


class EspnParseTests(unittest.TestCase):
    def test_parse_player_reads_week_projection_and_actual(self):
        entry = {"lineupSlotId": 23, "playerPoolEntry": {"player": {
            "id": 1, "fullName": "Test Back", "defaultPositionId": 2, "proTeamId": 22,
            "injuryStatus": "QUESTIONABLE", "ownership": {"percentOwned": 55.5},
            "stats": [
                {"scoringPeriodId": 12, "statSplitTypeId": 1, "statSourceId": 1, "appliedTotal": 14.567},
                {"scoringPeriodId": 12, "statSplitTypeId": 1, "statSourceId": 0, "appliedTotal": 20.0},
                {"scoringPeriodId": 11, "statSplitTypeId": 1, "statSourceId": 1, "appliedTotal": 99},
                {"scoringPeriodId": 0, "statSplitTypeId": 0, "statSourceId": 0, "appliedAverage": 11.234},
            ]}}}
        p = espn.parse_player(entry, 12)
        self.assertEqual((p["name"], p["pos"], p["team"], p["slot"]), ("Test Back", "RB", "ARI", "FLEX"))
        self.assertEqual((p["proj"], p["actual"], p["ppg"]), (14.57, 20.0, 11.23))
        self.assertTrue(p["locked"])
        self.assertEqual(p["injury"], "QUESTIONABLE")

    def test_free_agent_entry_has_no_slot(self):
        p = espn.parse_player({"player": {"id": 2, "fullName": "FA Guy", "defaultPositionId": 4,
                                          "proTeamId": 0, "stats": []}}, 12)
        self.assertEqual((p["slot"], p["pos"], p["injury"], p["locked"]), ("FA", "TE", "ACTIVE", False))

    def test_fetch_with_fake_espn(self):
        def player(i, name, pos, proj, slot=None):
            e = {"playerPoolEntry": {"player": {"id": i, "fullName": name, "defaultPositionId": pos,
                 "proTeamId": 9, "stats": [{"scoringPeriodId": 12, "statSplitTypeId": 1,
                                            "statSourceId": 1, "appliedTotal": proj}]}}}
            if slot is not None:
                e["lineupSlotId"] = slot
            return e
        first = {"scoringPeriodId": 12}
        full = {"settings": {"name": "Fake League", "rosterSettings": {"lineupSlotCounts":
                {"0": 1, "2": 1, "20": 5, "21": 1}}},
                "teams": [
                    {"id": 1, "name": "Me", "roster": {"entries": [player(1, "QB One", 1, 20, 0),
                                                                    player(2, "RB One", 2, 12, 2)]}},
                    {"id": 2, "location": "Other", "nickname": "Squad",
                     "roster": {"entries": [player(3, "QB Two", 1, 18, 0)]}}]}
        fas = {"players": [player(9, "Free RB", 2, 15)]}
        calls = []

        def fake_get(url, cookies, headers=None):
            calls.append(url)
            if "kona_player_info" in url:
                return fas
            return full if "mRoster" in url else first
        orig = espn._get
        espn._get = fake_get
        try:
            data = espn.fetch({"league_id": "1", "team_id": 1, "season": 2026}, {})
        finally:
            espn._get = orig
        self.assertEqual(data["slots"], {"QB": 1, "RB": 1})
        self.assertEqual(data["meta"]["week"], 12)
        self.assertEqual(data["other_teams"][0]["name"], "Other Squad")
        self.assertEqual(data["free_agents"][0]["name"], "Free RB")
        res = analyze.analyze(data)
        self.assertEqual(res["pickups"][0]["add"]["name"], "Free RB")
        self.assertAlmostEqual(res["pickups"][0]["gain"], 3.0, places=2)


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.res = analyze.analyze(demo.demo())

    def test_matchup(self):
        m = self.res["matchup"]
        self.assertEqual(m["opponent"], "Sample Team A")
        self.assertTrue(0.0 < m["win_prob"] < 1.0)
        self.assertGreater(m["you"], m["them"])
        self.assertGreater(m["win_prob"], 0.5)
        self.assertTrue(self.res["brief"][0].startswith("Win chance"))

    def test_league(self):
        lg = self.res["league"]
        self.assertEqual(lg["teams"], 6)
        self.assertEqual(sorted(r["rank"] for r in lg["power"]), [1, 2, 3, 4, 5, 6])
        self.assertEqual(sum(1 for r in lg["power"] if r["mine"]), 1)
        self.assertTrue(all(1 <= p["rank"] <= 6 for p in lg["positions"]))

    def test_history(self):
        h = self.res["history"]
        self.assertEqual(len(h["series"]), 11)
        self.assertEqual(sum(h["record"]), 11)
        self.assertAlmostEqual(h["all_play"][0] + h["all_play"][1], 55.0)
        self.assertAlmostEqual(h["luck"], h["record"][0] - h["expected_wins"], places=1)
        self.assertEqual(len(h["standings"]), 6)

    def test_parse_schedule(self):
        raw = {"schedule": [{"matchupPeriodId": 3, "winner": "HOME",
                             "home": {"teamId": 1, "totalPoints": 100.5},
                             "away": {"teamId": 2, "totalPoints": 90}},
                            {"matchupPeriodId": 4, "home": {"teamId": 1}}]}
        out = espn.parse_schedule(raw)
        self.assertEqual(out[0]["home"]["points"], 100.5)
        self.assertIsNone(out[1]["away"])
        self.assertEqual(espn.parse_schedule(None), [])

    def test_missing_schedule_is_fine(self):
        d = demo.demo()
        d.pop("schedule")
        res = analyze.analyze(d)
        self.assertIsNone(res["matchup"])
        self.assertIsNone(res["history"])
        self.assertIsNotNone(res["league"])
        json.dumps(res)

    def test_bye_week_and_garbage(self):
        d = demo.demo()
        d["schedule"] = [{"week": 12, "home": {"id": 1, "points": 0}, "away": None, "winner": "UNDECIDED"}, {}]
        res = analyze.analyze(d)
        self.assertIsNone(res["matchup"])
        json.dumps(res)

    def test_schedule_failure_does_not_break_fetch(self):
        first = {"scoringPeriodId": 12, "status": {"currentMatchupPeriod": 12}}
        full = {"settings": {"name": "L", "rosterSettings": {"lineupSlotCounts": {"0": 1}}},
                "teams": [{"id": 1, "name": "Me", "roster": {"entries": []}}]}

        def fake_get(url, cookies, headers=None):
            if "mMatchupScore" in url:
                raise espn.EspnError("boom")
            if "kona_player_info" in url:
                return {"players": []}
            return full if "mRoster" in url else first
        orig = espn._get
        espn._get = fake_get
        try:
            data = espn.fetch({"league_id": "1", "team_id": 1, "season": 2026}, {})
        finally:
            espn._get = orig
        self.assertEqual(data["schedule"], [])


class CoachTests(unittest.TestCase):
    def test_context_has_real_data(self):
        ctx = __import__("coach").build_context(analyze.analyze(demo.demo()))
        for needle in ("A. Quill", "Win chance" if False else "win chance", "Sample Team A", "Top free agents"):
            self.assertIn(needle, ctx)

    def test_ask_parses_reply_and_errors(self):
        import coach, io, urllib.error, urllib.request
        res = analyze.analyze(demo.demo())
        seen = {}

        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): pass

        def ok(req, timeout=0):
            seen["body"] = json.loads(req.data)
            seen["key"] = req.get_header("X-api-key")
            return R(json.dumps({"content": [{"type": "text", "text": "Start Wren."}]}).encode())
        orig = urllib.request.urlopen
        urllib.request.urlopen = ok
        try:
            out = coach.ask("sk-ant-test", res, [{"role": "user", "content": "help"}])
            self.assertEqual(out, "Start Wren.")
            self.assertEqual(seen["key"], "sk-ant-test")
            self.assertIn("A. Quill", seen["body"]["system"])
            with self.assertRaises(ValueError):
                coach.ask("k", res, [{"role": "assistant", "content": "hi"}])

            def bad(req, timeout=0):
                raise urllib.error.HTTPError("u", 401, "x", {}, None)
            urllib.request.urlopen = bad
            with self.assertRaises(PermissionError):
                coach.ask("k", res, [{"role": "user", "content": "q"}])
        finally:
            urllib.request.urlopen = orig


if __name__ == "__main__":
    unittest.main()
