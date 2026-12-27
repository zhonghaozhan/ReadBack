"""Everything the report offers, read by the agent's own subagents. No model: a known-answer double plays them."""
from contextlib import redirect_stdout
import io
import itertools
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_rb313_host import answer, cli, tasks_of
from test_restore_units import Readers, catalogue
import present
import trial_demo as demo
from rb3 import annotate, peerset, trial

GARBAGE = "I could not open the file, sorry."


class Shared(Readers):
    """Subagents for several papers at once: the three skims of one paper differ, whichever order they are run in.
    (The double's `peer` pattern retells two skims in the same words, which no two real subagents do.)"""
    def call(self, prompt, images, schema):
        self.seen = getattr(self, "seen", {})
        self.readers = self.seen.setdefault((prompt, *images), {m: itertools.count() for m in ("quick", "full")})
        return super().call(prompt, images, schema)


def setUpModule():
    for target, name in ((socket, "socket"), (subprocess, "Popen")):
        blocker = patch.object(target, name, side_effect=AssertionError("no network or process in host tests"))
        blocker.start()
        unittest.addModuleCleanup(blocker.stop)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="rb-host-more-")
        cls.base = Path(cls.tmp.name).resolve()
        with redirect_stdout(io.StringIO()):
            demo.prepare(cls.base / "source", again=True)
            demo.prepare(cls.base / "peer", peer=True, columns=True)
        cls.source = cls.base / "source"

    @classmethod
    def tearDownClass(cls):
        # Work left unfinished on purpose still has its task copies in the temp folder.
        for state in cls.base.glob("*/host/**/state.json"):
            folder = json.loads(state.read_text()).get("folder")
            if folder and Path(folder).name.startswith("readback-tasks-"):
                shutil.rmtree(folder, ignore_errors=True)
        cls.tmp.cleanup()

    def setUp(self):
        self.run_dir = self.base / self.id().rsplit(".", 1)[-1]
        self.double = demo.TestDouble("host-double", extras=True)
        self.read = ("trial-read", self.source, "--out", self.run_dir, "--provider", "host", "--model", "test-model")

    def drive(self, command, double=None, spoil=None, limit=12):
        """One command, then one trial-submit per wave. `spoil(task)` may return a reply to give instead, or False for none.
        Returns (exit code, tasks per wave, all stdout, all stderr)."""
        code, out, err = cli(*command)
        sizes, text, errors = [], out, err
        while code == 3 and len(sizes) < limit:
            wave = tasks_of(out)
            sizes.append(len(wave["tasks"]))
            for task in wave["tasks"]:
                reply = spoil(task) if spoil else None
                if reply is not False:
                    answer(task, double or self.double, reply)
            code, out, err = cli("trial-submit", self.run_dir)
            text, errors = text + out, errors + err
        return code, sizes, text, errors

    def first(self, **kw):
        code, sizes, text, _ = self.drive(self.read, **kw)
        self.assertEqual(code, 0, text)
        return sizes, text

    def more(self, name, *extra):
        return (name, self.run_dir, "--source", self.source, *extra)

    def data(self):
        return trial.assemble(self.run_dir, self.source, **peerset.recall(self.run_dir))


def kind(task):
    """Which optional step a task is, read from what a subagent sees."""
    if not task.get("optional"):
        return None
    return "highlights" if '"CLAIMS"' in Path(task["prompt"]).read_text() else "suggestions"


