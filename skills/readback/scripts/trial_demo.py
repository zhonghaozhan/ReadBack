#!/usr/bin/env python3
"""Generate synthetic PDFs and exercise the REAL trial pipeline with a test double.

No network, provider, manuscript, replayed model judgment or paid call is used.
The test double is a known-answer oracle, not a model measurement.
"""
import argparse
from copy import deepcopy
import itertools
import json
from pathlib import Path
import socket
import subprocess
from unittest.mock import patch

from rb3 import advice, highlights, locations, nextstep, pipeline, skim, story, protocol as p, trial
from rb3.engine import digest, encode, write

# The conclusion states one contribution again in other words.
AGAIN = "We also establish the calibration boundary for one sensor type."
CORES = [
    "We study missed short events in laboratory sensors.",
    "We introduce pulse-triggered sampling in laboratory sensors.",
    "We find lower response latency in laboratory sensors.",
    "We measure a power tradeoff in laboratory sensors.",
    "We establish a calibration boundary in laboratory sensors.",
    "We release an open circuit design for laboratory sensors.",
    "The released design describes the same laboratory sensor circuit.",
    "The sampling mechanism uses an event-driven wake circuit.",
]
COUNTS = [["full"]*3, ["full","full","part"], ["full","part","part"],
          ["full","part","part"], ["full","part","none"], ["part","part","none"],
          ["none"]*3, ["none"]*3]


def bi(s):
    return {"zh": "合成译文："+s, "en": s}


