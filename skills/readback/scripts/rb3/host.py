"""Readers run by the agent the author is already using.

ReadBack cannot start that agent's subagents itself. A step with no saved answer
becomes a task instead: its exact prompt, its JSON schema and its images, in a
private temp folder. The command then stops with exit code 3. The agent runs one
fresh subagent per task and hands the answers back with `trial-submit`, which
goes straight on: the next wave and exit code 3 again, or the report and exit code 0.
Running the same command again also continues from what is stored.

Every command that needs a reader works this way: the first read, the page
highlights and suggested edits beside it or after it, the try of those edits,
and the comparison papers, whose tasks share each wave.

Prompts, schemas, validators and scoring are the ones every other reader uses.
Isolation here is an instruction to the agent. Nothing in this module can see
which tools a subagent used, so nothing is ever recorded as verified.
"""

from argparse import Namespace
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time

from .engine import digest, encode, read

VERSION = "host-1"
EXIT_PENDING = 3
ATTEMPTS = 3
MAX_ANSWER = 2_000_000
# A session of one of these agents, as seen from a command it runs.
CODEX_MARKERS = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SANDBOX", "CODEX_SANDBOX_NETWORK_DISABLED", "CODEX_CI")
OTHER_MARKERS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "GEMINI_CLI", "ANTIGRAVITY_AGENT", "CURSOR_AGENT", "CURSOR_TRACE_ID")
RULES = (
    "Never read or judge in the main chat. Start one fresh subagent per task, with no earlier conversation.",
    "Give the subagent the task's brief and nothing else. It may open only the files in that task's folder.",
    "No web, no search, no memory, no other files.",
    "Start all tasks of this wave together. They do not depend on each other.",
    "The answer is one JSON object and nothing else, in answer.json in the task's folder. "
    "The subagent writes it there, or returns it as its whole reply and you save it unchanged.",
)
BRIEF = (
    "You are a fresh reader with exactly one job. Open {folder}/prompt.txt and do what it asks.{images} "
    "Open nothing else: no web, no search, no memory, no other files or folders. "
    "Your answer is one JSON object that fits {folder}/schema.json, with no other text. "
    "Save it as {folder}/answer.json and reply with the one word saved. "
    "If you cannot write files, make the JSON object your whole reply instead."
)


class Pending(Exception):
    """A task is waiting for a subagent of the author's agent. Not an error."""


class View:
    """The same reader for one paper among several. Its tasks join the shared wave under the paper's name."""

    def __init__(self, base, prefix, root):
        self.base, self.prefix, self.root, self.spec, self.model = base, prefix, Path(root), base.spec, base.model

    def take(self, name, prompt, images, schema, validate=None, mend=None, optional=False):
        return self.base.take(name, prompt, images, schema, validate, mend, optional=optional, prefix=self.prefix, steps=self.root)

    def call(self, prompt, images, schema):
        return self.take("call-" + self.base._key(prompt, images, schema)[:16], prompt, images, schema)


def choose(provider, env=None):
    """`auto` is Codex inside a Codex session and the author's own agent everywhere else."""
    env = os.environ if env is None else env
    if provider in ("codex", "host"):
        return provider
    asked = (env.get("READBACK_PROVIDER") or "").strip().lower()
    if asked in ("codex", "host"):
        return asked
    def on(names):
        return any((env.get(k) or "").strip().lower() not in ("", "0", "false", "no", "off") for k in names)
    return "codex" if on(CODEX_MARKERS) and not on(OTHER_MARKERS) else "host"


