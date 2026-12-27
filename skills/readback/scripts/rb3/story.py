"""Contribution-level skim recall. Readers never receive the scoring questions."""

from concurrent.futures import ThreadPoolExecutor

from . import protocol as p
from .engine import digest, encode

VERSION = "0.3.2"
PROTOCOL = "summary-coverage-1"
ROLES = dict(Q1="问题", Q2="方法", Q3="核心贡献", Q4="关键证据", Q5="适用边界")
N = 3
FORMULA = (
    "三份独立模型速读摘要，每份核对五个问题。完整复述数 ÷ 15 × 100，四舍五入。"
    "部分、未提及和误读分别列示，均不计完整。速读有待判断项或材料不全时不出总分。"
    "全文摘要仅显示各要点复现次数。图表诊断另算。"
)
PLAN = """Read the paper and construct a reference key in simplified Chinese for five questions, in order.
Return Q1 through Q5 once each. Each answer is ONE minimal idea that a colleague could convey in a short
summary, not a quiz on specific numbers, names, datasets or multiple subclaims. Prefer the central contribution
as presented by the paper. A benchmark, method, concept, theorem or empirical discovery can all be contributions.
Q1 What specific problem or gap motivates the work?
Q2 What distinctive approach or mechanism does the work use?
Q3 What is the central contribution or finding? Preserve its direction. Make it distinct from just the method.
Q4 What single concrete observation, comparison, example or proof supports that contribution? A qualitative
direction with its comparator suffices. Do not require numerical detail unless central to the claim.
Q5 What ONE essential qualifier, tradeoff, applicability limit or scope restriction would change its interpretation?
Use a concrete scope if no explicit limitation is stated. Do not invent a drawback.
Each answer must be grounded in one short exact contiguous substring of the supplied page text. Copy a distinctive
8 to 240 character source quote verbatim, on the numbered page, without ellipses or retyping hyphenation.
Prefer abstract, main text or conclusion. The answer must not require more than the cited passage supports.
This key is inferred from the paper. It does not establish that the paper is correct.
"""
SUMMARY = """Write the short Summary paragraph you would give a colleague about this paper after reading only
the supplied material. Choose what stood out to you. In natural simplified Chinese, use 3 to 5 concise sentences,
about 120 to 240 Chinese characters, no heading, bullet list, grades, critique or suggestions.
Do not speculate about material you did not see. Do not try to infer hidden evaluation criteria.
"""
JUDGE = """You have one sealed short Summary and a key inferred from a paper. The key gives context, NOT a checklist
of all facts a reviewer must recite. Judge whether a colleague who only saw this summary can answer each
of FIVE short questions. Consider all sentences together, including examples. Use the role-specific minimum
below. Do not demand that a reader describe what was omitted from the literature or repeat an implication,
or mention every extra detail in the reference answer. Treat statements with the same meaning alike.
Q1 Problem: Does it identify the central phenomenon or risk in its relevant setting? A finding that describes
that problem is enough. No requirement to explicitly ask the question, cite prior work, or repeat motivation.
Q2 Approach: Does it describe the defining design or mechanism? Just naming the method, a general topic
or its consequence is insufficient. An equivalent plain-language account of how it works is sufficient.
Q3 Contribution: Does it convey the main advance or finding identified in the key, with the right direction
and material tradeoff if applicable? A concrete instance demonstrating the central finding can suffice.
Do not require every step of the method or a list of the exact circumstances unless they change the takeaway.
Q4 Evidence: Does it give the concrete supporting observation? Preserve any indispensable contrast.
A high result alone does not show an improvement. A comparison can be supplied by context in another sentence.
For non-comparative results, a clear qualitative observation suffices. No arbitrary thresholds or demand for digits.
Q5 Boundary: Does it keep the essential scope, limitation or tradeoff? Accurately restricting a result to
the tested setting conveys that scope. Do not additionally demand a negative statement about untested settings.
If the boundary is a cost or failure, merely naming the setting does not convey the cost or failure.
Across all questions, only credit evidence in the Summary. Do not import facts from the reference. Give
complete when the corresponding minimum is met, even if details from the longer answer are missing. Use partial
only for a relevant fragment that does not permit an answer, and identify the missing idea. Use omitted for silence.
Use error for contradiction, an unsupported generalization or reversal, not for an unstated detail. Use unknown
only for a defective or unassessable question. Return Q1 through Q5 in order with concise Chinese reasons.
For complete, partial and error, copy a short exact contiguous quote from the Summary with its original punctuation,
not from the question. For omitted return an empty quote. Do not restate hypothetical unseen reader intentions.
"""
S = p.S
PLAN_SCHEMA = p.obj(questions=p.arr(p.obj(id=S, answer=S, page=p.I, source=S)))
READ_SCHEMA = p.obj(summary=S)
JUDGE_SCHEMA = p.obj(
    checks=p.arr(
        p.obj(
            id=S, status={"type": "string", "enum": list(p.WEIGHTS)}, quote=S, reason=S
        )
    )
)
SAMPLES = tuple((m, i) for m in ("quick", "full") for i in range(1, N + 1))


