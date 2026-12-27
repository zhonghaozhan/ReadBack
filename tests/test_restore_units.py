"""Unit tests for the code added with the restored designs."""
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_kit as kit
import trial_demo
from rb3 import access, advice, annotate, extras, highlights, nextstep, peers, peerset, standing, trial, trial_score, tryout
from rb3.engine import ReaderError
from rb3.pipeline import read, write

ACCESS_ONLY = [
    "The authors make their code available.",
    "MCP-Flow is publicly available.",
    "The CLARC dataset is publicly available.",
    "The authors make the ENGNNs code publicly available.",
    "The authors have made Molar's source code available.",
    "The study makes its code available.",
    "The authors make their data and code publicly available.",
    "The ECHO code is publicly available.",
    "The authors provide AlignMark code and demos.",
    "The GTO code and draft models are publicly available.",
    "The FreqAlign implementation is publicly available.",
    "The authors make the code available.",
    "The paper provides a link to its code.",
    "The authors have made their code available.",
    "The CounterTwin code is publicly available.",
    "BusMA code is publicly available anonymously.",
    "The JudgeAgent source code is publicly available.",
    "The authors publicly release their implementation and data.",
]
SCORED = [
    "The authors release STOCKBENCH as an open-source resource.",
    "MixtureKit is an open-source framework for training mixtures of experts.",
    "The authors release Aryabhata as a foundation model.",
    "The authors release the MicroCoder-Evaluator evaluation framework.",
    "The authors introduce a benchmark of 500 tasks and release it.",
    "The code shows that the method scales to long inputs.",
    "We find lower response latency in laboratory sensors.",
    "",
]


class Access(unittest.TestCase):
    def test_sentences_that_only_say_something_can_be_obtained_are_marked(self):
        for text in ACCESS_ONLY:
            self.assertTrue(access.access_only(text), text)

    def test_sentences_that_say_what_was_built_stay_scored(self):
        for text in SCORED:
            self.assertFalse(access.access_only(text), text)

    def units(self):
        run, source = kit.demo() / "original-run", kit.demo() / "original-source"
        return trial.load(run, source)["paper"]["units"]

    def test_marked_unit_leaves_the_score_under_the_new_rule_only(self):
        units = self.units()
        before = trial_score.layered(units, rule="score-v4")[1]
        next(u for u in units if u["id"] == "A5")["text"] = "The code is publicly available."
        old = trial_score.layered(units, rule="score-v3")
        new = trial_score.layered(units, rule="score-v4")
        self.assertEqual(old[1]["of"], before["of"])
        self.assertEqual(new[1]["of"], before["of"] - 3)
        self.assertEqual([u["role"] for u in new[0]].count("access"), 1)
        self.assertNotIn("access", [u["role"] for u in old[0]])
        self.assertEqual((old[1]["rule"], new[1]["rule"]), ("score-v3", "score-v4"))

    def test_when_every_contribution_would_be_marked_all_stay_scored(self):
        units = self.units()
        for u in units:
            u["text"] = "The code is publicly available."
        self.assertEqual(access.mark(units), set())
        self.assertNotIn("access", [u["role"] for u in trial_score.layered(units, rule="score-v4")[0]])


class Standing(unittest.TestCase):
    def test_share_of_reference_papers_strictly_below(self):
        v3 = lambda raw: standing.beats(dict(raw=raw, rule="score-v3"))
        self.assertEqual((v3(17 / 3), v3(85 / 18), v3(23 / 3)), (28, 14, 64))
        self.assertEqual(standing.beats(dict(raw=17 / 3, rule="score-v4")), 25)
        self.assertIsNone(standing.beats(None))

    def test_a_score_equal_to_a_reference_value_is_not_above_it(self):
        values = standing._values("score-v3")
        below = sum(v < values[40] - standing.TOLERANCE for v in values)
        self.assertEqual(standing.beats(dict(raw=values[40], rule="score-v3")), int(100 * below / len(values) + .5))

    def test_wording(self):
        self.assertEqual(standing.line(28, "zh"), "超过 28% 的参考论文")
        self.assertEqual(standing.line(28), "Higher than 28% of reference papers")
        self.assertEqual(standing.line(0, "zh"), "处在参考论文的最低一档")
        self.assertEqual(standing.line(0), "Among the lowest of the reference papers")
        self.assertEqual(standing.line(None), "")

    def test_lists_are_anonymous_sorted_numbers_outside_the_fingerprint(self):
        for rule, name in standing.FILES.items():
            values = json.loads((kit.SKILL / "scripts/rb3" / name).read_text())
            self.assertEqual(len(values), trial_score.REFERENCES[rule]["n"])
            self.assertEqual(values, sorted(values))
            self.assertTrue(all(type(v) is float for v in values))
        self.assertNotIn("raw", json.dumps(trial_score.REFERENCES))