def fits(value, schema, at="answer"):
    """The part of JSON Schema that ReadBack's own schemas use."""
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{at} must be one of {', '.join(map(str, schema['enum']))}")
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{at} must be an object")
        fields = schema.get("properties", {})
        for key in schema.get("required", ()):
            if key not in value:
                raise ValueError(f"{at} lacks \"{key}\"")
        for key, item in value.items():
            if key in fields:
                fits(item, fields[key], f"{at}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ValueError(f"{at} has an extra field \"{str(key)[:40]}\"")
    elif kind == "array":
        if not isinstance(value, list):
            raise ValueError(f"{at} must be a list")
        for i, item in enumerate(value):
            fits(item, schema.get("items", {}), f"{at}[{i}]")
    elif kind == "string" and not isinstance(value, str):
        raise ValueError(f"{at} must be text")
    elif kind == "boolean" and type(value) is not bool:
        raise ValueError(f"{at} must be true or false")
    elif kind == "integer" and type(value) is not int:
        raise ValueError(f"{at} must be a whole number")
    elif kind == "number" and type(value) not in (int, float):
        raise ValueError(f"{at} must be a number")


def parse(raw):
    """One JSON object, as an object or as the text a subagent replied with."""
    for _ in range(2):
        if not isinstance(raw, str):
            break
        text = raw.strip()
        fenced = re.fullmatch(r"```[A-Za-z]*\s*\n(.*?)\n?```", text, re.S)
        try:
            raw = json.loads(fenced[1] if fenced else text)
        except (ValueError, RecursionError):
            raise ValueError("the reply is not one JSON object") from None
    if not isinstance(raw, dict):
        raise ValueError("the reply is not one JSON object")
    return raw