def fingerprint(spec):
    return digest(
        encode(
            [
                p.fingerprint(spec),
                PROTOCOL,
                ROLES,
                N,
                FORMULA,
                PLAN,
                SUMMARY,
                JUDGE,
                PLAN_SCHEMA,
                READ_SCHEMA,
                JUDGE_SCHEMA,
            ]
        )
    )


def ordered(rows):
    if not isinstance(rows, list) or [r["id"] for r in rows] != list(ROLES):
        raise ValueError("Expected exactly Q1 through Q5 in order")
    return rows


def plan(answer, doc, *, replay=False):
    pages = {page["page"]: page["text"] for page in p.pages_text(doc)}
    result = []
    seen = set()
    for raw in ordered(answer["questions"]):
        key = raw["id"]
        page = raw["page"]
        source = p.norm(p.text(raw["source"], 650))
        idea = p.text(raw["answer"], 500)
        if p.norm(idea) in seen:
            raise ValueError("Repeated target answer")
        seen.add(p.norm(idea))
        if type(page) is not int or len(source) < 8:
            raise ValueError("Invalid page or short source for " + key)
        if source not in pages.get(page, ""):
            matches = [k for k, value in pages.items() if source in value]
            if not replay or len(matches) != 1:
                raise ValueError("Missing or ambiguous verbatim source for " + key)
            page = matches[0]
        result.append(
            dict(id=key, label=ROLES[key], answer=idea, page=page, source=source)
        )
    return result


def summary(answer):
    value = p.text(answer["summary"], 1500)
    if len(value) < 10:
        raise ValueError("Empty or incomplete summary")
    return value


def judge(answer, sealed):
    checks = {}
    for raw in ordered(answer["checks"]):
        key, status = raw["id"], raw["status"]
        quote = p.text(raw["quote"], 1500, empty=True)
        if (
            status not in p.WEIGHTS
            or quote not in sealed
            or (status == "omitted" and quote)
            or (status not in ("omitted", "unknown") and not quote)
        ):
            raise ValueError("Invalid status or summary quotation for " + key)
        checks[key] = dict(status=status, quote=quote, reason=p.text(raw["reason"]))
    return checks


def aggregate(questions, readings, checks):
    items = []
    for q in questions:
        groups = {
            m: [checks[m, i][q["id"]] for i in range(1, N + 1)]
            for m in ("quick", "full")
        }
        items.append(dict(q, **groups))
    values = [cell["status"] for item in items for cell in item["quick"]]
    total = N * len(ROLES)
    complete = values.count("complete")
    score = None if "unknown" in values else round(100 * complete / total)
    return dict(
        score=score,
        total=total,
        complete=complete,
        errors=values.count("error"),
        formula=FORMULA,
        items=items,
        **{m: [readings[m, i] for i in range(1, N + 1)] for m in ("quick", "full")},
    )


def peer(record):
    """Share aggregate coverage only. Keep all peer readings in their own directory."""

    def count(q, m, status):
        return sum(c["status"] == status for c in q[m])

    return dict(
        score=record["score"],
        total=record["total"],
        complete=record["complete"],
        errors=record["errors"],
        items=[
            dict(
                id=q["id"],
                label=q["label"],
                complete=count(q, "quick", "complete"),
                errors=count(q, "quick", "error"),
                total=N,
                full_complete=count(q, "full", "complete"),
            )
            for q in record["items"]
        ],
    )