class Rules(unittest.TestCase):
    def test_an_old_run_keeps_its_rule_and_a_recount_makes_a_new_run(self):
        run, source = kit.fresh(rule="score-v3")
        record = trial.load(run, source)
        self.assertEqual(trial.rule_of(record), "score-v3")
        data = kit.quiet(trial.assemble, run, source)
        self.assertEqual((data["meta"]["score"], data["refInfo"]["version"]), ("score-v3", "score-v3-iclr200-r2"))
        self.assertEqual((data["quart"], data["median"]), ([50 / 9, 25 / 3], 7.0))
        seal = (run / "trial-seal.json").read_bytes()
        old, new = kit.quiet(trial.rescore, run, source, run.parent / "recount")
        self.assertEqual((run / "trial-seal.json").read_bytes(), seal)
        self.assertEqual(trial.rule_of(new), "score-v4")
        self.assertEqual(old["observations"], new["observations"])
        again = kit.quiet(trial.assemble, run.parent / "recount", source)
        self.assertEqual(again["refInfo"]["version"], "score-v4-iclr200-r1")
        self.assertEqual(again["own"]["score"]["raw"], data["own"]["score"]["raw"])
        self.assertTrue(again["advice"], "saved suggestions travel with the recount")
        with self.assertRaises(ValueError):
            trial.rescore(run.parent / "recount", source, run.parent / "twice")

    def test_new_reads_use_the_new_rule_and_its_own_reference(self):
        data = kit.quiet(trial.assemble, kit.demo() / "original-run", kit.demo() / "original-source")
        self.assertEqual(data["meta"]["score"], "score-v4")
        self.assertEqual((data["quart"], data["median"]), ([235 / 42, 25 / 3], 85 / 12))

    def test_band_boundaries_follow_the_reference_of_the_rule(self):
        def paper(full, part, total):
            levels = ["full"] * full + ["part"] * part + ["none"] * (total - full - part)
            return [dict(id=f"A{i // 3 + 1}", role="contribution", up=None, base=None, text="We find an effect.",
                         reads=[dict(level=x, q="", why=trial_demo.bi("test")) for x in levels[i:i + 3]]) for i in range(0, total, 3)]
        band = lambda rule, *shape: trial_score.layered(paper(*shape), rule=rule)[1]["band"]
        # exactly on a quartile belongs to the middle band
        self.assertEqual([band("score-v3", *x) for x in ((10, 0, 18), (9, 1, 18), (25, 0, 30), (25, 1, 30))], [1, 0, 1, 2])
        self.assertEqual([band("score-v4", *x) for x in ((23, 1, 42), (23, 0, 42), (10, 0, 18), (25, 0, 30), (25, 1, 30))], [1, 0, 0, 1, 2])

    def test_papers_under_different_rules_are_not_compared(self):
        run, source = kit.fresh(rule="score-v3")
        with self.assertRaises(ValueError):
            kit.quiet(trial.assemble, kit.demo() / "original-run", kit.demo() / "original-source",
                      references=[run], peer_sources=[source])


class Sidecars(unittest.TestCase):
    def test_missing_stale_or_changed_answers_leave_the_feature_out(self):
        run, source = kit.fresh()
        whole = kit.quiet(trial.assemble, run, source)
        self.assertEqual(whole["own"]["searched"], "skim")
        self.assertTrue(whole["advice"])
        score = whole["own"]["score"]
        for damage in ("stale", "changed", "missing"):
            for name in annotate.NAMES:
                seal, saved = run / extras.FOLDER / f"{name}.seal.json", run / extras.FOLDER / f"{name}.observation.json"
                if damage == "stale":
                    write_over(seal, dict(read(seal), trial="0" * 64))
                elif damage == "changed":
                    extras.bind(run, name)
                    raw = read(saved)
                    raw["answer"] = dict(raw["answer"], extra=1)
                    write_over(saved, raw)
                else:
                    saved.unlink()
            data = kit.quiet(trial.assemble, run, source)
            self.assertIsNone(data["own"]["searched"], damage)
            self.assertEqual([a["edit"] for a in data["advice"]], [None] * len(data["advice"]), damage)
            self.assertFalse(data["own"]["branched"], damage)
            self.assertEqual(data["own"]["score"], score, damage)

    def test_answers_can_be_added_to_a_finished_run_without_a_new_read(self):
        folder = Path(tempfile.mkdtemp())
        kit.quiet(trial_demo.prepare, folder / "source")
        kit.quiet(trial.execute, folder / "source", folder / "run", trial_demo.TestDouble("plain"), extras=())
        record = trial.load(folder / "run", folder / "source")
        seal = (folder / "run/trial-seal.json").read_bytes()
        self.assertEqual(set(annotate.missing(folder / "run", folder / "source", record)), set(annotate.NAMES))
        engine = trial_demo.TestDouble("later", extras=True)
        kit.quiet(annotate.run, folder / "run", folder / "source", engine)
        self.assertEqual(len(engine.calls), 2)
        self.assertEqual((folder / "run/trial-seal.json").read_bytes(), seal)
        self.assertEqual(annotate.missing(folder / "run", folder / "source", record), [])

    def test_a_skim_run_never_sends_page_text_for_highlights(self):
        from rb3 import page_index
        source = kit.demo() / "full-source"
        doc = trial.pipeline.load_input(source)[0]
        index = page_index.load(source, doc)
        self.assertTrue(index)
        self.assertEqual(highlights.scope(doc, False, index), "skim")
        sections = lambda full: {b["section"] for b in highlights.blocks(doc, full, index).values()}
        self.assertFalse([s for s in sections(False) if s.startswith("Page ")])
        self.assertTrue([s for s in sections(True) if s.startswith("Page ")])


