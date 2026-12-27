"""The designs the owner approved. One test per design, named after what the author sees.

If a test here fails, a design was lost: restore the design, do not edit the test.
Each test checks the report data, and the rendered page when Chrome is available
(set CHROME_BIN; the page checks are in design-contract.cjs).
"""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_kit as kit
import test_restore_units as units
import trial_demo
from rb3 import peerset, standing, trial, trial_score, tryout

STATE = {}
MAC = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def setUpModule():
    out = Path(tempfile.mkdtemp())
    run, source = kit.fresh()
    work, listed = run.parent / "peers", units.catalogue(run.parent)
    plan, _ = kit.quiet(peerset.prepare, run, source, work, listed,
                        download=lambda url, dest: shutil.copyfile(kit.demo() / "peer-source.pdf", dest))
    for paper in plan["papers"]:
        kit.quiet(trial_demo.prepare, work / paper["id"] / "fixed", peer=True, columns=True, label=paper["title"])
    kit.quiet(peerset.read_all, run, source, work, units.Readers("peers", peer=True))
    peerset.remember(run, work, listed)
    kit.quiet(tryout.execute, run, source, units.Readings("try", up=True))
    data = kit.quiet(trial.assemble, run, source, **peerset.recall(run))
    trial.write_report(data, out / "with.html")
    flat = kit.fresh()
    engine = units.Readings("try")
    kit.quiet(tryout.execute, *flat, engine)
    kit.quiet(tryout.follow, *flat, engine)
    trial.write_report(kit.quiet(trial.assemble, *flat), out / "flat.html")
    a, _, c = [int(r["id"][1:]) - 1 for r in data["advice"] if r["edit"]]
    mixed, engine = kit.fresh(), units.Readings("try", levels={a: ["full"] * 3, c: ["none"] * 3})
    kit.quiet(tryout.execute, *mixed, engine)
    kit.quiet(tryout.follow, *mixed, engine)
    trial.write_report(kit.quiet(trial.assemble, *mixed), out / "mixed.html")
    low = kit.fresh(engine=units.Readings("original", got=9))
    trial.write_report(kit.quiet(trial.assemble, *low), out / "low.html")
    three = kit.fresh(engine=units.Readings("original", got=9.5))
    trial.write_report(kit.quiet(trial.assemble, *three), out / "three.html")
    other = kit.fresh(engine=units.Readings("other", got=7.5, peer=True), paper=dict(peer=True, columns=True))
    trial.write_report(kit.quiet(trial.assemble, run, source, references=[other[0]], peer_sources=[other[1]]), out / "lowpeer.html")
    kit.quiet(trial_demo.prepare, low[0].parent / "source-2", revised=True)
    kit.quiet(trial.execute, low[0].parent / "source-2", low[0].parent / "second", units.Readings("second", got=6, revised=True),
              previous=low[0], previous_source=low[1], extras=())
    trial.write_report(kit.quiet(trial.assemble, low[0].parent / "second", low[0].parent / "source-2", previous_source=low[1]),
                       out / "lowreread.html")
    back = kit.fresh(engine=units.Readings("original", backwards=True))
    trial.write_report(kit.quiet(trial.assemble, *back), out / "reversed.html")
    righted, engine = kit.fresh(engine=units.Readings("original", backwards=True)), units.Readings("try")
    kit.quiet(tryout.execute, *righted, engine)
    kit.quiet(tryout.follow, *righted, engine)
    trial.write_report(kit.quiet(trial.assemble, *righted), out / "righted.html")
    shutil.copyfile(kit.demo() / "no-peer.html", out / "without.html")
    shutil.copyfile(kit.demo() / "full.html", out / "full.html")
    STATE.update(data=data, run=run, source=source, full=kit.payload(out / "full.html"),
                 without=kit.payload(out / "without.html"), page=None)
    chrome = os.environ.get("CHROME_BIN") or (MAC if Path(MAC).exists() else None)
    node = shutil.which("node")
    if chrome and node:
        done = subprocess.run([node, str(Path(__file__).with_name("design-contract.cjs")), str(out)],
                              capture_output=True, text=True, timeout=240, env=dict(os.environ, CHROME_BIN=chrome))
        if done.returncode == 0:
            STATE["page"] = json.loads(done.stdout)