class TestDouble:
    spec = {"provider": "local-test-double", "model": "synthetic-oracle-v1", "version": "1", "effort": "medium"}
    def __init__(self, prefix="baseline", *, revised=False, peer=False, interrupt=None, extras=False):
        self.prefix, self.peer, self.revised, self.interrupt = prefix, peer, revised, interrupt
        # The two optional answers beside a read. Off unless asked for, so call counts stay those of the read.
        self.extras = extras
        self.calls, self.n = [], itertools.count(1)
        self.readers = {m: itertools.count() for m in ("quick", "full")}
        self.counts = deepcopy(COUNTS)
        if revised:
            self.counts[5][2] = "full"
        if peer:
            self.counts = [["full"]*3 for _ in CORES]
            self.counts[4] = ["full", "part", "part"]
            self.counts[5:] = [["none"]*3 for _ in self.counts[5:]]

    def retelling(self, n):
        clauses = []
        for i, core in enumerate(CORES):
            level = self.counts[i][n]
            if level == "full":
                clauses.append(core)
            elif level == "part":
                clauses.append(core.replace(" in laboratory sensors", "").replace(" for laboratory sensors", ""))
        return " ".join(clauses) + " This is a synthetic laboratory study created only to exercise a local report workflow, with no claim of empirical validity."

    def call(self, prompt, images, schema):
        instruction, raw = prompt.split("\nINPUT DATA\n", 1)
        packet = json.loads(raw)
        if schema == skim.PLAN_SCHEMA:
            name = "skim-plan"
            answer = {"units": [dict(text=s, label=f"合成贡献 {i}", quote=s) for i,s in enumerate(CORES,1)]}
        elif schema == skim.AUDIT_SCHEMA:
            name = "skim-audit"
            answer = {"units": [dict(text=s, label=f"合成贡献 {i}", quote=s, role="contribution", sources=[f"A{i}"], required=[], optional=[]) for i,s in enumerate(CORES,1)]}
        elif schema == trial.STRUCTURE_SCHEMA:
            name = "e8-structure"
            answer = dict(nodes=[],figures=[])
            for i,u in enumerate(packet["units"],1):
                target = {7:6,8:2}.get(i)
                if self.peer:
                    target={6:1,7:4,8:2}.get(i)
                answer["nodes"].append(dict(id=u["id"],relation="paraphrase" if target else "independent",target=f"A{target}" if target else "",name={"zh":f"合成贡献 {i}","en":f"Synthetic contribution {i}"},reason=bi("Synthetic known dependency annotation."),role=list(trial.ROLE)[min(3,(i-1)//2)],exhibits=[]))
        elif schema == trial.FIGURE_SCHEMA:
            name="e9-figures"
            answer=dict(figures=[dict(id=e["id"],role="compare",reason=bi("Synthetic comparative result chart.")) for e in packet["exhibits"]],
                        links=[dict(id=u["id"],exhibits=["F1"] if u["id"] in ("A3","A4") else []) for u in packet["units"]])
        elif schema == story.READ_SCHEMA:
            mode="quick" if "selected_sections" in packet else "full"
            n=next(self.readers[mode])
            name=f"story-{mode}-{n+1}"
            answer={"summary": self.retelling(n) if mode=="quick" else " ".join(CORES)+" This full retelling is synthetic and is used solely as a known-answer test fixture."}
        elif schema == trial.GRADE_SCHEMA:
            n=next(i for i in range(3) if self.retelling(i)==packet["summary"])
            name=f"e8-judge-{n+1}"
            answer={"checks":[]}
            for i,u in enumerate(packet["units"]):
                level=self.counts[i][n]
                quote=CORES[i] if level=="full" else CORES[i].replace(" in laboratory sensors", "").replace(" for laboratory sensors", "") if level=="part" else ""
                answer["checks"].append(dict(id=u["id"],level=level,quote=quote,why=bi("Known-answer test-double judgment; not a model result."),missing=[]))
        elif schema == story.PLAN_SCHEMA:
            name="story-plan"
            answer={"questions":[dict(id=f"Q{i+1}",answer=f"Synthetic question target {i+1}",page=1,source=CORES[i]) for i in range(5)]}
        elif schema == story.JUDGE_SCHEMA:
            name="question-judge"
            # Preserve exact quotations; missing means unmeasured idea in that summary.
            answer={"checks":[dict(id=q["id"],status="complete" if q["source"] in packet["summary"] else "omitted",quote=q["source"] if q["source"] in packet["summary"] else "",reason="合成五问判定。") for q in packet["questions"]]}
        elif schema == p.PLAN_SCHEMA:
            name="checklist"
            answer={"claims":[dict(label=f"合成图表主张{i}",direction=f"Synthetic finding {i}",metric="Synthetic before / after",condition="Synthetic laboratory only",page=1,source=CORES[i+1],exhibits=["F1"]) for i in (1,2)]}
        elif schema == p.READ_SCHEMA:
            name="figure-reader"
            answer=dict(statements=["Synthetic finding 1: controlled before / after comparison.","Synthetic finding 2: a laboratory-only demonstration."],unknowns=[])
        elif schema == p.JUDGE_SCHEMA:
            name="figure-judge"
            answer={"checks":[dict(id=c["id"],status="complete",direction_ok=True,metric_ok=True,condition_ok=True,indices=[i+1],reason="合成图表核验。",suggestion="") for i,c in enumerate(packet["claims"])]}
        elif schema == trial.TRANSLATE_SCHEMA:
            name="e8-language"
            answer={"items":[dict(id=r["id"],text={"zh":"合成译文 "+r["id"],"en":r["text"] if not any('\u3400'<=c<='\u9fff' for c in r["text"]) else "Synthetic translated diagnostic "+r["id"]}) for r in packet["items"]]}
        elif self.extras and schema == highlights.SCHEMA3:
            name="highlights"
            # One contribution is also stated outside the abstract, so the place counter is exercised.
            where=[(k,v) for k,v in packet["TEXT_AND_CAPTIONS"].items() if v["section"]=="Conclusion"]
            claims=packet["CLAIMS"]
            claim="A5" if "A5" in claims else None
            answer={"hits":[dict(id=claim,source=k,quote=AGAIN,kind="states") for k,v in where if claim and AGAIN in v["text"]][:1]}
            # and one passage that only supports it, for the lighter mark
            detail=next(((k,q) for k,v in packet["TEXT_AND_CAPTIONS"].items() if v["section"]=="Introduction"
                         for q in [" ".join(v["text"].split()[:8])] if len(v["text"].split())>=8),None)
            if claim and answer["hits"] and detail:
                answer["hits"].append(dict(id=claim,source=detail[0],quote=detail[1],kind="supports"))
        elif self.extras and schema == advice.SCHEMA:
            name="suggestions"
            home=lambda q:next(k for k,v in packet["TEXT"].items() if v["section"]=="Abstract" and q in v["text"])
            rows,group,size,paired,last=[],0,0,False,None
            for i,n in enumerate(packet["NODES"]):
                # One pair of neighbouring findings stands side by side, so the branch layout is exercised.
                join=bool(last) and not paired and size==1 and n["scored"] and last["scored"] and n["role"]==last["role"]=="finding"
                group,size,paired=(group,2,True) if join else (group+1,1,paired)
                rows.append(dict(id=n["id"],group=group,ask={"zh":"","en":""} if not i else {"zh":"接着是什么","en":"What comes next"}))
                last=n
            note=lambda key:dict(id=packet["OBSERVE"][key]["id"],text=bi("Synthetic observation: the sentence names one thing."))
            answer=dict(items=[dict(id=t["id"],kind="rewrite",source=home(t["abstract_sentence"]),original=t["abstract_sentence"],
                                    text="In this synthetic study, "+t["abstract_sentence"][0].lower()+t["abstract_sentence"][1:],
                                    why=bi("Synthetic suggestion: the setting comes first.")) for t in packet["TARGETS"]],
                        map=rows,easy=note("easy"),hard=note("hard")) if packet["OBSERVE"] else dict(items=[],map=rows,easy=dict(id="",text=bi("")),hard=dict(id="",text=bi("")))
        elif self.extras and schema == nextstep.SCHEMA:
            name="next-step"
            # What readers say now, the passage it resembles and one next thing to try, all copied from the input.
            told=packet["RETELLINGS"][0]["text"].split(". ")[0]+"."
            key,block=next((k,v) for k,v in packet["TEXT"].items() if v["section"]=="Conclusion")
            answer=dict(items=[dict(id=r["id"],said=told,source=key,passage=" ".join(block["text"].split()[:9]),
                                    cause={"zh":"可能是因为结论里的说法更短。","en":"Possibly because the conclusion puts it more briefly."},
                                    next=bi("Make the abstract and the conclusion state this the same way.")) for r in packet["ITEMS"]])
        else:
            raise AssertionError("Unexpected schema")
        self.calls.append((name,packet,len(images)))
        if self.interrupt==name:
            raise InterruptedError("Synthetic interrupted stage: "+name)
        return f"{self.prefix}-{next(self.n)}",answer


def prepare(root, *, revised=False, peer=False, label=None, columns=False, again=False):
    import pymupdf as fitz
    root=Path(root)
    pdf=root.with_suffix(".pdf")
    title=label or ("Synthetic matched timing study" if peer else "Synthetic timing study")
    with fitz.open() as doc:
        page=doc.new_page(width=612,height=792)
        page.insert_text((50,45),title,fontsize=16)
        page.insert_text((50,80),"Abstract",fontsize=13)
        if columns:
            for left,lines in ((50,CORES[:4]),(320,CORES[4:])):
                page.insert_textbox(fitz.Rect(left,105,left+240,270),"\n\n".join(lines),fontsize=9)
        else:
            for i,line in enumerate(CORES):
                page.insert_text((50,110+i*18),line,fontsize=10)
        page.insert_text((50,290),"1 Introduction",fontsize=13)
        page.insert_text((50,320),"Figure 1 shows the comparative results in this synthetic study.",fontsize=10)
        page=doc.new_page(width=612,height=792)
        page.insert_text((50,60),"2 Results",fontsize=13)
        page.insert_text((50,95),"This page is synthetic. Figure 1 shows a laboratory comparison.",fontsize=10)
        page.draw_rect(fitz.Rect(80,350,180,600),fill=(.2,.4,.7))
        page.draw_rect(fitz.Rect(280,450,380,600),fill=(.8,.4,.3))
        page.insert_text((55,635),"Figure 1: Synthetic before and after measurements.",fontsize=10)
        if revised:
            page.insert_text((55,660),"Added caption: the comparison concerns laboratory sensors only.",fontsize=10)
            insert=doc.new_page(width=612,height=792)
            insert.insert_text((50,60),"Supplemental synthetic control analysis newly inserted here.",fontsize=12)
        page=doc.new_page(width=612,height=792)
        page.insert_text((50,60),"3 Conclusion",fontsize=13)
        page.insert_text((50,100),"The synthetic study illustrates measurement and a calibration limit.",fontsize=10)
        if again:
            page.insert_text((50,118),AGAIN,fontsize=10)
        doc.save(pdf)
    return pipeline.prepare(pdf,root,main_end=4 if revised else 3,
        crops=[dict(id="F1",page=2,box=[50,330,540,685],caption="Figure 1: Synthetic before and after measurements.")])


def build(destination):
    dest=Path(destination)
    dest.mkdir(parents=True,exist_ok=False)
    # Catch accidental paid calls, remote APIs and subprocess-based providers.
    with patch.object(socket,"socket",side_effect=AssertionError("Offline demo network blocked")), patch.object(subprocess,"Popen",side_effect=AssertionError("Offline demo subprocess blocked")):
        for name,kw in (("original",{}),("revised",{"revised":True}),("peer",{"peer":True})):
            prepare(dest/(name+"-source"),columns=name=="peer",**kw)
            trial.execute(dest/(name+"-source"),dest/(name+"-run"),TestDouble(name,extras=True,**kw),
                previous=dest/"original-run" if name=="revised" else None,
                previous_source=dest/"original-source" if name=="revised" else None)
        prepare(dest/"full-source")
        trial.execute(dest/"full-source",dest/"full-run",TestDouble("full",extras=True),full=True)
        for name,label,revised in (("peer-two","Synthetic alternative timing study",False),("peer-three","Synthetic third timing study",True)):
            prepare(dest/(name+"-source"),label=label,revised=revised)
            trial.execute(dest/(name+"-source"),dest/(name+"-run"),TestDouble(name,revised=revised),extras=())
        prepare(dest/"full-peer-source",peer=True,columns=True)
        trial.execute(dest/"full-peer-source",dest/"full-peer-run",TestDouble("full-peer",peer=True,extras=True),full=True)
        args=dict(references=[dest/(name+"-run") for name in ("peer","peer-two","peer-three")],peer_sources=[dest/(name+"-source") for name in ("peer","peer-two","peer-three")])
        data=trial.assemble(dest/"revised-run",dest/"revised-source",previous_source=dest/"original-source",**args)
        trial.write_report(data,dest/"synthetic-reread.html")
        write(dest/"synthetic-reread.json",data)
        full_args=dict(references=[dest/"full-peer-run"],peer_sources=[dest/"full-peer-source"])
        for name,options in (("quick-only",args),("no-peer",{}),("full",full_args)):
            base="full" if name=="full" else "original"
            x=trial.assemble(dest/(base+"-run"),dest/(base+"-source"),**options)
            trial.write_report(x,dest/(name+".html"))
        failed=trial.assemble(dest/"original-run",dest/"original-source")
        failed["own"]["score"]=None
        failed["own"]["warnings"].append("Synthetic extraction failure, not a real manuscript measurement")
        failed["intake"].append(dict(key=True,zh="合成故障：关键图表缺失，不出分。",en="Synthetic failure: a key exhibit is missing; score withheld.",fix=bi("Inspect extraction and resume with identical settings.")))
        trial.write_report(failed,dest/"failed.html")
        # Explicit fault injection, not a genuine extraction or model failure.
        unresolved=trial.assemble(dest/"original-run",dest/"original-source")
        cell=unresolved["own"]["units"][0]["reads"][0]
        cell.update(level="unknown",sealed="unknown",s="unknown",v=None,q="",effectiveQ="")
        unresolved["own"]["score"]=None
        unresolved["intake"].append(dict(key=True,zh="人为构造的待复核状态；不是真实模型故障。",en="Injected unresolved-judgment fixture; not a genuine model failure.",fix=bi("Inspect the unresolved judgment.")))
        trial.write_report(unresolved,dest/"needs-review.html")
        for name,options in (("explicit-zh",dict(language="zh",conversation_language="en")),("conversation-zh",dict(conversation_language="zh"))):
            trial.write_report(trial.assemble(dest/"original-run",dest/"original-source",**options),dest/(name+".html"))
        escaped=trial.assemble(dest/"original-run",dest/"original-source")
        escaped["own"]["title"]='</script><img src=x onerror="window.unsafe=true">'
        trial.write_report(escaped,dest/"escaped.html")
    return dest


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",required=True,type=Path)
    print(build(ap.parse_args().out))