class FirstRead(Case):
    def test_the_two_extra_steps_join_the_waves_of_the_read(self):
        code, out, _ = cli(*self.read)
        waves, asked = [], {}
        while code == 3:
            wave = tasks_of(out)
            waves.append(sorted(kind(t) or "read" for t in wave["tasks"]))
            for task in wave["tasks"]:
                if kind(task):
                    asked[kind(task)] = (Path(task["prompt"]).read_text(), json.loads(Path(task["schema"]).read_text()))
                answer(task, self.double)
            code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 0)
        self.assertEqual([len(w) for w in waves], [4, 1, 1, 5, 2])
        self.assertEqual([[k for k in w if k != "read"] for w in waves], [[], [], [], ["highlights"], ["suggestions"]])
        # The highlight task is the current request, word for word, and its saved answer opens under it.
        from rb3 import extras, highlights, page_index, pipeline
        doc = pipeline.load_input(self.source)[0]
        units = trial.load(self.run_dir, self.source)["structure"]["units"]
        current = highlights.prompt(doc, units, False, page_index.load(self.source, doc))
        self.assertEqual(asked["highlights"], (current, highlights.VERSIONS[highlights.CURRENT][1]))
        self.assertIn("kind", asked["highlights"][1]["properties"]["hits"]["items"]["properties"])
        saved = json.loads((self.run_dir / "extras/highlights.observation.json").read_text())
        self.assertEqual(saved["input"], extras._signature(saved["engine"], current, asked["highlights"][1]))
        record = trial.load(self.run_dir, self.source)
        self.assertEqual(len(record["contexts"]), 11, "the two extra answers are not part of the scored read")
        self.assertEqual(annotate.missing(self.run_dir, self.source, record), [])
        data = self.data()
        self.assertEqual(data["own"]["searched"], "skim")
        self.assertTrue([a for a in data["advice"] if a["edit"]])
        self.assertEqual((data["own"]["score"]["got"], data["own"]["score"]["of"]), (12, 18))
        self.assertIn("ReadBack Score: 5.0 / 10", out)

    def test_a_failing_extra_step_is_left_out_and_the_score_and_report_still_appear(self):
        def spoil(task):
            return {"highlights": GARBAGE, "suggestions": False}.get(kind(task))
        sizes, text = self.first(spoil=spoil)
        self.assertEqual(sizes, [4, 1, 1, 5, 2], "no wave is added for a step that failed")
        self.assertEqual(text.count("is left out"), 2)
        self.assertIn("ReadBack Score: 5.0 / 10", text)
        self.assertTrue((self.run_dir / "readback.html").is_file())
        record = trial.load(self.run_dir, self.source)
        seal = (self.run_dir / "trial-seal.json").read_bytes()
        self.assertEqual(set(annotate.missing(self.run_dir, self.source, record)), {"highlights", "suggestions"})
        data = self.data()
        self.assertIsNone(data["own"]["searched"])
        self.assertEqual((data["own"]["score"]["got"], data["own"]["score"]["of"]), (12, 18))
        # Asked for again afterwards, without a new read.
        code, sizes, text, err = self.drive(self.more("trial-annotate", "--provider", "host"))
        self.assertEqual((code, sizes), (0, [2]), text)
        self.assertIn("Added: highlights, suggestions", text)
        self.assertIn("answered by test-model in 1 wave, 2 tasks", err)
        self.assertEqual(annotate.missing(self.run_dir, self.source, record), [])
        self.assertEqual((self.run_dir / "trial-seal.json").read_bytes(), seal)
        self.assertEqual(self.data()["own"]["searched"], "skim")
        code, out, _ = cli(*self.more("trial-annotate", "--provider", "host"))
        self.assertEqual(code, 0)
        self.assertIn("Nothing to add", out)

    def test_a_required_answer_still_holds_the_wave_and_an_extra_one_waits_with_it(self):
        code, out, _ = cli(*self.read)
        while code == 3 and len(tasks_of(out)["tasks"]) != 5:
            for task in tasks_of(out)["tasks"]:
                answer(task, self.double)
            code, out, _ = cli("trial-submit", self.run_dir)
        wave = tasks_of(out)["tasks"]
        extra = next(t for t in wave if t.get("optional"))
        for task in wave[:1] if wave[0] is not extra else wave[1:2]:
            answer(task, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("1 of 5", out)
        self.assertNotIn("left out", out)
        self.assertIn(extra["id"] + " has no answer yet", out)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3, "nothing new was handed in")
        code, sizes, text, _ = self.drive(self.read)
        self.assertEqual((code, sizes[-1]), (0, 2))
        self.assertEqual(annotate.missing(self.run_dir, self.source, trial.load(self.run_dir, self.source)), [])