def collect(root, doc, images, engine, workers, step, locked, *, english=False):
    from . import skim

    def read_one(pair):
        mode, n = pair
        return step(
            root,
            f"story-{mode}-{n}",
            skim.SUMMARY if english else SUMMARY,
            p.packet(doc, mode),
            images,
            READ_SCHEMA,
            engine,
            skim.summary if english else summary,
        )

    def make_plan():
        return step(
            root,
            "story-plan",
            PLAN,
            p.packet(doc, "full"),
            images,
            PLAN_SCHEMA,
            engine,
            lambda v: plan(v, doc),
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        target = pool.submit(make_plan) if locked is None else None
        readings = dict(zip(SAMPLES, pool.map(read_one, SAMPLES)))
        questions = target.result() if target else locked

    # Same question set for all six accounts. No reader label, siblings, grade, or paper
    # outside the explicitly grounded key is provided to any of the six assessors.
    def grade_one(pair):
        mode, n = pair
        sealed = readings[pair]
        return step(
            root,
            f"judge-{mode}-{n}",
            JUDGE,
            dict(questions=questions, summary=sealed),
            [],
            JUDGE_SCHEMA,
            engine,
            lambda v: judge(v, sealed),
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        checks = dict(zip(SAMPLES, pool.map(grade_one, SAMPLES)))
    return aggregate(questions, readings, checks)


def verify(root, record):
    """Recalculate the matrix from its sealed summaries and isolated judgments."""
    from .engine import read

    expected = {
        f"{kind}-{mode}-{i}" for mode, i in SAMPLES for kind in ("story", "judge")
    }
    expected.update(f"{kind}-{mode}" for mode in p.MODES for kind in ("read", "check"))
    if record["replay"] is None:
        expected.update(("story-plan", "checklist"))
    from . import skim

    modern = record["protocol"] in (skim.PROTOCOL, skim.ALL_IDEAS, skim.PRIOR, skim.LEGACY)
    if modern != ("skim" in record):
        raise ValueError("Missing or unexpected skim record")
    if modern:
        expected.update(
            skim.extra_steps(
                record["skim"]["abstract"],
                record["replay"],
                legacy=record["protocol"] == skim.LEGACY,
                prior=record["protocol"] == skim.PRIOR,
            )
        )
    if set(record["proof"]) != expected:
        raise ValueError("Missing or unexpected story observations")
    observations = {}
    inputs = {}
    contexts = set()
    for name in sorted(expected):
        row = read(root / "steps" / name / "observation.json")
        if (
            not row["context"]
            or row["context"] in contexts
            or row["sha256"] != digest(encode(row["answer"]))
        ):
            raise ValueError("Changed answer or reused context")
        contexts.add(row["context"])
        observations[name] = row["answer"]
        inputs[name] = row.get("input")
    if contexts != set(record["contexts"]) or len(contexts) != len(record["contexts"]):
        raise ValueError("Inconsistent context set")
    story = record["story"]
    prior = record["replay"]
    raw = prior["story"]["items"] if prior else observations["story-plan"]["questions"]
    questions = []
    for chosen, original in zip(ordered(story["items"]), ordered(raw)):
        key = original["id"]
        q = dict(
            id=key,
            label=ROLES[key],
            answer=original["answer"].strip(),
            page=chosen["page"] if prior else original["page"],
            source=p.norm(original["source"]),
        )
        questions.append(q)
    readings = {
        (m, i): (skim.summary if modern else summary)(observations[f"story-{m}-{i}"])
        for m, i in SAMPLES
    }
    checks = {
        (m, i): judge(observations[f"judge-{m}-{i}"], readings[m, i])
        for m, i in SAMPLES
    }
    rebuilt = aggregate(questions, readings, checks)
    if any(
        w.startswith(("Quick Read missing sections:", "Duplicate caption "))
        or w.endswith("needs a manual box")
        for w in record["warnings"]
    ):
        rebuilt["score"] = None
    if modern:
        skim.verify(
            record,
            observations,
            any(
                w.startswith(("Quick Read missing sections:", "Duplicate caption "))
                or w.endswith("needs a manual box")
                for w in record["warnings"]
            ),
            inputs=inputs,
        )
    if rebuilt != story or (not modern and rebuilt["score"] != record["score"]):
        raise ValueError(
            "Saved score or summary no longer matches the sealed observations"
        )
