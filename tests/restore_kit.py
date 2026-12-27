"""One synthetic set of runs for the tests of the restored designs. No model, no network."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/readback"
sys.path.insert(0, str(SKILL / "scripts"))
import trial_demo  # noqa: E402
from rb3 import trial  # noqa: E402

_made = {}


def quiet(call, *args, **kw):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return call(*args, **kw)


def demo():
    """Folder with the synthetic runs and reports, built once per process."""
    if "demo" not in _made:
        _made["keep"] = tempfile.TemporaryDirectory()
        _made["demo"] = quiet(trial_demo.build, Path(_made["keep"].name) / "demo")
    return _made["demo"]


def fresh(name="original", engine=None, paper=None, **kw):
    """A new first read in its own folder, for tests that change files."""
    folder = Path(tempfile.mkdtemp())
    quiet(trial_demo.prepare, folder / "source", **(paper or dict(again=True)))
    quiet(trial.execute, folder / "source", folder / "run", engine or trial_demo.TestDouble(name, extras=True), **kw)
    return folder / "run", folder / "source"


def payload(path):
    return json.loads(re.search(r'<script[^>]*id="data"[^>]*>(.*?)</script>', Path(path).read_text(), re.S)[1])


def asset(name):
    return (SKILL / "assets/e12" / name).read_text()