class Highlights(unittest.TestCase):
    def setUp(self):
        from rb3 import page_index
        self.source = kit.demo() / "full-source"
        self.doc = trial.pipeline.load_input(self.source)[0]
        self.index = page_index.load(self.source, self.doc)
        self.units = trial.load(kit.demo() / "full-run", self.source)["structure"]["units"]
        self.rows = highlights.blocks(self.doc, True, self.index)
        self.caption = next(k for k, v in self.rows.items() if v["section"] == "F1")

    def place(self, *hits):
        return highlights.place(self.doc, self.units, self.index, list(hits), self.rows)

    def test_a_real_passage_is_kept_without_asking_whether_its_subject_matches(self):
        quote = "Figure 1: Synthetic before and after measurements."
        found = self.place(dict(id="A3", source=self.caption, quote=quote))["A3"]
        self.assertEqual([(p["page"], p["section"], p["quote"]) for p in found], [(2, "F1", quote)])

    def test_made_up_text_unknown_ids_and_repeats_are_dropped(self):
        quote = "Figure 1: Synthetic before and after measurements."
        good = dict(id="A3", source=self.caption, quote=quote)
        found = self.place(good, dict(good), dict(good, quote="Figure 1: Synthetic before and after results."),
                           dict(good, id="A99"), dict(good, source="S99"), dict(good, quote="Figure 1"),
                           dict(good, quote=quote[:20] + " … " + quote[-12:]), "x", dict(id="A3", source=self.caption))
        self.assertEqual({k: len(v) for k, v in found.items() if v}, {"A3": 1})

    def test_a_heading_set_apart_from_its_sentence_still_marks_the_sentence(self):
        quote, real = "Figure 1: Synthetic before and after measurements.", self.index

        class Apart:
            """A page where the first word stands on its own, like a section heading."""
            def locate(self, text, pages):
                return [] if text.startswith("Figure") else real.locate(quote, pages) if quote.endswith(text) else []
        found = highlights.place(self.doc, self.units, Apart(), [dict(id="A3", source=self.caption, quote=quote)], self.rows)["A3"]
        self.assertEqual([(p["page"], p["quote"]) for p in found], [(2, "1: Synthetic before and after measurements.")])

    def test_an_answer_saved_under_the_first_request_still_opens(self):
        from rb3 import locations
        folder = Path(tempfile.mkdtemp())
        kit.quiet(trial_demo.prepare, folder / "source", again=True)

        class First(trial_demo.TestDouble):
            def call(self, prompt, images, schema):
                if schema == locations.SCHEMA:
                    packet = json.loads(prompt.split("\nINPUT DATA\n", 1)[1])
                    where = next(k for k, v in packet["TEXT_AND_CAPTIONS"].items() if trial_demo.AGAIN in v["text"])
                    return f"old-{next(self.n)}", {"hits": [dict(id="A5", source=where, quote=trial_demo.AGAIN,
                                                               subject="nothing that matches", claim_subject="nor this")]}
                return super().call(prompt, images, schema)
        old = highlights.VERSIONS["highlights-1"]
        with unittest.mock.patch.object(highlights, "PROMPT", old[0]), unittest.mock.patch.object(highlights, "SCHEMA", old[1]), \
                unittest.mock.patch.dict(highlights.VERSIONS, {"highlights-3": old}), \
                unittest.mock.patch.object(highlights, "SCHEMA3", old[1]):
            kit.quiet(trial.execute, folder / "source", folder / "run", First("old", extras=True))
        record = trial.load(folder / "run", folder / "source")
        data = kit.quiet(trial.assemble, folder / "run", folder / "source")
        self.assertEqual(next(u for u in data["own"]["units"] if u["id"] == "A5")["spots"], ["Abstract", "Conclusion"])
        self.assertEqual(annotate.missing(folder / "run", folder / "source", record, ("highlights",)), ["highlights"])
        self.assertEqual(annotate.missing(folder / "run", folder / "source", record, ("highlights",), current=False), [])

    def test_the_request_asks_for_every_kind_of_passage_and_names_no_paper(self):
        for word in ("states", "supports", "defines", "result", "conclusion", "contribution list", "heading", "caption",
                     "word for word", "no target number"):
            self.assertIn(word, highlights.PROMPT3)
        for word in ("Potemkin", "POTEMKIN", "robustness", "at most", "no more than"):
            self.assertNotIn(word, highlights.PROMPT3)
        self.assertNotIn("subject", json.dumps(highlights.SCHEMA3))
        self.assertEqual(highlights.CURRENT, "highlights-3")
        self.assertEqual(list(highlights.VERSIONS), ["highlights-3", "highlights-2", "highlights-1"])

    def test_a_passage_that_states_is_counted_and_one_that_supports_is_only_marked_lightly(self):
        quote = "Figure 1: Synthetic before and after measurements."
        where = next(k for k, v in self.rows.items() if v["section"] == "Conclusion")
        detail = " ".join(self.rows[where]["text"].split()[:8])
        both = [dict(id="A3", source=self.caption, quote=quote, kind="supports"), dict(id="A3", source=self.caption, quote=quote, kind="states"),
                dict(id="A3", source=where, quote=detail, kind="supports"), dict(id="A3", source=where, quote=detail, kind="other")]
        found = self.place(*both)["A3"]
        self.assertEqual(sorted((p["quote"], p["kind"]) for p in found), sorted([(quote, "states"), (detail, "supports")]))
        unit = dict(hits={}, spots=[], loc="unconfirmed")
        highlights.merge(unit, found)
        self.assertEqual(unit["spots"], ["F1"])
        self.assertEqual(sum(len(v) for v in unit["hits"].values()), 1)
        self.assertEqual(sum(len(v) for v in unit["more"].values()), 1)
        # an answer saved before the two levels has no kinds: everything is one level
        old = self.place(dict(id="A3", source=self.caption, quote=quote), dict(id="A3", source=where, quote=detail))["A3"]
        unit = dict(hits={}, spots=[], loc="unconfirmed")
        highlights.merge(unit, old)
        self.assertEqual((len(unit["spots"]), "more" in unit), (2, False))

    def test_the_report_carries_the_lighter_places_apart_from_the_counted_ones(self):
        run, source = kit.fresh()
        unit = next(u for u in kit.quiet(trial.assemble, run, source)["own"]["units"] if u["id"] == "A5")
        self.assertEqual(unit["spots"], ["Abstract", "Conclusion"])
        self.assertEqual(sum(len(v) for v in unit["more"].values()), 1)


