"""Unweighted diagnostic views and conserved contribution flow, never a new score."""

WEIGHTS = {"complete": 1, "partial": .5, "omitted": 0, "error": 0}


def probes(paper):
    """Post-hoc skim coverage and isolated figures; percentages, never a main score."""
    def tally(cells):
        if not cells or any(r.get("status") not in WEIGHTS for r in cells):
            return None
        n=sum(WEIGHTS[r["status"]] for r in cells)
        return dict(n=n,of=len(cells),full=sum(r["status"]=="complete" for r in cells),
                    part=sum(r["status"]=="partial" for r in cells),v=100*n/len(cells))
    rows=paper.get("story",[])
    five=tally([r for q in rows for r in q.get("quick",[])]) if len(rows)==5 and all(len(q.get("quick",[]))==3 for q in rows) else None
    figures=[c.get("checks",{}).get("visual",{}) for c in paper.get("claims",[])]
    return dict(five=five,figs=tally(figures))


def dimensions(paper):
    def metric(n, of):
        return dict(n=n, of=of, v=10*n/of) if of else None
    def question(indices):
        rows = paper.get("story", [])
        if len(rows) != 5:
            return None
        groups = [rows[i].get("quick", []) for i in indices]
        if any(len(g) != 3 for g in groups):
            return None
        cells = [r for g in groups for r in g]
        if any(r.get("status") not in WEIGHTS for r in cells):
            return None
        return metric(sum(WEIGHTS[r["status"]] for r in cells), len(cells))
    claims = paper.get("claims", [])
    visual = [c.get("checks", {}).get("visual", {}).get("status") for c in claims]
    figs = metric(sum(WEIGHTS.get(v, 0) for v in visual), len(visual)) if visual and all(v in WEIGHTS for v in visual) else None
    rows = paper.get("spine", [])
    near = None
    if rows and all(isinstance(r.get("bodyRefs"), list) and r.get("bodyRefsComplete", True) for r in rows):
        locations = {f: r["page"] for r in rows for f in r["show"]}
        refs = [(r["page"], f) for r in rows for f in r["bodyRefs"]]
        if all(f in locations for _, f in refs):
            near = metric(sum(abs(locations[f]-page) <= 1 for page, f in refs), len(refs))
    z = paper.get("score")
    return dict(contrib=dict(n=z["got"], of=z["of"], v=z["raw"]) if z else None,
                five=question([0,1,2,3,4]), method=question([0,1]), claim=question([2,3]),
                scope=question([4]), figs=figs, near=near)


def wear(paper):
    z = paper.get("score")
    if z is None:
        return None
    return dict(of=z["of"], kept=z["got"], lost=z["of"]-z["got"],
                partialLoss=.5*z["n"]["part"], absentLoss=z["n"]["none"]+z["n"]["reversed"])
