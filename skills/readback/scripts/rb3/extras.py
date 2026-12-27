"""Optional answers kept beside a finished run. Nothing here enters the score.

Each one is a single model answer in `RUN/extras/NAME.observation.json`, plus a
small `NAME.seal.json` that ties it to the digest in `trial-seal.json`. The run
record, its steps and its fingerprint never mention these files, so every run
loads the same with or without them. A file that is missing, stale, edited or
made for another run is simply ignored.
"""

import os
import sys
from pathlib import Path

from .engine import ReaderError, digest, encode, guarded_call, read, write

FOLDER = "extras"
LIMIT = 4 * 1024 * 1024


def _paths(root, name):
    folder = Path(root) / FOLDER
    return folder / f"{name}.observation.json", folder / f"{name}.seal.json"


def _signature(spec, prompt, schema):
    return digest(encode([spec, prompt, schema]))


def _plain(path):
    """A regular file of sane size inside the run folder, never a link."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("Unusable file")
    return path.read_bytes()


def trial_seal(root):
    return read(Path(root) / "trial-seal.json")["sha256"]


def observe(root, name, engine, prompt, schema):
    """One guarded call through the run's own engine. An answer already saved for
    the same prompt and model is reused, so an interrupted run does not pay twice."""
    path, seal = _paths(root, name)
    signature = _signature(engine.spec, prompt, schema)
    if path.exists():
        try:
            saved = read(path)
            if saved["input"] == signature and saved["sha256"] == digest(encode(saved["answer"])):
                return saved
        except (OSError, ValueError, LookupError, TypeError):
            pass
        retire(root, name)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    take = getattr(engine, "take", None)
    if take:
        # A reader that hands tasks to the author's agent. None: this optional step was given up.
        got = take(name, prompt, [], schema, optional=True)
        if got is None:
            return None
        context, answer = got
    else:
        context, answer = guarded_call(engine, root, prompt, [], schema)
    if not context:
        raise ValueError("No separate session for " + name)
    saved = dict(name=name, engine=engine.spec, input=signature, context=context,
                 answer=answer, sha256=digest(encode(answer)))
    write(path, saved)
    return saved


def bind(root, name):
    """Tie the saved answer to the sealed run. Called only once the run is sealed."""
    path, seal = _paths(root, name)
    body = dict(name=name, trial=trial_seal(root), observation=digest(_plain(path)))
    if seal.exists():
        if {k: v for k, v in read(seal).items() if k != "sha256"} == body:
            return
        seal.unlink()
    write(seal, dict(body, sha256=digest(encode(body))))


def retire(root, name):
    """Move an unusable answer aside. Nothing is ever overwritten."""
    folder = Path(root) / FOLDER
    for path in _paths(root, name):
        if os.path.lexists(path):
            n = 1
            while os.path.lexists(folder / f"old-{n}-{path.name}"):
                n += 1
            path.rename(folder / f"old-{n}-{path.name}")


def load(root, name, record, prompt, schema, quiet=False):
    """The saved answer, or None. Offline: digests and the exact prompt are rebuilt."""
    try:
        path, seal = _paths(root, name)
        if not os.path.lexists(path) and not os.path.lexists(seal):
            return None
        _plain(seal)
        stamp, saved = read(seal), read(path)
        body = {k: v for k, v in stamp.items() if k != "sha256"}
        if (stamp["sha256"] != digest(encode(body)) or body["name"] != name
                or body["trial"] != trial_seal(root)
                or body["trial"] != digest(encode(record))
                or body["observation"] != digest(_plain(path))
                or saved["name"] != name
                or saved["input"] != _signature(saved["engine"], prompt, schema)
                or saved["sha256"] != digest(encode(saved["answer"]))
                or not isinstance(saved["context"], str) or not saved["context"]
                or saved["context"] in record["contexts"]):
            raise ValueError("Not this run's answer")
        return saved
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        if not quiet:
            print(f"ReadBack: saved {name} do not match this run and were left out.", file=sys.stderr)
        return None


class Aside:
    """Runs optional steps beside a read, in their own threads.

    The read never waits for them until it has sealed its record. A step that
    cannot be validated is dropped. A stop for tool use still stops everything.
    """

    def __init__(self, root, engine, makers):
        from concurrent.futures import ThreadPoolExecutor

        self.root, self.engine, self.makers = Path(root), engine, makers
        self.pool = ThreadPoolExecutor(max_workers=max(1, len(makers)))
        self.jobs = {}

    def start(self, name, *args):
        maker = self.makers.get(name)
        if maker and name not in self.jobs:
            if getattr(self.engine, "take", None):
                # Such a reader answers at once from what is stored, or leaves a task for
                # the wave being collected. Doing it here puts the task in that same wave.
                from concurrent.futures import Future
                from .host import Pending

                job = Future()
                try:
                    job.set_result(maker(self.root, self.engine, *args))
                except Pending:
                    return
                except Exception as exc:
                    job.set_exception(exc)
                self.jobs[name] = job
                return
            self.jobs[name] = self.pool.submit(maker, self.root, self.engine, *args)

    def finish(self, sealed):
        """Wait, then bind whatever arrived to the sealed run. Returns the names kept."""
        kept, stop = [], None
        for name, job in self.jobs.items():
            try:
                if job.result() and sealed:
                    bind(self.root, name)
                    kept.append(name)
            except ReaderError as exc:
                if exc.classification != "provider-error":
                    stop = exc
                else:
                    print(f"ReadBack: {name} were not fetched because the Codex service failed. "
                          "The report is complete without them.", file=sys.stderr)
            except Exception as exc:
                print(f"ReadBack: {name} left out ({type(exc).__name__}).", file=sys.stderr)
        self.pool.shutdown(wait=True)
        if stop:
            raise stop
        return kept

    def abandon(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