class LowScores(unittest.TestCase):
    def data(self, got, **kw):
        run, source = kit.fresh(engine=Readings("original", got=got))
        return run, source, kit.quiet(trial.assemble, run, source, **kw)

    def test_below_three_the_printed_line_gives_the_band_and_three_gives_the_number(self):
        run, source, low = self.data(9)
        self.assertEqual(low["own"]["score"]["mark"], 2.5)
        first = trial.digest_lines(low)[0]
        self.assertTrue(first.startswith("ReadBack Score: lower range."), first)
        self.assertNotIn("%", first)
        self.assertNotIn("lowest", first)
        self.assertIn("Only if the author asks: 2.5 / 10", first)
        self.assertEqual(low["own"]["score"]["mark"], 2.5, "the saved data keeps the number")
        run, source, three = self.data(9.5)
        self.assertEqual(three["own"]["score"]["mark"], 3.0)
        self.assertRegex(trial.digest_lines(three)[0], r"^ReadBack Score: 3\.0 / 10 · Higher than \d+% of reference papers$")

    def test_a_reread_shows_both_numbers_even_below_three(self):
        run, source, _ = self.data(9)
        folder = run.parent
        kit.quiet(trial_demo.prepare, folder / "source-2", revised=True)
        kit.quiet(trial.execute, folder / "source-2", folder / "second", Readings("second", got=6, revised=True),
                  previous=run, previous_source=source, extras=())
        data = kit.quiet(trial.assemble, folder / "second", folder / "source-2", previous_source=source)
        self.assertRegex(trial.digest_lines(data)[0], r"^ReadBack Score: 2\.5 -> 1\.5 / 10 · ")

    def test_the_highest_of_three_is_still_chosen_by_the_unrounded_score(self):
        low = [dict(id="a", similarity=.9, paper=dict(score=dict(raw=4.8, mark=2.5))),
               dict(id="b", similarity=.1, paper=dict(score=dict(raw=5.2, mark=2.5)))]
        self.assertEqual(trial.choose_peer(low)["id"], "b")


