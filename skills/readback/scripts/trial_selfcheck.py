#!/usr/bin/env python3
"""Offline installed-package check; synthetic test double, never a live model."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile

import trial_demo
from rb3 import trial
from rb3.engine import digest
from rb3.trial_score import display_mark, page_match


def main():
    with tempfile.TemporaryDirectory(prefix="rb39-check-") as folder,redirect_stdout(io.StringIO()):
        root=trial_demo.build(Path(folder)/"synthetic")
        checks=0
        for name,credit,total,mark in (("original",12,18,6.5),("revised",13,18,7.0),("peer",14,15,9.5)):
            run=trial.load(root/(name+"-run"),root/(name+"-source"))
            z=run["paper"]["score"]
            assert (z["got"],z["of"],z["mark"])==(credit,total,mark)
            view=trial.assemble(root/(name+"-run"),root/(name+"-source"),
                                previous_source=root/"original-source" if name=="revised" else None)
            assert view['meta']['scale']=='stretch-1'
            measured=view['replay'] if name=='revised' else view['own']
            assert measured['score']['mark']=={'original':5.0,'revised':6.0,'peer':9.0}[name]
            checks+=1
        for value,mark in ((6.25,6.5),(6.75,7.0),(7.25,7.5),(9.75,10.0)):
            assert display_mark(value)==mark
            checks+=1
        for html in root.glob("*.html"):
            receipt=json.loads(html.with_suffix(".receipt.json").read_text())
            assert receipt["htmlSha256"]==digest(html.read_bytes())
            assert receipt["modelCallsDuringRendering"]==0 and receipt["step"]==.5
            checks+=1
        result=trial.assemble(root/"revised-run",root/"revised-source",previous_source=root/"original-source")
        assert any(r["before"]==3 and r["after"]==4 and r["shifted"] for r in result["replay"]["pagePairs"])
        checks+=1
    print(json.dumps(dict(passed=checks,failed=0,synthetic=True,liveModelCalls=0,networkUsed=False)))


if __name__=="__main__":main()