class Annotate(Case):
    def test_a_finished_read_by_another_reader_gets_them_without_a_new_read(self):
        with redirect_stdout(io.StringIO()):
            trial.execute(self.source, self.run_dir, demo.TestDouble("plain"), extras=())
        seal = (self.run_dir / "trial-seal.json").read_bytes()
        command = self.more("trial-annotate", "--provider", "host", "--model", "test-model", "--only", "suggestions")
        code, out, err = cli(*command)
        self.assertEqual(code, 3)
        self.assertIn("once more", err)
        wave = tasks_of(out)
        self.assertEqual(len(wave["tasks"]), 1)
        # A wave nobody answered keeps waiting, and the same command brings the same task back.
        self.assertEqual(cli("trial-submit", self.run_dir)[0], 3)
        code, again, err = cli(*command)
        self.assertEqual((code, err), (3, ""))
        self.assertIn("unchanged, still waiting", again)
        self.assertEqual(tasks_of(again), wave)
        shutil.rmtree(Path(wave["tasks"][0]["folder"]).parents[1])
        code, again, _ = cli(*command)
        self.assertEqual(code, 3)
        answer(tasks_of(again)["tasks"][0], self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 0, out)
        self.assertIn("Added: suggestions", out)
        self.assertEqual((self.run_dir / "trial-seal.json").read_bytes(), seal)
        saved = json.loads((self.run_dir / "extras/suggestions.observation.json").read_text())
        self.assertEqual((saved["engine"]["provider"], saved["engine"]["model"]), ("host", "test-model"))
        self.assertEqual(annotate.missing(self.run_dir, self.source, trial.load(self.run_dir, self.source)), ["highlights"])
        # The other reader's score is the one it was read with.
        self.assertEqual(self.data()["own"]["score"]["got"], 12)

    def test_an_unusable_answer_is_dropped_and_can_be_asked_for_again(self):
        with redirect_stdout(io.StringIO()):
            trial.execute(self.source, self.run_dir, demo.TestDouble("plain"), extras=())
        command = self.more("trial-annotate", "--provider", "host", "--model", "test-model")
        code, sizes, text, _ = self.drive(command, spoil=lambda t: GARBAGE if kind(t) == "suggestions" else None)
        self.assertEqual((code, sizes), (0, [2]))
        self.assertIn("Added: highlights\n", text)
        code, sizes, text, _ = self.drive(command)
        self.assertEqual((code, sizes), (0, [1]))
        self.assertIn("Added: suggestions", text)