class Reversed(unittest.TestCase):
    def test_the_printed_lines_say_when_a_reading_got_a_point_backwards(self):
        run, source = kit.fresh(engine=Readings("original", backwards=True))
        lines = trial.digest_lines(kit.quiet(trial.assemble, run, source))
        self.assertTrue(lines[2].endswith("[1 of 3 readings got it backwards]"), lines[2])
        self.assertFalse([x for x in lines[3:] if "backwards" in x])


def write_over(path, value):
    path.unlink()
    write(path, value)


class Tryout(unittest.TestCase):
    def test_trial_uses_seven_calls_the_same_list_and_leaves_the_run_alone(self):
        run, source = kit.fresh()
        seal, pdf = (run / "trial-seal.json").read_bytes(), source.with_suffix(".pdf").read_bytes()
        record = trial.load(run, source)
        engine = trial_demo.TestDouble("try", extras=True)
        out = kit.quiet(tryout.execute, run, source, engine)
        self.assertEqual(len(engine.calls), 7)
        self.assertEqual([u["id"] for u in out["result"]["units"]], [u["id"] for u in record["structure"]["units"]])
        self.assertEqual(((run / "trial-seal.json").read_bytes(), source.with_suffix(".pdf").read_bytes()), (seal, pdf))
        data = kit.quiet(trial.assemble, run, source)
        self.assertTrue(data["tryout"]["applied"])
        self.assertEqual(data["own"]["score"], kit.quiet(trial.assemble, kit.demo() / "original-run", kit.demo() / "original-source")["own"]["score"])
        with self.assertRaises(ValueError):
            kit.quiet(tryout.execute, run, source, trial_demo.TestDouble("again", extras=True))
        (run / tryout.FOLDER / "tryout.seal.json").write_text('{"sha256":"0"}')
        self.assertIsNone(kit.quiet(trial.assemble, run, source)["tryout"])

    def test_a_trial_shows_its_scores_only_when_the_shown_score_went_up(self):
        for kind, shown in (("up", True), ("same", False), ("down", False)):
            run, source = kit.fresh()
            out = kit.quiet(tryout.execute, run, source, Readings("try", **({} if kind == "same" else {kind: True})))
            sealed = (run / tryout.FOLDER / "tryout.json").read_bytes()
            data = kit.quiet(trial.assemble, run, source)
            tried, own = data["tryout"], data["own"]["score"]
            if shown:
                self.assertGreater(tried["score"]["mark"], own["mark"])
                self.assertIsInstance(tried["beats"], int)
            else:
                self.assertEqual(set(tried), {"id", "gain", "applied", "outcome"}, kind)
                self.assertNotIn("score", json.dumps(tried["outcome"]))
                self.assertIs(tried["gain"], False)
                self.assertEqual(len(tried["applied"]), 3)
            # the saved run keeps the full result either way
            self.assertEqual((run / tryout.FOLDER / "tryout.json").read_bytes(), sealed)
            self.assertIn("score", tryout.load(run, source, trial.load(run, source)))
            self.assertEqual(trial.digest_lines(data)[0], "ReadBack Score: 5.0 / 10 · Higher than 38% of reference papers")

    def tried(self, engine, follow=True):
        """A first read, then a try with these readers. Returns the page data and the run."""
        run, source = kit.fresh()
        kit.quiet(tryout.execute, run, source, engine)
        added = kit.quiet(tryout.follow, run, source, engine) if follow else None
        return kit.quiet(trial.assemble, run, source), run, source, added

    def edited(self):
        """Where the three edited contributions sit in the readers' list."""
        run, source = kit.demo() / "original-run", kit.demo() / "original-source"
        return [int(r["id"][1:]) - 1 for r in kit.quiet(trial.assemble, run, source)["advice"] if r["edit"]]

    def test_each_edited_contribution_is_clearer_unchanged_or_less_clear(self):
        a, b, c = self.edited()
        engine = Readings("try", levels={a: ["full"] * 3, c: ["none"] * 3})
        data, run, source, added = self.tried(engine)
        rows = {int(r["id"][1:]) - 1: r for r in data["tryout"]["outcome"]}
        self.assertEqual([rows[k]["state"] for k in (a, b, c)], ["clearer", "same", "less"])
        self.assertTrue(added)
        self.assertEqual([name for name, *_ in engine.calls].count("next-step"), 1, "one extra call")
        self.assertEqual(len(engine.calls), 8)
        # only the unchanged one was asked about, and only it carries the extra parts
        asked = next(packet for name, packet, _ in engine.calls if name == "next-step")
        self.assertEqual([r["id"] for r in asked["ITEMS"]], [rows[b]["id"]])
        self.assertEqual(set(rows[a]), {"id", "state"})
        self.assertEqual(set(rows[c]), {"id", "state"})
        same = rows[b]
        record = trial.load(run, source)
        after = tryout.load(run, source, record)
        self.assertIn(same["said"]["quote"], " ".join(after["summaries"][same["said"]["reader"] - 1].split()))
        doc = pipeline_input(source)
        self.assertIn(same["passage"]["quote"], " ".join(advice._material(doc, False)[0][same["passage"]["source"]]["text"].split()))
        self.assertTrue(same["cause"]["en"].startswith("Possibly because") and same["cause"]["zh"].startswith("可能是因为"))
        self.assertTrue(same["next"]["zh"] and same["next"]["en"])
        # nothing of it enters the score or the sealed run
        self.assertEqual(data["own"]["score"], kit.quiet(trial.assemble, kit.demo() / "original-run", kit.demo() / "original-source")["own"]["score"])
        self.assertFalse(kit.quiet(tryout.follow, run, source, engine), "asked once only")

    def test_a_contribution_that_is_no_longer_reversed_is_marked_so(self):
        run, source = kit.fresh(engine=Readings("original", backwards=True))
        engine = Readings("try")
        kit.quiet(tryout.execute, run, source, engine)
        rows = kit.quiet(trial.assemble, run, source)["tryout"]["outcome"]
        self.assertEqual([r["id"] for r in rows if r.get("righted")], ["A6"])
        self.assertTrue(all(r["state"] == "same" for r in rows))

    def test_an_invented_quote_is_left_out_and_the_rest_is_shown(self):
        class Inventing(Readings):
            def call(self, prompt, images, schema):
                context, answer = super().call(prompt, images, schema)
                if schema == nextstep.SCHEMA:
                    for item in answer["items"]:
                        item["said"] = "Readers say the sensors were tested in orbit."
                        item["passage"] = "We conclude that the sensors work in orbit as well."
                        item["cause"]["en"] = "Because the conclusion says so."
                return context, answer
        data, *_ = self.tried(Inventing("try"))
        for row in data["tryout"]["outcome"]:
            self.assertEqual(row["state"], "same")
            self.assertEqual(set(row), {"id", "state", "next"})

    def test_a_next_step_that_adds_a_number_is_dropped(self):
        class Promising(Readings):
            def call(self, prompt, images, schema):
                context, answer = super().call(prompt, images, schema)
                if schema == nextstep.SCHEMA:
                    for item in answer["items"]:
                        item["next"] = dict(zh="写明提高了 47%。", en="State that it improves by 47%.")
                return context, answer
        data, *_ = self.tried(Promising("try"))
        self.assertTrue(all("next" not in row and "said" in row for row in data["tryout"]["outcome"]))

    def test_the_extra_call_failing_leaves_the_result_without_it(self):
        class Failing(Readings):
            def call(self, prompt, images, schema):
                if schema == nextstep.SCHEMA:
                    raise ReaderError()
                return super().call(prompt, images, schema)
        data, run, source, added = self.tried(Failing("try"))
        self.assertFalse(added)
        self.assertEqual([set(r) for r in data["tryout"]["outcome"]], [{"id", "state"}] * 3)
        # a stored answer that was edited afterwards is ignored the same way
        data, run, source, added = self.tried(Readings("try"))
        self.assertTrue(added and "said" in data["tryout"]["outcome"][0])
        path = run / extras.FOLDER / "next-step.observation.json"
        saved = read(path)
        saved["answer"]["items"][0]["next"]["en"] = "Claim more."
        write_over(path, saved)
        again = kit.quiet(trial.assemble, run, source)
        self.assertEqual([set(r) for r in again["tryout"]["outcome"]], [{"id", "state"}] * 3)
        self.assertEqual(again["own"]["score"], data["own"]["score"])

    def test_a_trial_whose_score_went_up_shows_scores_and_each_result(self):
        a, b, c = self.edited()
        data, run, source, added = self.tried(Readings("try", levels={a: ["full"] * 3, b: ["full"] * 3}))
        tried = data["tryout"]
        self.assertGreater(tried["score"]["mark"], data["own"]["score"]["mark"])
        self.assertEqual(sorted(r["state"] for r in tried["outcome"]), ["clearer", "clearer", "same"])
        self.assertEqual(len(tried["units"]), len(data["own"]["units"]))

    def test_a_contribution_that_was_not_edited_and_got_worse_is_known_but_not_on_the_page(self):
        data, run, source, _ = self.tried(Readings("try", down=True))
        record = trial.load(run, source)
        after = tryout.load(run, source, record)
        worse = nextstep.others(record["paper"]["units"], after["units"], after["items"])
        self.assertTrue(worse)
        self.assertFalse(set(worse) & {r["id"] for r in data["tryout"]["outcome"]})
        self.assertNotIn("others", data["tryout"])

    def test_a_real_reread_that_goes_down_shows_both_scores(self):
        run, source = kit.fresh()
        folder = run.parent
        kit.quiet(trial_demo.prepare, folder / "source-2", revised=True)
        kit.quiet(trial.execute, folder / "source-2", folder / "second", Readings("second", down=True, revised=True),
                  previous=run, previous_source=source, extras=())
        data = kit.quiet(trial.assemble, folder / "second", folder / "source-2", previous_source=source)
        self.assertLess(data["replay"]["score"]["mark"], data["own"]["score"]["mark"])
        self.assertIsInstance(data["replay"]["beats"], int)
        first = trial.digest_lines(data)[0]
        self.assertRegex(first, r"^ReadBack Score: 5\.0 -> \d\.\d / 10 · Higher than 38% of reference papers -> ")
        self.assertIn(f'-> {data["replay"]["score"]["mark"]:.1f} / 10', first)

    def test_every_ceiling_comes_from_the_scoring_function(self):
        run, source = kit.demo() / "original-run", kit.demo() / "original-source"
        data = kit.quiet(trial.assemble, run, source)
        self.assertTrue(0 < len(data["advice"]) <= advice.LIMIT)
        gains = [a["gain"] for a in data["advice"]]
        self.assertEqual(gains, sorted(gains, reverse=True))
        for a in data["advice"]:
            self.assertAlmostEqual(a["to"]["raw"] - data["own"]["score"]["raw"], a["gain"])
            self.assertGreater(a["to"]["got"], data["own"]["score"]["got"])


