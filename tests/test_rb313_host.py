"""The host reader without any model: a known-answer double plays the subagents."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/readback/scripts"))
import present
import trial_demo as demo
from rb3 import host, pipeline, protocol as p, skim, trial
from rb3.engine import encode

SHORT = {"summary": "Too short to be a retelling."}


def setUpModule():
    for target, name in ((socket, "socket"), (subprocess, "Popen")):
        blocker = patch.object(target, name, side_effect=AssertionError("no network or process in host tests"))
        blocker.start()
        unittest.addModuleCleanup(blocker.stop)


def cli(*argv):
    """Run one command. Returns (exit code, stdout, stderr)."""
    out, err, code = io.StringIO(), io.StringIO(), 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            present.main([str(x) for x in argv])
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


def tasks_of(out):
    found = re.search(r"in (\S+tasks\.json)", out)
    return json.loads(Path(found[1]).read_text())


def answer(task, double, reply=None):
    """What a subagent does: read the prompt and images of one task folder, write one JSON object."""
    folder = Path(task["folder"])
    if reply is None:
        images = [Path(x).read_bytes() for x in task["images"]]
        _, reply = double.call((folder / "prompt.txt").read_text(), images, json.loads((folder / "schema.json").read_text()))
    (folder / "answer.json").write_text(reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))


class HostCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="rb-host-tests-")
        cls.base = Path(cls.tmp.name).resolve()
        with redirect_stdout(io.StringIO()):
            demo.prepare(cls.base / "source")
            demo.prepare(cls.base / "revised", revised=True)

    @classmethod
    def tearDownClass(cls):
        # A read left unfinished on purpose still has its task copies in the temp folder.
        for state in cls.base.glob("*/host/state.json"):
            folder = json.loads(state.read_text()).get("folder")
            if folder and Path(folder).name.startswith("readback-tasks-"):
                shutil.rmtree(folder, ignore_errors=True)
        cls.tmp.cleanup()

    def setUp(self):
        self.run_dir = self.base / self.id().rsplit(".", 1)[-1]
        self.double = demo.TestDouble("host-double", extras=True)
        self.read = ("trial-read", self.base / "source", "--out", self.run_dir, "--provider", "host", "--model", "test-model")

    def finish(self, read=None, double=None, limit=12):
        """One trial-read, then one trial-submit per wave. Returns (exit code, waves, tasks, all stdout)."""
        code, out, _ = cli(*(read or self.read))
        waves, tasks, text = 0, 0, out
        while code == 3 and waves < limit:
            wave = tasks_of(out)
            waves, tasks = waves + 1, tasks + len(wave["tasks"])
            for task in wave["tasks"]:
                answer(task, double or self.double)
            code, out, _ = cli("trial-submit", self.run_dir)
            text += out
        return code, waves, tasks, text


class Waves(HostCase):
    def test_a_first_read_takes_five_waves_and_scores_like_the_double(self):
        code, out, err = cli(*self.read)
        self.assertEqual(code, 3)
        self.assertIn("go to that agent's model service", err)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("ReadBack: ")]), 1)
        wave = tasks_of(out)
        self.assertEqual((wave["wave"], len(wave["tasks"])), (1, 4))
        self.assertEqual(sorted(len(t["images"]) for t in wave["tasks"]), [0, 1, 1, 1])
        for task in wave["tasks"]:
            answer(task, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3, out)
        self.assertIn("4 of 4", out)
        self.assertEqual((tasks_of(out)["wave"], len(tasks_of(out)["tasks"])), (2, 1))
        top = Path(wave["tasks"][0]["folder"]).parents[1]
        code, waves, tasks, text = self.finish()
        text = out + text
        self.assertIn("ReadBack Score: 5.0 / 10", text)
        self.assertRegex(text, r"Report: \S+readback\.html\n$")
        self.assertEqual((code, waves + 1, tasks + 4), (0, 5, 13))
        self.assertTrue((self.run_dir / "readback.html").is_file())
        self.assertFalse(top.exists(), "task copies are removed when the read is sealed")
        for stage in "234":
            self.assertEqual(text.count(f"ReadBack [{stage}/4]"), 1, text)
        record = trial.load(self.run_dir, self.base / "source")
        self.assertEqual((record["paper"]["score"]["got"], record["paper"]["score"]["of"]), (12, 18))
        spec = record["engine"]
        self.assertEqual((spec["provider"], spec["model"], spec["isolation"], spec["tools"]),
                         ("host", "test-model", "by-instruction", "not-checked"))
        self.assertNotIn("verified", json.dumps(spec))
        data = trial.assemble(self.run_dir, self.base / "source")
        self.assertEqual(data["meta"]["reader"]["model"], "test-model")
        self.assertEqual(len(set(record["contexts"])), 11)
        with self.assertRaisesRegex(ValueError, "finished"):
            present.main([str(x) for x in self.read])
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual((code, out), (0, "This read is finished. Nothing was waiting.\n"))

    def test_one_command_per_wave_carries_the_options_of_the_read(self):
        read = (*self.read, "--conversation-language", "zh")
        codes, (code, out, _) = [], cli(*read)
        self.assertIn("正在独立速读三遍", out)
        self.assertIn(f"then run trial-submit {self.run_dir}.", out)
        while code == 3:
            for task in tasks_of(out)["tasks"]:
                answer(task, self.double)
            code, out, err = cli("trial-submit", self.run_dir)
            codes.append(code)
        self.assertEqual(codes, [3, 3, 3, 3, 0])
        self.assertIn("read by test-model in 5 waves, 13 tasks", err)
        self.assertIn("合成贡献", out)
        direct = trial.digest_lines(trial.assemble(self.run_dir, self.base / "source", conversation_language="zh"))
        self.assertEqual(out.splitlines()[-len(direct) - 1:-1], direct)
        self.assertIn('"conversationLanguage":"zh"', (self.run_dir / "readback.html").read_text())

    def test_a_reread_keeps_the_list_and_needs_the_same_named_model(self):
        self.assertEqual(self.finish()[0], 0)
        again = ("trial-read", self.base / "revised", "--out", self.base / "reread", "--provider", "host",
                 "--previous", self.run_dir, "--previous-source", self.base / "source")
        with self.assertRaisesRegex(ValueError, "same pinned model"):
            present.main([str(x) for x in (*again, "--model", "another-model")])
        self.run_dir = self.base / "reread"
        code, waves, tasks, _ = self.finish((*again, "--model", "test-model"), demo.TestDouble("host-reread", revised=True))
        self.assertEqual((code, waves, tasks), (0, 3, 7))


class Isolation(HostCase):
    def test_task_folders_hold_only_what_that_reader_may_see(self):
        _, out, _ = cli(*self.read)
        wave = tasks_of(out)
        top = Path(wave["tasks"][0]["folder"]).parents[1]
        self.assertNotIn(self.base, top.parents)
        self.assertEqual(top.stat().st_mode & 0o077, 0)
        doc, images = pipeline.load_input(self.base / "source")
        expected = skim.BASE + skim.SUMMARY + "\nINPUT DATA\n" + encode(p.packet(doc, "quick")).decode()
        skims = [t for t in wave["tasks"] if t["images"]]
        for task in wave["tasks"]:
            folder = Path(task["folder"])
            self.assertEqual({f.name for f in folder.iterdir()},
                             {"prompt.txt", "schema.json", *(Path(x).name for x in task["images"])})
        for task in skims:
            self.assertEqual(Path(task["prompt"]).read_text(), expected)
            self.assertEqual(Path(task["images"][0]).read_bytes(), images[0])
            self.assertEqual(json.loads(Path(task["schema"]).read_text()), skim.story.READ_SCHEMA)
        for file in top.rglob("*"):
            if file.suffix in (".txt", ".json"):
                text = file.read_text()
                for secret in (str(self.base), "trial-settings", "steps/", "合成贡献"):
                    self.assertNotIn(secret, text, file)
        for task in wave["tasks"]:
            answer(task, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        seen = {}
        while code == 3:
            wave = tasks_of(out)
            for task in wave["tasks"]:
                prompt = Path(task["prompt"]).read_text()
                if prompt.startswith(p.BASE + trial.GRADE):
                    seen[task["id"]] = (prompt, task["images"], {f.name for f in Path(task["folder"]).iterdir()})
                answer(task, self.double)
            code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 3)
        summaries = trial.load(self.run_dir, self.base / "source")["paper"]["summaries"]
        for prompt, pictures, files in seen.values():
            packet = json.loads(prompt.split("\nINPUT DATA\n", 1)[1])
            self.assertEqual(set(packet), {"units", "summary"})
            self.assertEqual(set(packet["units"][0]), {"id", "text", "required", "optional"})
            self.assertEqual(sum(s in prompt for s in summaries), 1)
            self.assertEqual((pictures, files), ([], {"prompt.txt", "schema.json"}))


class Answers(HostCase):
    def start(self):
        code, out, _ = cli(*self.read)
        self.assertEqual(code, 3)
        wave = tasks_of(out)
        return wave, [t for t in wave["tasks"] if t["images"]], next(t for t in wave["tasks"] if not t["images"])

    def test_a_bad_answer_is_named_and_asked_again_while_good_ones_stay(self):
        wave, skims, plan = self.start()
        answer(plan, self.double)
        answer(skims[2], self.double)
        answer(skims[0], None, SHORT)
        answer(skims[1], None, "Sure! Here is my summary of the paper.")
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("2 of 4", out)
        self.assertRegex(out, skims[0]["id"] + r" needs redoing with a fresh subagent: Invalid English summary")
        self.assertRegex(out, skims[1]["id"] + r" needs redoing with a fresh subagent: the reply is not one JSON object")
        self.assertNotIn("story-quick", out)
        self.assertFalse(Path(skims[0]["answer"]).exists())
        self.assertFalse(list((self.run_dir / "steps").glob("*/observation.json")), "nothing is sealed by trial-submit")
        answer(skims[0], self.double)
        answer(skims[1], None, {"summary": 3})
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("answer.summary must be text", out)
        reply = self.double.call(Path(skims[1]["prompt"]).read_text(), [b""], skim.story.READ_SCHEMA)[1]
        answer(skims[1], None, "```json\n" + json.dumps(reply) + "\n```")
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual((code, tasks_of(out)["wave"]), (3, 2))
        self.assertEqual(len(list((self.run_dir / "steps").glob("*/observation.json"))), 4)
        self.assertEqual(self.finish()[0], 0)
        self.assertEqual(trial.load(self.run_dir, self.base / "source")["paper"]["score"]["of"], 18)

    def test_a_planner_is_asked_again_with_the_repair_hint_and_still_seals_on_its_own_prompt(self):
        wave, skims, plan = self.start()
        for task in wave["tasks"]:
            answer(task, self.double)
        original = Path(plan["prompt"]).read_text()
        answer(plan, None, {"units": [dict(text="An idea.", label="想法", quote="words that are not in the abstract")]})
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("does not quote the abstract verbatim", out)
        repaired = Path(plan["prompt"]).read_text()
        self.assertEqual(repaired, p.prompt(skim.PLAN + "\nCopy short quotes verbatim from the abstract. A1 does not quote the abstract verbatim",
                                            json.loads(original.split("\nINPUT DATA\n", 1)[1])))
        answer(plan, self.double)
        self.assertEqual(cli("trial-submit", self.run_dir)[0], 3)
        self.assertEqual(self.finish()[0], 0)
        trial.load(self.run_dir, self.base / "source")
        self.assertTrue((self.run_dir / "steps/skim-plan/invalid.json").is_file())

    def test_three_bad_answers_for_one_step_end_the_read_without_a_score(self):
        wave, skims, plan = self.start()
        for task in (plan, *skims[:2]):
            answer(task, self.double)
        for attempt in range(3):
            answer(skims[2], None, {"summary": "Too short, attempt %d." % attempt})
            if attempt < 2:
                self.assertEqual(cli("trial-submit", self.run_dir)[0], 3)
        with self.assertRaisesRegex(ValueError, "failed validation 3 times. No score"):
            with redirect_stdout(io.StringIO()):
                present.main(["trial-submit", str(self.run_dir)])
        with self.assertRaisesRegex(ValueError, "Start a fresh run"):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                present.main([str(x) for x in self.read])

    def test_a_missing_answer_is_named_and_the_rest_is_kept(self):
        wave, skims, plan = self.start()
        for task in skims:
            answer(task, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("3 of 4", out)
        self.assertIn(plan["id"] + " has no answer yet", out)
        code, out, _ = cli(*self.read)
        self.assertEqual(code, 3)
        left = tasks_of(out)
        self.assertEqual(len(left["tasks"]), 1)
        self.assertEqual(Path(left["tasks"][0]["prompt"]).read_text(), Path(plan["prompt"]).read_text() if Path(plan["prompt"]).exists() else Path(left["tasks"][0]["prompt"]).read_text())
        self.assertEqual(len(list((self.run_dir / "steps").glob("story-quick-*/observation.json"))), 3)
        answer(left["tasks"][0], self.double)
        self.assertEqual(cli("trial-submit", self.run_dir)[0], 3)
        self.assertEqual(self.finish()[0], 0)

    def test_a_duplicate_submission_changes_nothing(self):
        wave, skims, plan = self.start()
        for task in skims:
            answer(task, self.double)
        self.assertEqual(cli("trial-submit", self.run_dir)[0], 3)
        box = self.run_dir / "host/inbox"
        before = {f.name: f.read_bytes() for f in box.iterdir()}
        self.assertEqual(len(before), 3)
        # The same wave handed in again, one answer swapped: the first answers stay.
        answer(skims[0], None, {"summary": " ".join(["different"] * 60)})
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("3 of 4", out)
        self.assertEqual(before, {f.name: f.read_bytes() for f in box.iterdir()})
        answer(plan, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual((code, tasks_of(out)["wave"]), (3, 2))
        # Answers of the wave before, handed in after the read moved on.
        sealed = {f: f.read_bytes() for f in (self.run_dir / "steps").glob("*/observation.json")}
        given = self.base / "old-answers.json"
        given.write_text(json.dumps({t["id"]: {"summary": " ".join(["other"] * 60)} for t in skims}))
        code, late, _ = cli("trial-submit", self.run_dir, "--answers", given)
        self.assertEqual(code, 3)
        self.assertIn(skims[0]["id"] + " is not a task of this wave", late)
        self.assertIn("0 of 1", late)
        self.assertEqual(sealed, {f: f.read_bytes() for f in (self.run_dir / "steps").glob("*/observation.json")})
        self.assertEqual(self.finish()[0], 0)

    def test_one_reply_cannot_answer_two_tasks(self):
        wave, skims, plan = self.start()
        answer(plan, self.double)
        answer(skims[0], self.double)
        for task in skims[1:]:
            shutil.copy(skims[0]["answer"], task["answer"])
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertIn("2 of 4", out)
        self.assertEqual(out.count("Every task needs its own fresh subagent"), 2)

    def test_answers_can_come_in_one_file(self):
        wave, skims, plan = self.start()
        replies = {}
        for task in wave["tasks"]:
            images = [Path(x).read_bytes() for x in task["images"]]
            replies[task["id"]] = self.double.call(Path(task["prompt"]).read_text(), images, json.loads(Path(task["schema"]).read_text()))[1]
        given = self.base / "answers.json"
        given.write_text(json.dumps([dict(id=k, answer=json.dumps(v)) for k, v in replies.items()]))
        self.assertEqual(cli("trial-submit", self.run_dir, "--answers", given)[0], 3)
        self.assertEqual(self.finish()[0], 0)


class Resume(HostCase):
    def test_an_interrupted_read_continues_from_what_is_stored(self):
        code, out, _ = cli(*self.read)
        wave = tasks_of(out)
        answer(wave["tasks"][0], self.double)
        code, again, err = cli(*self.read)
        self.assertEqual(code, 3)
        self.assertIn("unchanged, still waiting", again)
        self.assertEqual(err, "")
        self.assertEqual(tasks_of(again), wave)
        self.assertTrue(Path(wave["tasks"][0]["answer"]).is_file())
        self.assertNotIn("[1/4]", again)
        for task in wave["tasks"][1:]:
            answer(task, self.double)
        code, out, _ = cli("trial-submit", self.run_dir)
        self.assertEqual(code, 3)
        self.assertEqual(len(list((self.run_dir / "steps").glob("*/observation.json"))), 4)
        # The temp folder is gone before the next wave was answered: trial-read brings the same task back.
        prompt = Path(tasks_of(out)["tasks"][0]["prompt"]).read_text()
        shutil.rmtree(Path(wave["tasks"][0]["folder"]).parents[1])
        code, out, _ = cli(*self.read)
        self.assertEqual(code, 3)
        self.assertEqual(Path(tasks_of(out)["tasks"][0]["prompt"]).read_text(), prompt)
        # It is gone again before the answers were handed in: the same tasks come back.
        lost = tasks_of(out)
        shutil.rmtree(Path(lost["tasks"][0]["folder"]).parents[1])
        code, out, _ = cli(*self.read)
        self.assertEqual(code, 3)
        self.assertEqual(Path(tasks_of(out)["tasks"][0]["prompt"]).read_text().count("INPUT DATA"), 1)
        with self.assertRaisesRegex(ValueError, "identical unfinished trial settings"):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                present.main([str(x) for x in (*self.read[:-1], "another-model")])
        self.assertEqual(self.finish()[0], 0)

    def test_a_folder_that_is_not_a_host_read_is_left_alone(self):
        self.run_dir.mkdir()
        with self.assertRaises(FileExistsError):
            present.main([str(x) for x in self.read])
        with self.assertRaisesRegex(ValueError, "No host read"):
            present.main(["trial-submit", str(self.run_dir)])
        self.assertEqual(list(self.run_dir.iterdir()), [])


class Choice(unittest.TestCase):
    def test_auto_is_codex_inside_codex_and_host_elsewhere(self):
        self.assertEqual(host.choose("auto", {}), "host")
        self.assertEqual(host.choose("auto", {"CLAUDECODE": "1"}), "host")
        self.assertEqual(host.choose("auto", {"CODEX_SANDBOX": "seatbelt"}), "codex")
        self.assertEqual(host.choose("auto", {"CODEX_SANDBOX": "seatbelt", "CLAUDECODE": "1"}), "host")
        self.assertEqual(host.choose("auto", {"READBACK_PROVIDER": "codex", "CLAUDECODE": "1"}), "codex")
        self.assertEqual(host.choose("codex", {"CLAUDECODE": "1"}), "codex")
        self.assertEqual(host.choose("host", {"CODEX_SANDBOX": "seatbelt"}), "host")
        self.assertEqual(present.parser().parse_args(["trial-read", "s", "--out", "o"]).provider, "auto")

    def test_an_unnamed_model_stands_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            one, two = host.Reader(None, Path(folder) / "a"), host.Reader("", Path(folder) / "b")
            self.assertEqual((one.spec["model"], two.spec["model"]), ("unknown", "unknown"))
            self.assertNotEqual(trial._fingerprint(one.spec, False), trial._fingerprint(two.spec, False))
            named = host.Reader("model-x", Path(folder) / "c").spec
            self.assertEqual(trial._fingerprint(named, False), trial._fingerprint(host.Reader("model-x", Path(folder) / "d").spec, False))
            with self.assertRaisesRegex(ValueError, "plain name"):
                host.Reader("/Users/someone/model", Path(folder) / "e")

    def test_the_codex_reader_and_the_frozen_protocol_are_untouched(self):
        # The fingerprint of the released Codex reads. It covers every prompt, schema and scoring rule.
        spec = {"effort": "medium", "model": "gpt-6.3-astra", "provider": "codex", "version": "codex-cli 0.180.0"}
        self.assertEqual(trial._fingerprint(spec, False, "score-v3"), "c3517a28f2578cb014ec77707f11f9abc520c8c0dea8a5db4b4aac711ee86694")
        self.assertEqual(trial._fingerprint(spec, True, "score-v3")[:12], "07e2836cea66")
        args = present.parser().parse_args(["trial-read", "s", "--out", "o", "--provider", "codex", "--model", "m", "--codex", "c"])
        self.assertEqual((args.provider, args.model, args.codex), ("codex", "m", "c"))
        self.assertFalse(hasattr(demo.TestDouble("x"), "take"))


if __name__ == "__main__":
    unittest.main()