class Try(Case):
    def test_the_suggested_edits_are_tried_in_three_waves_and_one_more_task_with_the_same_submit(self):
        self.first()
        seal = (self.run_dir / "trial-seal.json").read_bytes()
        command = self.more("trial-try", "--provider", "host")
        with self.assertRaisesRegex(ValueError, "Use the reader of the first read: test-model"):
            present.main([str(x) for x in (*command, "--model", "another-model")])
        self.assertFalse((self.run_dir / "try").exists())
        code, out, err = cli(*command)
        self.assertEqual(code, 3)
        self.assertIn("with the suggested edits in place", err)
        wave = tasks_of(out)
        self.assertEqual(len(wave["tasks"]), 3)
        self.assertIn("In this synthetic study, we", Path(wave["tasks"][0]["prompt"]).read_text())
        # Interrupted: the same command, without --resume, brings the same wave back.
        code, again, err = cli(*command)
        self.assertEqual((code, err, tasks_of(again)), (3, "", wave))
        self.assertNotIn("suggested edits into the text", again)
        trying = demo.TestDouble("try", extras=True)
        code, sizes, text, err = self.drive(command, double=trying)
        self.assertEqual((code, sizes), (0, [3, 3, 1, 1]), text)
        self.assertIn("These edits did not raise the total score yet", text)
        self.assertIn("Next thing to try: ", text)
        self.assertIn("once more, to find where to look next", err)
        self.assertEqual(err.count("subagents of the agent you are using"), 1, "each notice is given once")
        self.assertIn("answered by test-model in 4 waves, 8 tasks", err)
        self.assertTrue((self.run_dir / "extras/next-step.seal.json").is_file())
        self.assertEqual((self.run_dir / "trial-seal.json").read_bytes(), seal)
        data = self.data()
        self.assertTrue(data["tryout"]["applied"])
        self.assertEqual(json.loads((self.run_dir / "try/tryout.json").read_text())["engine"], trial.load(self.run_dir, self.source)["engine"])
        with self.assertRaisesRegex(ValueError, "already tried"):
            present.main([str(x) for x in command])
        self.assertEqual(cli("trial-submit", self.run_dir), (0, "This read is finished. Nothing was waiting.\n", ""))

    def test_a_try_whose_last_task_fails_still_gives_its_result(self):
        self.first()
        command = self.more("trial-try", "--provider", "host")
        last = []

        def spoil(task):
            last[:] = [task]
            return GARBAGE if task.get("optional") else None
        code, sizes, text, _ = self.drive(command, double=demo.TestDouble("try", extras=True), spoil=spoil)
        self.assertEqual((code, sizes), (0, [3, 3, 1, 1]), text)
        self.assertTrue(last[0].get("optional"))
        self.assertIn("is left out", text)
        self.assertIn("These edits did not raise the total score yet", text)
        self.assertNotIn("Next thing to try: ", text)
        self.assertTrue(self.data()["tryout"]["applied"])
        self.assertFalse((self.run_dir / "extras/next-step.seal.json").exists())

    def test_a_try_needs_the_reader_of_the_first_read(self):
        with redirect_stdout(io.StringIO()):
            trial.execute(self.source, self.run_dir, demo.TestDouble("plain", extras=True))
        for model in ((), ("--model", demo.TestDouble.spec["model"])):
            with self.assertRaisesRegex(ValueError, "reader of the first read|same reader"):
                present.main([str(x) for x in self.more("trial-try", "--provider", "host", *model)])
        self.assertFalse((self.run_dir / "try").exists())

    def test_a_read_by_an_unnamed_model_cannot_be_tried_or_compared(self):
        self.read = self.read[:-2]
        self.first()
        for command in (self.more("trial-try", "--provider", "host"),
                        self.more("trial-peers", "--provider", "host", "--work", self.base / "nowhere", "--read")):
            with self.assertRaisesRegex(ValueError, "did not record its reader's model|Prepare the comparison papers first"):
                present.main([str(x) for x in command])