def pipeline_input(source):
    from rb3 import pipeline
    return pipeline.load_input(source)[0]


class Readers(trial_demo.TestDouble):
    """One stand-in model shared by three papers read side by side."""
    def retelling(self, n):
        return super().retelling(n % 3)


class Readings(trial_demo.TestDouble):
    """Readers whose retellings are better, worse, or get one point backwards."""
    def __init__(self, prefix, *, up=False, down=False, backwards=False, got=None, levels=None, **kw):
        super().__init__(prefix, extras=True, **kw)
        if got is not None:
            # exactly `got` of 18 points: 9 shows as 2.5, 9.5 as 3.0
            whole, part = int(got // 3), got % 3
            rest = ["full"] * int(part) + (["part"] if part % 1 else [])
            self.counts = [["full"] * 3] * whole + [rest + ["none"] * (3 - len(rest))] + [["none"] * 3] * 8
            self.counts = [list(row) for row in self.counts[:8]]
        if backwards:
            # the third reader states the last contribution the wrong way round
            self.counts[5] = ["part", "part", "reversed"]
        if up:
            self.counts[4], self.counts[5] = ["full"] * 3, ["full"] * 3
        if down:
            self.counts[0], self.counts[1] = ["none"] * 3, ["none"] * 3
        for at, row in (levels or {}).items():
            self.counts[at] = list(row)

    def call(self, prompt, images, schema):
        context, answer = super().call(prompt, images, schema)
        if schema == trial.GRADE_SCHEMA:
            for check in answer["checks"]:
                if check["level"] == "reversed":
                    check["quote"] = "This is a synthetic laboratory study"
        return context, answer


def catalogue(folder):
    rows = [dict(id=f"acl26-long-{i}", title=f"Synthetic sensor timing study {i}",
                 abstract="We study missed short events in laboratory sensors with pulse-triggered sampling. " + extra,
                 status="Main", venue="ACL 2026")
            for i, extra in ((1, "We find lower response latency."), (2, "We measure a power tradeoff."), (3, "We release a circuit design."),)]
    rows.append(dict(id="acl26-long-9", title="Parsing verbs in treebanks", abstract="A treebank study of verb morphology.", status="Main", venue="ACL 2026"))
    rows += [dict(id=f"acl26-findings-{i}", title=f"Findings sensor timing note {i}",
                  abstract="We study missed short events in laboratory sensors with pulse-triggered sampling and lower response latency.",
                  status="Findings", venue="ACL 2026 Findings") for i in (1, 2, 3, 4)]
    rows.append(dict(id="acl26-findings-7", title="Synthetic timing study", abstract="We study missed short events in laboratory sensors.",
                     status="Findings", venue="ACL 2026 Findings"))
    path = Path(folder) / "list.json.gz"
    path.write_bytes(gzip.compress(json.dumps(rows).encode()))
    return path


class ComparisonSet(unittest.TestCase):
    def test_only_the_anthology_is_ever_asked_for_a_pdf(self):
        self.assertEqual(peerset.pdf_url("acl26-long-330"), "https://aclanthology.org/2026.acl-long.330.pdf")
        for bad in ("acl26-findings-240", "iclr26-1", "acl26-long-0"):
            with self.assertRaises(ValueError):
                peerset.pdf_url(bad)
        for url in ("http://aclanthology.org/2026.acl-long.1.pdf", "https://example.org/2026.acl-long.1.pdf",
                    "https://aclanthology.org/2026.acl-long.1.pdf?q=my+title", "https://aclanthology.org.evil.org/2026.acl-long.1.pdf"):
            with self.assertRaises(ValueError):
                peerset.fetch(url, Path(tempfile.mkdtemp()) / "x.pdf")

    def test_shipped_list_has_source_and_licence_and_no_scores(self):
        rows = json.loads(gzip.open(peerset.shipped_catalog()).read())
        self.assertEqual(len([r for r in rows if r["status"] == "Main"]), 2296)
        self.assertEqual(len([r for r in rows if r["status"] == "Findings"]), 2163)
        self.assertEqual({k for r in rows for k in r}, {"id", "title", "abstract", "status", "venue"})
        notice = (kit.SKILL / "assets/catalog/NOTICE.md").read_text()
        import hashlib
        self.assertIn(hashlib.sha256(gzip.open(peerset.shipped_catalog()).read()).hexdigest(), notice)
        self.assertIn("Creative Commons Attribution 4.0", notice)
        self.assertIn("aclanthology.org", notice)

    def test_three_are_prepared_first_and_read_only_in_a_second_stage(self):
        run, source = kit.fresh()
        work = run.parent / "peers"
        listed = catalogue(run.parent)
        asked = []

        def download(url, destination):
            asked.append(url)
            shutil.copyfile(kit.demo() / "peer-source.pdf", destination)
        plan, notes = kit.quiet(peerset.prepare, run, source, work, listed, download=download)
        self.assertEqual(len(plan["papers"]), 3)
        self.assertEqual(sorted(asked), [f"https://aclanthology.org/2026.acl-long.{i}.pdf" for i in (1, 2, 3)])
        self.assertFalse(list(work.glob("*/run")), "nothing is read in the first stage")
        self.assertEqual(peerset.recall(run), {})
        self.assertTrue(all("warnings" in n and "crops" in n for n in notes))
        # the agent looked and supplied a corrected folder for each paper
        for i, paper in enumerate(plan["papers"]):
            kit.quiet(trial_demo.prepare, work / paper["id"] / "fixed", peer=True, columns=True, label=paper["title"])
        engine = Readers("peers", peer=True)
        pairs = kit.quiet(peerset.read_all, run, source, work, engine, jobs=4)
        self.assertEqual(len(pairs), 3)
        self.assertEqual(len(engine.calls), 3 * peerset.CALLS[False])
        again = Readers("resume", peer=True)
        kit.quiet(peerset.read_all, run, source, work, again)
        self.assertEqual(again.calls, [], "finished papers are not read again")
        peerset.remember(run, work, listed)
        data = kit.quiet(trial.assemble, run, source, **peerset.recall(run))
        read_ = [p for p in data["peers"] if p.get("paper")]
        self.assertEqual(len(read_), 3)
        self.assertEqual(data["choice"]["ok"], 3)
        best = max(read_, key=lambda p: (p["paper"]["score"]["raw"], p["similarity"]))
        self.assertEqual(data["focus"], best["id"])

    def test_a_paper_without_a_usable_crop_is_not_read(self):
        run, source = kit.fresh()
        work = run.parent / "peers"
        plan, _ = kit.quiet(peerset.prepare, run, source, work, catalogue(run.parent),
                            download=lambda url, dest: shutil.copyfile(kit.demo() / "peer-source.pdf", dest))
        for paper in plan["papers"][:2]:
            kit.quiet(trial_demo.prepare, work / paper["id"] / "fixed", peer=True, columns=True, label=paper["title"])
        last = work / plan["papers"][2]["id"]
        engine = Readers("peers", peer=True)
        pairs = kit.quiet(peerset.read_all, run, source, work, engine)
        from rb3 import quick, pipeline
        unusable = bool(quick.preflight(pipeline.load_input(last / "source")[0])[2])
        self.assertEqual(len(pairs), 2 if unusable else 3)
        self.assertEqual(len(engine.calls), len(pairs) * peerset.CALLS[False])

    def test_findings_are_listed_and_never_chosen(self):
        run, source = kit.demo() / "original-run", kit.demo() / "original-source"
        record = trial.load(run, source)
        folder = Path(tempfile.mkdtemp())
        chosen = peerset.choose(record, catalogue(folder))
        self.assertEqual(len(chosen), 3)
        self.assertTrue(all(c["id"].startswith("acl26-long-") for c in chosen))
        found = peers.search(catalogue(folder), record["abstract"], title=record["paper"]["title"], limit=3)
        listed = [f for f in found if f.get("listed")]
        self.assertEqual(len(listed), 3)
        self.assertNotIn("Synthetic timing study", [f["title"] for f in found], "the author's own paper is left out by title")


if __name__ == "__main__":
    unittest.main()