def _save(path, data):
    """Replace a small file of our own in one move, so an interruption leaves the old one."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".rb-", delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(encode(data) + b"\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _load(path, default=None):
    try:
        return read(path)
    except (OSError, ValueError):
        return default


def saved_spec(root):
    """The reader of an unfinished or finished host read in this folder, if there is one."""
    settings = _load(Path(root) / "trial-settings.json") or {}
    spec = settings.get("engine") if isinstance(settings, dict) else None
    return spec if isinstance(spec, dict) and spec.get("provider") == "host" else None


def _name(value):
    return re.sub(r"[^A-Za-z0-9._-]", "_", value)[:80]


class Reader:
    """The engine `pipeline.step` talks to. It never calls a model."""

    def __init__(self, model, root, *, checking=False, stage=None, steps=None):
        """`root` is the run folder. A command after the first read keeps its own
        state in `host/STAGE`, so the note of how the paper was read stays as it was.
        `steps` is the folder whose steps this reader answers, when it is not the run folder."""
        self.root = Path(root)
        self.stage = stage or "read"
        self.home = self.root / "host" / stage if stage else self.root / "host"
        self.steps = Path(steps) if steps else self.root
        self.checking = checking
        self.labels = ()
        old = saved_spec(self.root)
        name = " ".join((model or "").split()) or (old or {}).get("model") or "unknown"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._:+()/@\[\]-]{0,79}", name):
            raise ValueError("Give the model's plain name with --model, for example --model claude-opus-5-6")
        # `isolation` and `tools` say what this mode can promise. Neither is ever "verified".
        self.spec = dict(provider="host", model=name, version=VERSION, effort="unknown",
                         isolation="by-instruction", tools="not-checked")
        if name == "unknown":
            # Two reads by unnamed models cannot be shown to share a reader, so each stands alone.
            keep = (old or {}).get("unpinned") if (old or {}).get("model") == "unknown" else None
            self.spec["unpinned"] = keep or secrets.token_hex(8)
        self.model = name
        self.pending, self.good, self.redo, self.fatal = [], [], {}, None
        self._lock = threading.Lock()
        state = self.state()
        self.fresh = not state["wave"]
        self.dropped = set(state.get("dropped", ()))

    def view(self, prefix, root):
        return View(self, prefix, root)

    # -- answers ------------------------------------------------------------
    def _key(self, prompt, images, schema):
        return digest(encode([prompt, [digest(x) for x in images], schema]))

    def call(self, prompt, images, schema):
        """For a caller outside `pipeline.step`: schema-checked only, the caller validates."""
        return self.take("call-" + self._key(prompt, images, schema)[:16], prompt, images, schema)

    def take(self, name, prompt, images, schema, validate=None, mend=None, *, optional=False, prefix="", steps=None):
        """Return the stored answer of this step, or leave a task and raise Pending.

        The answer is validated here, before the step is sealed. A bad one is put
        aside and asked again from a fresh subagent. A planner step is asked again
        with the same repair hint the Codex reader gets. An optional step that was
        given up returns None: the read goes on without it.
        """
        base = self._key(prompt, images, schema)
        folder = (steps or self.steps) / "steps" / _name(name)
        name = f"{prefix}/{name}" if prefix else name
        with self._lock:
            if optional and name in self.dropped:
                return None
            if any(folder.parent.glob("*/rejected.json")):
                # This paper can no longer be scored, so none of its steps is asked for again.
                raise ValueError(f"A reader's answer failed validation {ATTEMPTS} times earlier. No score. Start a fresh run.")
            again = _load(self.home / "redo" / (_name(name) + ".json")) or {}
            if again.get("base") != base:
                again = {}
            active = again.get("prompt") or prompt
            key = self._key(active, images, schema)
            box = self.home / "inbox" / (_name(name) + ".json")
            entry = _load(box)
            if entry and entry.get("key") == key:
                try:
                    if validate:
                        validate(deepcopy(entry["answer"]))
                except (KeyError, ValueError, TypeError) as exc:
                    again = self._refuse(name, base, again, entry, exc, mend, box, folder, not prefix)
                    active = again.get("prompt") or prompt
                    key = self._key(active, images, schema)
                else:
                    if not self.checking:
                        return entry["context"], entry["answer"]
                    self.good.append(name)
                    raise Pending(name)
            self.pending.append(dict(name=name, key=key, prompt=active, images=list(images), schema=schema, optional=optional))
            raise Pending(name)

    def _refuse(self, name, base, again, entry, exc, mend, box, folder, whole):
        reason = str(exc.args[0]) if exc.args else type(exc).__name__
        reason = (reason if isinstance(exc, ValueError) else f"missing or misplaced field ({reason})")[:300]
        attempts = again.get("attempts", 0) + 1
        folder.mkdir(parents=True, exist_ok=True)
        kept = dict(context=entry["context"], answer=entry["answer"], reason=reason)
        if attempts >= ATTEMPTS:
            # Same end as any other reader: the run keeps what it has and gives no score.
            _save(folder / "rejected.json", kept)
            box.unlink(missing_ok=True)
            self.redo[name] = reason
            fatal = f"A reader's answer failed validation {ATTEMPTS} times. No score. Start a fresh run. " + reason
            if whole:
                # Among several papers, only the one whose reader failed is left out.
                self.fatal = fatal
            raise ValueError(fatal)
        _save(folder / ("invalid.json" if attempts == 1 else f"invalid-{attempts}.json"), kept)
        again = dict(base=base, attempts=attempts, reason=reason)
        if mend:
            again["prompt"] = mend(exc)
        _save(self.home / "redo" / (_name(name) + ".json"), again)
        box.unlink(missing_ok=True)
        self.redo[name] = reason
        return again

    # -- tasks --------------------------------------------------------------
    def state(self):
        return _load(self.home / "state.json") or dict(folder=None, wave=0, next=1, tasks=[], said=[], started=time.time())

    def _folder(self, state):
        folder = Path(state["folder"]) if state.get("folder") else None
        if folder and folder.is_dir() and not folder.is_symlink():
            return folder
        folder = Path(tempfile.mkdtemp(prefix="readback-tasks-")).resolve()
        os.chmod(folder, 0o700)
        here = self.root.resolve()
        for project in (here.parent, Path.cwd().resolve()):
            if project == folder or project in folder.parents:
                shutil.rmtree(folder, ignore_errors=True)
                raise ValueError("The temp folder is inside the paper's project. Set TMPDIR to a folder outside it.")
        if here == folder or here in folder.parents:
            raise ValueError("The temp folder is inside the run folder. Set TMPDIR elsewhere.")
        return folder

    def _write(self, folder, task):
        """A task folder holds the prompt, the schema and the images. Nothing else."""
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(mode=0o700, parents=True)
        (folder / "prompt.txt").write_text(task["prompt"], encoding="utf-8")
        (folder / "schema.json").write_bytes(encode(task["schema"]) + b"\n")
        for i, image in enumerate(task["images"], 1):
            (folder / f"image-{i:02}.png").write_bytes(image)

    def _entry(self, folder, n):
        images = [str(folder / f"image-{i:02}.png") for i in range(1, n + 1)]
        note = f" The {n} files image-*.png in the same folder are the figures and tables it mentions; look at each." if n else ""
        return dict(folder=str(folder), prompt=str(folder / "prompt.txt"), schema=str(folder / "schema.json"),
                    images=images, answer=str(folder / "answer.json"), brief=BRIEF.format(folder=folder, images=note))

    def _index(self, state, top):
        rows = [dict(id=t["id"], **({"optional": True} if t.get("optional") else {}),
                     **self._entry(Path(t["folder"]), t["images"])) for t in state["tasks"]]
        (top / "tasks.json").write_text(json.dumps(dict(readback="host-tasks/1", wave=state["wave"], rules=list(RULES),
                                                        tasks=rows), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def publish(self):
        """Write the tasks this pass could not answer. An unchanged wave is left as it is."""
        state = self.state()
        wanted = {(t["name"], t["key"]) for t in self.pending}
        current = {(t["name"], t["key"]) for t in state["tasks"]}
        if wanted and wanted == current and all(Path(t["folder"], "prompt.txt").is_file() for t in state["tasks"]):
            return Path(state["folder"]) / f"wave-{state['wave']:02}" / "tasks.json", len(state["tasks"]), False
        top = self._folder(state)
        for old in top.glob("wave-*"):
            shutil.rmtree(old, ignore_errors=True)
        state.update(folder=str(top), wave=state["wave"] + 1, tasks=[])
        wave = top / f"wave-{state['wave']:02}"
        seen = set()
        for task in self.pending:
            if task["name"] in seen:
                continue
            seen.add(task["name"])
            folder = wave / f"t{state['next']}"
            self._write(folder, task)
            state["tasks"].append(dict(id=f"t{state['next']}", name=task["name"], key=task["key"],
                                       folder=str(folder), images=len(task["images"]), optional=task["optional"]))
            state["next"] += 1
        self._index(state, wave)
        _save(self.home / "state.json", state)
        return wave / "tasks.json", len(state["tasks"]), True

    def finish(self):
        """The work is sealed. Remove the task copies and keep a short note of how it was read."""
        state = self.state()
        if state.get("folder"):
            shutil.rmtree(state["folder"], ignore_errors=True)
        state.update(folder=None, tasks=[], finished=time.time())
        state.pop("dropped", None)
        shutil.rmtree(self.home / "inbox", ignore_errors=True)
        waiting = self.root / "host" / "active.json"
        if (_load(waiting) or {}).get("stage") == self.stage:
            waiting.unlink(missing_ok=True)
        if self.stage == "read":
            _save(self.home / "state.json", state)
        else:
            # The same command may be run again later and then starts from its first wave.
            _save(self.home / "last.json", state)
            for name in ("state.json", "args.json"):
                (self.home / name).unlink(missing_ok=True)
        return state

    def drop(self, names):
        """Give up optional tasks. Whatever asked for them goes on without."""
        state = self.state()
        state["dropped"] = sorted(set(state.get("dropped", ())) | set(names))
        state["tasks"] = [t for t in state["tasks"] if t["name"] not in names]
        self.dropped |= set(names)
        _save(self.home / "state.json", state)

    def once(self, key):
        """True the first time a command says this, however many passes it takes."""
        said = getattr(self, "_said", None)
        if said is None:
            return not self.checking and self.fresh
        if key in said:
            return False
        said.append(key)
        return True

    @contextmanager
    def progress(self):
        """Every pass starts the pipeline again. Print each milestone once, with the real elapsed time."""
        state = self.state()
        said, out, start, reader = list(state["said"]), sys.stdout, state["started"], self
        self._said = said

        class Lines(io.TextIOBase):
            buffer_ = ""

            def write(self, text):
                self.buffer_ += text
                while "\n" in self.buffer_:
                    line, self.buffer_ = self.buffer_.split("\n", 1)
                    found = re.fullmatch(r"(ReadBack (?:\[\d/\d\]|…) )\d+s · (.*)", line)
                    if not found:
                        # Every pass starts the command again, so its other news is said once too.
                        if not line.startswith("ReadBack") or line not in said:
                            said.extend([line] if line.startswith("ReadBack") else [])
                            print(line, file=out, flush=True)
                        continue
                    label = next((x for x in reader.labels if found[2].startswith(x + " · ")), "")
                    key = found[1] + label if "[" in found[1] else found[2]
                    if key not in said:
                        # A numbered milestone is said once per paper, whichever reader its example came from.
                        said.append(key)
                        print(f"{found[1]}{round(time.time() - start)}s · {found[2]}", file=out, flush=True)
                return len(text)

        try:
            with redirect_stdout(Lines()):
                yield
        finally:
            if saved_spec(self.root) if self.stage == "read" else self.pending or self.home.is_dir():
                state = self.state()
                state.update(said=said, started=start)
                _save(self.home / "state.json", state)


def _run(a, engine):
    from . import trial
    trial.execute(Path(a["source"]), engine.root, engine, full=a["full"],
                  previous=Path(a["previous"]) if a["previous"] else None,
                  previous_source=Path(a["previous_source"]) if a["previous_source"] else None,
                  resume=a["resume"], language=a["language"])


def wait(engine, args):
    """Tasks are waiting: write them, note which command they belong to, and stop with exit code 3."""
    _save(engine.home / "args.json", args)
    _save(engine.root / "host" / "active.json", dict(stage=engine.stage))
    index, n, fresh = engine.publish()
    print(f"ReadBack: {n} task{'s' if n != 1 else ''} for fresh subagents in {index}"
          + ("" if fresh else " (unchanged, still waiting)")
          + f". Give each task's brief to one, then run trial-submit {engine.root}.", flush=True)
    raise SystemExit(EXIT_PENDING) from None


def done(engine):
    """A command after the first read has finished."""
    if not (engine.home / "state.json").exists():
        return
    state = engine.finish()
    if state["wave"]:
        print(f"ReadBack: answered by {engine.model} in {state['wave']} wave{'s' if state['wave'] != 1 else ''}, {state['next'] - 1} tasks. "
              "Reader isolation was by instruction and tool use was not checked.", file=sys.stderr)


def trial_read(a):
    """One pass of a read. Leaves tasks and exits with 3, or returns when the read is sealed."""
    root = Path(a.out)
    if a.codex:
        raise ValueError("--codex belongs to --provider codex")
    old = saved_spec(root)
    if old and (root / "trial.json").exists():
        raise ValueError("This read is finished. Rebuild its report with trial-report.")
    if root.exists() and not old and not a.resume:
        raise FileExistsError("Use a new output folder. Existing work will not be overwritten.")
    engine = Reader(a.model, root)
    if a.previous and engine.model == "unknown":
        raise ValueError("A reread needs the same reader model as the first read. Pass its name with --model.")
    args = dict(source=str(Path(a.source).resolve()), full=a.full, resume=bool(a.resume or old),
                previous=str(Path(a.previous).resolve()) if a.previous else None,
                previous_source=str(Path(a.previous_source).resolve()) if a.previous_source else None,
                language=a.language or a.conversation_language)
    # What trial-submit needs to carry on with this read and to write its report.
    asked = dict(report_language=a.language, conversation_language=a.conversation_language)
    if not old:
        print("ReadBack hands the title, abstract, introduction, conclusion and main figures" + (", plus the full text," if a.full else "")
              + " to subagents of the agent you are using. They go to that agent's model service.", file=sys.stderr)
    try:
        with engine.progress():
            _run(args, engine)
    except Pending:
        if list(root.glob("steps/*/rejected.json")):
            # Another reader is still waiting, but this read can no longer be scored.
            raise ValueError("A reader's answer failed validation earlier. No score. Start a fresh run.") from None
        wait(engine, dict(args, **asked, resume=True, model=engine.model))
    state = engine.finish()
    print(f"ReadBack: read by {engine.model} in {state['wave']} waves, {state['next'] - 1} tasks. "
          "Reader isolation was by instruction and tool use was not checked.", file=sys.stderr)


def _onward(root, stage, args):
    """The options of the command that is waiting, as its own parser would give them."""
    def path(key):
        return Path(args[key]) if args.get(key) else None
    if stage == "read":
        return Namespace(command="trial-read", source=Path(args["source"]), out=root, provider="host", model=args["model"],
                         codex=None, full=args["full"], resume=True, previous=path("previous"),
                         previous_source=path("previous_source"),
                         language=args.get("report_language", args["language"]),
                         conversation_language=args.get("conversation_language"))
    return Namespace(command=args["command"], root=root, source=Path(args["source"]), provider="host", model=args["model"],
                     codex=None, out=path("out"), language=args["language"], conversation_language=args["conversation_language"],
                     only=args["only"], resume=args["resume"], work=path("work"), catalog=path("catalog"),
                     read=args["read"], jobs=args["jobs"])


def trial_submit(a, more=None):
    """Take the answers of the current wave. Good ones are stored, the others are named.

    Returns the options of the waiting command once the wave is complete, so that
    the caller goes straight on as that command would. Returns None when nothing was
    waiting. `more` runs a command that follows a first read, with the reader given.
    """
    root = Path(a.root)
    stage = (_load(root / "host" / "active.json") or {}).get("stage") or "read"
    if stage not in ("read", "annotate", "try", "peers"):
        raise ValueError("No host read is waiting in this folder.")
    home = root / "host" if stage == "read" else root / "host" / stage
    args = _load(home / "args.json")
    if not args or (stage == "read" and not saved_spec(root)):
        raise ValueError("No host read is waiting in this folder.")
    if stage == "read" and (root / "trial.json").exists():
        print("This read is finished. Nothing was waiting.")
        return
    engine = Reader(args["model"], root, checking=True, stage=None if stage == "read" else stage,
                    steps=root / "try" if stage == "try" else None)
    state = engine.state()
    tasks = state["tasks"]
    onward = _onward(root, stage, args)
    if not tasks:
        return onward
    given, strays = None, []
    if a.answers:
        if a.answers.stat().st_size > MAX_ANSWER * 4:
            raise ValueError("The answers file is too large")
        given = json.loads(a.answers.read_text(encoding="utf-8"))
        if isinstance(given, list):
            given = {str(r.get("id")): r.get("answer") for r in given if isinstance(r, dict)}
        if not isinstance(given, dict):
            raise ValueError("--answers takes an object keyed by task id, or a list of {id, answer}")
        strays = sorted(set(given) - {t["id"] for t in tasks})
    notes, canon = {}, {}

    def twin(t, answer):
        # The same reply for two readings of one paper. Two papers may share a prompt and an answer.
        return canon.setdefault((t["name"].rpartition("/")[0], t["key"], digest(encode(answer))), t["id"])
    for t in tasks:
        box = engine.home / "inbox" / (_name(t["name"]) + ".json")
        held = _load(box)
        if held and held.get("key") == t["key"]:
            twin(t, held["answer"])
    for t in tasks:
        box = engine.home / "inbox" / (_name(t["name"]) + ".json")
        held = _load(box)
        file = Path(t["folder"]) / "answer.json"
        raw = given.get(t["id"]) if given is not None else None
        if raw is None and file.is_file() and not file.is_symlink():
            if file.stat().st_size > MAX_ANSWER:
                notes[t["id"]] = "the answer is too large"
                continue
            raw = file.read_text(encoding="utf-8", errors="replace")
        if held and held.get("key") == t["key"]:
            # A second copy never replaces the first answer.
            continue
        if raw is None:
            notes[t["id"]] = None
            continue
        try:
            answer = parse(raw)
            fits(answer, _load(Path(t["folder"]) / "schema.json") or {})
        except ValueError as exc:
            notes[t["id"]] = str(exc)
            continue
        same = twin(t, answer)
        if same != t["id"]:
            notes[t["id"]] = f"it is the same reply as {same}. Every task needs its own fresh subagent"
            continue
        _save(box, dict(key=t["key"], context="host-" + secrets.token_hex(16), answer=answer, received=time.time()))

    def check():
        engine.pending, engine.good = [], []
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                _run(args, engine) if stage == "read" else more(onward, engine)
        except Pending:
            pass
        except ValueError:
            if not engine.fatal:
                raise
    check()
    open_ = [t for t in tasks if t["name"] not in engine.good]
    if open_ and all(t.get("optional") for t in open_) and (
            len(open_) < len(tasks) or all(notes.get(t["id"]) for t in open_)):
        # An optional step never holds up the rest. It can be asked for again afterwards.
        engine.drop([t["name"] for t in open_])
        for t in open_:
            print(f"  {t['id']} ({t['name']}) had no usable answer and is left out. The rest is complete without it; "
                  "trial-annotate can add it later.")
            notes.pop(t["id"], None)
        tasks = [t for t in tasks if t not in open_]
        state["tasks"], state["dropped"] = tasks, sorted(engine.dropped)
    asked = set(engine.good) | {t["name"] for t in engine.pending}
    for t in [t for t in tasks if t["name"] not in asked]:
        # Its answers failed too often. Whatever needed it stops there; the other papers go on.
        print(f"  {t['id']} ({t['name']}) is closed: " + engine.redo.get(t["name"], "it is no longer asked for") + ".")
        notes.pop(t["id"], None)
        tasks.remove(t)
    by_name = {t["name"]: t for t in tasks}
    for task in engine.pending:
        t = by_name.get(task["name"])
        if t and task["name"] in engine.redo:
            # Same task, same folder. A planner's prompt now carries its repair hint.
            engine._write(Path(t["folder"]), task)
            t["key"] = task["key"]
    for name, reason in engine.redo.items():
        if name in by_name:
            notes[by_name[name]["id"]] = reason
    _save(engine.home / "state.json", state)
    if state.get("folder"):
        engine._index(state, Path(state["folder"]) / f"wave-{state['wave']:02}")
    done_ = sum(t["name"] in engine.good for t in tasks)
    print(f"{done_} of {len(tasks)} answers of this wave are stored.")
    for t in tasks:
        if t["id"] in notes:
            why = notes[t["id"]]
            print(f"  {t['id']} " + ("has no answer yet." if why is None else f"needs redoing with a fresh subagent: {why}.")
                  + f" Folder: {t['folder']}")
            if why is not None:
                Path(t["folder"], "answer.json").unlink(missing_ok=True)
    for stray in strays:
        print(f"  {stray[:40]} is not a task of this wave. Ignored.")
    if engine.fatal:
        raise ValueError(engine.fatal)
    if done_ == len(tasks):
        return onward
    print("Then run trial-submit again. Stored answers are kept.")
    raise SystemExit(EXIT_PENDING)