class Peers(Case):
    def prepared(self, fixed=3):
        self.first()
        self.work, self.listed = self.run_dir.parent / (self.run_dir.name + "-peers"), catalogue(self.base)
        self.compare = self.more("trial-peers", "--provider", "host", "--work", self.work, "--catalog", self.listed)
        with self.assertRaisesRegex(ValueError, "Prepare the comparison papers first"):
            present.main([str(x) for x in (*self.compare, "--read")])
        fetch = lambda url, destination: shutil.copyfile(self.base / "peer.pdf", destination)
        with patch.object(peerset.prepare, "__kwdefaults__", dict(download=fetch)):
            code, out, err = cli(*self.compare)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("No paper has been read yet", out)
        self.assertIn("with --read. That is 34 model calls. The three papers share each wave of tasks.", out)
        self.assertNotIn("codex", out.lower())
        self.assertFalse(list(self.work.glob("*/run")) + list(self.run_dir.glob("host/peers")), "preparing asks no reader")
        papers = json.loads((self.work / "plan.json").read_text())["papers"]
        with redirect_stdout(io.StringIO()):
            for paper in papers[:fixed]:
                demo.prepare(self.work / paper["id"] / "fixed", peer=True, columns=True, label=paper["title"])
        return papers

    def test_three_papers_share_one_set_of_waves_and_the_one_in_focus_gets_one_more_task(self):
        papers = self.prepared()
        readers = Shared("peers", extras=True)
        code, out, err = cli(*self.compare, "--read")
        self.assertEqual(code, 3)
        self.assertIn("Your own paper is not sent again", err)
        labels = {trial.short_name(paper["title"]) for paper in papers}
        for label in labels:
            self.assertEqual(out.count("[1/4]") and out.count(label + " · "), 1, out)
        wave = tasks_of(out)
        self.assertEqual(len(wave["tasks"]), 12)
        top = Path(wave["tasks"][0]["folder"]).parents[1]
        for file in top.rglob("*.json"):
            self.assertNotIn(str(self.base), file.read_text())
        # Interrupted: the same command brings the same wave back and says nothing twice.
        code, again, err = cli(*self.compare, "--read")
        self.assertEqual((code, err, tasks_of(again)), (3, "", wave))
        self.assertNotIn("[1/4]", again)
        code, sizes, text, err = self.drive((*self.compare, "--read"), double=readers)
        self.assertEqual((code, sizes), (0, [12, 3, 3, 12, 3, 1]), text)
        self.assertIn("answered by test-model in 6 waves, 34 tasks", err)
        self.assertEqual(text.count("[3/4]"), len(labels))
        self.assertRegex(text, r"Comparison paper: Synthetic sensor timing study \d, ReadBack Score \d\.\d / 10")
        self.assertIn("3 of the 3 most similar accepted papers could be scored", text)
        self.assertFalse(top.exists())
        own = trial.load(self.run_dir, self.source)
        data = self.data()
        read_ = [p for p in data["peers"] if p.get("paper")]
        self.assertEqual((len(read_), data["choice"]["ok"]), (3, 3))
        for paper in papers:
            run, src = self.work / paper["id"] / "run", self.work / paper["id"] / "fixed"
            record = trial.load(run, src)
            self.assertEqual((record["engine"], record["fingerprint"]), (own["engine"], own["fingerprint"]))
            self.assertEqual(len(record["contexts"]), 11)
            self.assertEqual((run / "extras/suggestions.observation.json").exists(), paper["id"] == data["focus"])
        contexts = [c for p in papers for c in trial.load(self.work / p["id"] / "run", self.work / p["id"] / "fixed")["contexts"]]
        self.assertEqual(len(set(contexts) | set(own["contexts"])), 44)
        # Finished papers are not read again.
        code, out, _ = cli(*self.compare, "--read")
        self.assertEqual(code, 0)
        self.assertIn("Comparison paper:", out)

    def test_a_paper_whose_reader_fails_three_times_is_left_out_and_the_others_go_on(self):
        papers = self.prepared()
        readers = Shared("peers", extras=True)
        code, out, _ = cli(*self.compare, "--read")
        wave = tasks_of(out)
        victim = next(t for t in wave["tasks"] if t["images"])
        for task in wave["tasks"]:
            if task is not victim:
                answer(task, readers)
        for attempt in range(3):
            answer(victim, None, {"summary": "Too short, attempt %d." % attempt})
            code, out, _ = cli("trial-submit", self.run_dir)
            self.assertEqual(code, 3)
        self.assertIn(victim["id"], out)
        self.assertIn("is closed", out)
        self.assertEqual(len(tasks_of(out)["tasks"]), 2, "the next wave is that of the two papers still being read")
        code, sizes, text, _ = self.drive((*self.compare, "--read"), double=readers)
        self.assertEqual((code, sizes), (0, [2, 2, 8, 2, 1]), text)
        self.assertIn("2 of the 3 most similar accepted papers could be scored", text)
        self.assertEqual(len([p for p in papers if (self.work / p["id"] / "run/trial.json").exists()]), 2)

    def test_a_paper_without_a_usable_crop_is_not_read_by_subagents_either(self):
        papers = self.prepared(fixed=2)
        from rb3 import pipeline, quick
        unusable = bool(quick.preflight(pipeline.load_input(self.work / papers[2]["id"] / "source")[0])[2])
        code, out, _ = cli(*self.compare, "--read")
        self.assertEqual((code, len(tasks_of(out)["tasks"])), (3, 8 if unusable else 12))


if __name__ == "__main__":
    unittest.main()