class ApprovedDesigns(unittest.TestCase):
    def page(self, *names):
        """The rendered page shows the design. Skipped, after the data checks, when there is no browser."""
        if STATE["page"] is None:
            self.skipTest("no Chrome or node: only the report data was checked")
        for name in names:
            self.assertEqual(STATE["page"][name], [], name)

    def test_01_both_papers_show_their_full_title_with_a_small_tag_and_short_names_elsewhere(self):
        self.assertEqual(trial.short_name("Potemkin: Adversarial Environmental Injection for Agents"), "Potemkin")
        long = trial.short_name("A very long title without any colon that keeps going on and on")
        self.assertTrue(long.endswith("…") and len(long) <= 31 and not long[:-1].endswith(" "))
        self.assertIn(long[:-1] + " ", "A very long title without any colon that keeps going on and on")
        self.assertEqual(trial.short_name("Short title"), "Short title")
        self.assertEqual(STATE["data"]["own"]["title"], "Synthetic timing study")
        self.page("both papers carry their full title and a small tag", "band words are not squeezed on a phone")

    def test_02_comparison_is_offered_after_the_report_and_uses_the_highest_of_three_similar_accepted_papers(self):
        data = STATE["data"]
        read = [p for p in data["peers"] if p.get("paper")]
        self.assertEqual(len(read), 3)
        best = max(read, key=lambda p: (p["paper"]["score"]["raw"], p["similarity"]))
        self.assertEqual(data["focus"], best["id"])
        self.assertEqual(STATE["without"]["peers"], [])
        skill = (kit.SKILL / "SKILL.md").read_text()
        told, asked = skill.index("## 5. Tell the author what you found"), skill.index("## 6. Offer the comparison")
        self.assertLess(told, asked)
        self.assertNotIn("\n## ", skill[told + 5:asked], "the question is the step right after telling the author")
        step = skill[asked:skill.index("\n## ", asked + 5)]
        for needed in ("三篇", "three more papers", "34", "85", "only once", "do not ask again", "Never start this unasked",
                       "check every crop", "There is no way to skip this check"):
            self.assertIn(needed, step)
        guide = (kit.SKILL / "references/guide.md").read_text()
        self.assertIn("Your title, abstract and venue are matched on your computer and never sent", guide)
        self.page("without a comparison the report offers one in a line to copy",
                  "the report opens on the highest of the three and says how many were scored")

    def test_03_highlights_cover_every_part_that_was_read_with_a_counter(self):
        unit = next(u for u in STATE["data"]["own"]["units"] if u["id"] == "A5")
        self.assertEqual(unit["spots"], ["Abstract", "Conclusion"])
        self.assertEqual(STATE["data"]["own"]["searched"], "skim")
        self.assertEqual(STATE["full"]["own"]["searched"], "full")
        self.page("highlights outside the abstract have a counter", "the key to the two marks in English")

    def test_04_comparison_page_shows_the_same_chart_for_both_papers_side_by_side(self):
        self.assertNotIn("wings", kit.asset("charts.js") + kit.asset("views.js"))
        self.page("comparison shows two single-paper charts side by side", "comparison charts stack on a narrow screen")

    def test_05_reread_page_is_never_blank_and_a_trial_shows_before_and_after_only_when_the_score_went_up(self):
        data = STATE["data"]
        self.assertTrue(0 < len(data["advice"]) <= 3)
        gains = [a["gain"] for a in data["advice"]]
        self.assertEqual(gains, sorted(gains, reverse=True))
        for a in data["advice"]:
            self.assertTrue(a["edit"]["text"] and a["edit"]["original"] and a["edit"]["section"])
            self.assertAlmostEqual(a["to"]["raw"] - data["own"]["score"]["raw"], a["gain"])
        self.assertTrue(data["tryout"]["applied"])
        self.assertGreater(data["tryout"]["score"]["mark"], data["own"]["score"]["mark"])
        self.assertTrue(STATE["without"]["advice"])
        self.page("the reread page offers up to three wordings and promises no score", "the reread page is never blank",
                  "a trial that did not raise the score shows no numbers", "the same page in English", "after a trial each edited contribution says what happened to it",
                  "a contribution that is no longer reversed says so without contradicting itself", "the same in English",
                  "a suggestion does not repeat the sentence above it")

    def test_16_a_score_below_three_is_shown_as_a_band_not_a_number(self):
        self.page("below three the overview shows the band", "the number stays under how this is scored",
                  "at three the number is shown as before", "a low comparison paper is shown as a band",
                  "a reread below three shows both numbers")

    def test_15_a_reversed_reading_is_called_reversed_everywhere(self):
        self.page("a reversed reading is called reversed, not missing", "a reversed reading in English")

    def test_06_english_top_bar_fits_and_a_full_read_reports_progress_between_milestones(self):
        folder = Path(tempfile.mkdtemp())
        kit.quiet(trial_demo.prepare, folder / "source")
        printed = io.StringIO()
        with redirect_stdout(printed):
            trial.execute(folder / "source", folder / "run", trial_demo.TestDouble("full", extras=True), full=True)
        lines = [x for x in printed.getvalue().splitlines() if x.startswith("ReadBack")]
        self.assertGreaterEqual(len([x for x in lines if re.match(r"ReadBack \[\d/4\]", x)]), 3)
        self.assertGreaterEqual(len([x for x in lines if x.startswith("ReadBack … ")]), 8)
        self.page(*[f"the English top bar fits at {w}" for w in (901, 1000, 1077, 1181, 1227)])

    def test_07_the_share_of_reference_papers_is_shown_beside_every_score(self):
        data = STATE["data"]
        self.assertEqual(data["own"]["beats"], standing.beats(data["own"]["score"]))
        self.assertTrue(all(isinstance(p["paper"]["beats"], int) for p in data["peers"] if p.get("paper")))
        self.assertIsInstance(data["tryout"]["beats"], int)
        self.assertEqual(data["ref"], [])
        first = trial.digest_lines(data)[0]
        self.assertRegex(first, r"^ReadBack Score: \d\.\d / 10 · (Higher than \d+% of reference papers|超过 \d+% 的参考论文)$")
        self.assertNotIn("ICLR", first)
        self.assertIn("Higher than 28% of reference papers", (kit.SKILL / "SKILL.md").read_text())
        self.assertIn("beatsLine", kit.asset("map.js"), "the exported image carries the line")
        self.page("the share of reference papers is shown wherever a score is")

    def test_08_structure_map_shows_parallel_points_link_questions_and_where_the_thread_is_lost(self):
        own = STATE["data"]["own"]
        self.assertTrue(own["branched"])
        self.assertTrue([row for row in own["map"] if isinstance(row, list) and len(row) > 1], "a parallel group")
        flat = [n for row in own["map"] for n in (row if isinstance(row, list) else [row])]
        self.assertTrue(all(n["e"] and n["e"]["zh"] and n["e"]["en"] for n in flat[1:]), "a question on each link")
        self.page("the structure map draws parallel points side by side with a question on each link")

    def test_09_each_paper_gets_one_concrete_observation_of_what_is_easy_and_hard(self):
        own = STATE["data"]["own"]
        for side in (own["good"], own["hard"]):
            self.assertTrue(side[0]["zh"] and side[0]["en"] and side[1])
        self.page("each paper gets one concrete observation of what is easy and what is hard")

    def test_10_a_conclusion_stands_above_the_five_questions_and_figures_only_bars(self):
        self.assertIn("function verdict2(", kit.asset("views.js"))
        self.assertTrue(STATE["full"]["own"]["story"] and STATE["full"]["own"]["modes"])
        self.page("a conclusion stands above the two extra checks")

    def test_11_similar_findings_papers_are_listed_and_never_read_or_chosen(self):
        data = STATE["data"]
        listed = [p for p in data["peers"] if p.get("listed")]
        self.assertEqual(len(listed), 3)
        self.assertFalse([p for p in listed if p.get("paper")])
        self.assertNotIn(data["focus"], [p["id"] for p in listed])
        self.assertNotIn(data["own"]["title"], [p["title"] for p in data["peers"]])
        self.page("similar Findings papers are listed and not analysed")

    def test_13_availability_statements_are_shown_and_not_scored(self):
        record = trial.load(STATE["run"], STATE["source"])
        rows = record["paper"]["units"]
        before = trial_score.layered(rows, rule="score-v4")[1]
        next(u for u in rows if u["id"] == "A6")["text"] = "The code is publicly available."
        shown, score = trial_score.layered(rows, rule="score-v4")[:2]
        marked = next(u for u in shown if u["id"] == "A6")
        self.assertEqual(marked["role"], "access")
        self.assertEqual(score["of"], before["of"] - 3)
        self.assertEqual(trial_score.layered(rows, rule="score-v3")[1]["of"], before["of"])
        for name in ("map.js", "product.js"):
            self.assertIn("公开声明", kit.asset(name))
        self.assertIn("Availability · not scored", kit.asset("map.js"))
        self.page("the comparison paper is labelled as the published version", "the published-version label in English")

    def test_14_the_page_opens_without_errors_and_avoids_internal_words(self):
        text = "".join(kit.asset(n) for n in ("base.js", "views.js", "product.js", "map.js", "charts.js", "main.js"))
        shown = " ".join(a or b for a, b in re.findall(r't\((?:"[^"]*"|`[^`]*`),\s*(?:"([^"]*)"|`([^`]*)`)\)', text))
        self.assertGreater(len(shown), 2000)
        for word in ("sidecar", "fingerprint", "does not predict acceptance"):
            self.assertNotIn(word, shown.lower())
        self.page("no page errors")


if __name__ == "__main__":
    unittest.main()
