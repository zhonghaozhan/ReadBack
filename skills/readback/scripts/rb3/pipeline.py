"""Run sealed independent observations and assess one reader per context."""

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import protocol as p
from . import story as s, skim
from .engine import check_safety, digest, encode, guarded_call, read, write


def load_input(folder):
    folder = Path(folder)
    doc = read(folder / "input.json")
    images = []
    for item in doc["exhibits"]:
        loc = (folder / item["image"]).resolve()
        if folder.resolve() not in loc.parents:
            raise ValueError("Exhibit path outside input directory")
        image = loc.read_bytes()
        if digest(image) != item["sha256"] or not image.startswith(
            b"\x89PNG\r\n\x1a\n"
        ):
            raise ValueError("Changed exhibit. Prepare a fresh input.")
        images.append(image)
    if digest(encode(doc)) != (folder / "input.sha256").read_text().strip():
        raise ValueError("Input changed. Prepare a fresh input.")
    return doc, images


def prepare(pdf, folder, *, main_end=None, crops=None, max_pages=60):
    import pymupdf

    from .extract import extract

    pdf = Path(pdf)
    folder = Path(folder)
    original = digest(pdf.read_bytes())
    doc = extract(pdf, folder, max_pages=max_pages, main_end=main_end, crops=crops)
    if original != digest(pdf.read_bytes()):
        raise ValueError("PDF changed during processing")
    doc["pdf_sha256"] = original
    doc["extractor"] = pymupdf.VersionBind
    doc["title"] = doc["title"] or "Untitled paper"
    for x in doc["exhibits"]:
        x["sha256"] = digest((folder / x["image"]).read_bytes())
    doc["review_boxes"] = [
        {k: x[k] for k in ("id", "page", "box", "caption")} for x in doc["exhibits"]
    ]
    write(folder / "boxes.json", doc["review_boxes"])
    # Local preview of the selected text only. Reads use the sealed input.json.
    with (folder / "quick.txt").open("x", encoding="utf-8") as preview:
        preview.write(doc["quick"])
    write(folder / "input.json", doc)
    (folder / "input.sha256").write_text(digest(encode(doc)) + "\n")
    # Not part of input.json or any scoring prompt. Preview failure is non-fatal.
    from . import page_index
    try:
        page_index.prepare(pdf, doc, folder)
    except (ValueError, RuntimeError, OSError, LookupError, OverflowError) as exc:
        import sys
        print(f"Page previews unavailable ({type(exc).__name__}).", file=sys.stderr)
    return doc


def eligible_input(doc):
    if not doc["exhibits"]:
        raise ValueError(
            "No usable figures or tables. Supply crop boxes before reading."
        )
    if not doc["pages"] or not any(x["text"].strip() for x in doc["pages"]):
        raise ValueError("No searchable text. Supply an OCR copy.")
    if not doc["quick"].strip() or "·" not in doc["quick"]:
        raise ValueError(
            "Quick Read could not locate abstract, introduction or conclusion."
        )
    if any(w.startswith("Only ") and "pages processed" in w for w in doc["warnings"]):
        raise ValueError(
            "Full Read cannot use a truncated document. Increase --max-pages."
        )
    if len(doc["exhibits"]) > 24 or sum(len(x["text"]) for x in doc["pages"]) > 320000:
        raise ValueError(
            "Input exceeds alpha limits (24 exhibits, 320000 characters). No partial score."
        )


def step(root, name, instruction, packet, images, schema, engine, validate, quiet=False):
    from . import meaning
    check_safety(root)
    folder = root / "steps" / name
    folder.mkdir(parents=True, exist_ok=True)
    if instruction == meaning.JUDGEP:
        if images or schema != meaning.SCHEMA:
            raise ValueError("Main-idea checks take text only")
        prompt = meaning.prompt(skim.BASE, packet)
    elif instruction == skim.SUMMARY:
        prompt = skim.BASE + instruction + "\nINPUT DATA\n" + encode(packet).decode()
    else:
        prompt = p.prompt(instruction, packet)
    # Cache only within this run and only for the same model, prompt, images and schema.
    sig = digest(encode([engine.spec, prompt, [digest(x) for x in images], schema]))
    seal = folder / "observation.json"
    if seal.exists():
        record = read(seal)
        if record["input"] != sig or record["sha256"] != digest(
            encode(record["answer"])
        ):
            raise ValueError(
                name + " is stale or changed. Use a fresh output directory."
            )
        return validate(record["answer"])
    rejected = folder / "rejected.json"
    if rejected.exists():
        raise ValueError(name + " failed validation earlier. Start a fresh run.")
    if not quiet:
        print("ReadBack · " + name, flush=True)
    planner = name in ("checklist", "story-plan", "skim-plan", "skim-audit")

    def mend(exc):
        hint = ("\nCopy short quotes verbatim from the abstract. " if name in ("skim-plan", "skim-audit") else
                "\nPrevious checklist failed validation. Copy short page quotes verbatim and use only supplied exhibit IDs. ")
        return p.prompt(instruction + hint + str(exc), packet)

    # A host reader (rb3/host.py) answers between runs and validates before it hands over.
    take = getattr(engine, "take", None)
    sid, out = (take(name, prompt, images, schema, validate, mend if planner else None) if take
                else guarded_call(engine, root, prompt, images, schema))
    # Never retry a first reading just to improve it. A planner can repair invalid anchors.
    try:
        obj = validate(out)
    except (KeyError, ValueError, TypeError) as exc:
        if not planner:
            write(rejected, dict(context=sid, answer=out, input=sig))
            raise ValueError(
                name + " failed validation. No score. " + str(exc)
            ) from exc
        invalid = folder / "invalid.json"
        attempt = 1
        while invalid.exists():
            attempt += 1
            invalid = folder / f"invalid-{attempt}.json"
        write(invalid, dict(context=sid, answer=out))
        sid, out = guarded_call(engine, root, mend(exc), images, schema)
        obj = validate(out)
    write(seal, dict(input=sig, context=sid, answer=out, sha256=digest(encode(out))))
    return obj


def load_run(root):
    root = Path(root)
    record = read(root / "run.json")
    if digest(encode(record)) != (root / "run.sha256").read_text().strip():
        raise ValueError("Saved report changed. Rebuild from its original run.")
    files = record["proof"]
    for name, h in files.items():
        if not re.fullmatch(
            r"checklist|(?:read|check)-(?:visual|quick|full)", name
        ) and (
            "story" not in record
            or not re.fullmatch(
                r"story-plan|skim-plan|skim-audit|main-ideas|mention-[123]|(?:story|judge|zh)-(?:quick|full)-[123]",
                name,
            )
        ):
            raise ValueError("Unexpected step")
        if digest((root / "steps" / name / "observation.json").read_bytes()) != h:
            raise ValueError("Saved transcript changed.")
    if "story" in record:
        if record["protocol"] == skim.PROTOCOL and record["replay"]:
            expected = read(root / "settings.json").get("locked_skim")
            if digest(encode(record["replay"]["skim"])) != expected:
                raise ValueError("Locked contribution checklist or baseline changed")
        s.verify(root, record)
    return record


def locked_claims(previous, doc):
    """No silent remapping of changed assertions between versions."""
    claims = []
    for old in previous["claims"]:
        c = {
            k: old[k]
            for k in (
                "id",
                "label",
                "direction",
                "metric",
                "condition",
                "source",
                "page",
                "exhibits",
            )
        }
        matches = [
            page["page"] for page in p.pages_text(doc) if c["source"] in page["text"]
        ]
        if c["page"] not in matches:
            if len(matches) != 1:
                raise ValueError(
                    "Source changed or ambiguous for "
                    + c["id"]
                    + ". Run a new baseline instead."
                )
            c["page"] = matches[0]
        claims.append(c)
    return p.check_plan({"claims": claims}, doc)


def summary(run, with_claims=False):
    out = dict(
        title=run["title"],
        score=run["score"],
        counts={m["id"]: [m["complete"], m["total"]] for m in run["modes"]},
    )
    if with_claims and "story" in run:
        out.update(story=run["story"], evidence_score=run["evidence_score"])
    if with_claims and "skim" in run:
        out["skim"] = run["skim"]
    if with_claims:
        out["claims"] = run["claims"]
    return out


def execute(
    source,
    root,
    engine,
    *,
    previous=None,
    additions=None,
    forum="",
    workers=3,
    resume=False,
    embedded=False,
    story=False,
):
    source = Path(source)
    root = Path(root)
    check_safety(root)
    doc, images = load_input(source)
    eligible_input(doc)
    additions = additions or {}
    if forum and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", forum):
        raise ValueError("Use a forum ID, not a URL")
    for k, v in additions.items():
        if k not in {e["id"] for e in doc["exhibits"]}:
            raise ValueError("Unknown exhibit " + k)
        p.text(v, 1000)
    locked = None
    modern = story == "skim"
    active = skim if modern else s if story else p
    protocol = active.fingerprint(engine.spec)
    questions = None
    old = load_run(previous) if previous else None
    if old:
        if old["fingerprint"] != protocol:
            raise ValueError("Replay requires the same model, CLI and protocol.")
        if not engine.spec.get("model"):
            raise ValueError("Replay requires an explicitly pinned model on both runs.")
        if old["additions"] and old["pdf"] == doc["pdf_sha256"] and not additions:
            raise ValueError(
                "Prior run used simulated additions. Pass the desired complete caption overlay again."
            )
        if forum and old["forum"] and forum != old["forum"]:
            raise ValueError("Replay cannot switch forum IDs.")
        forum = forum or old["forum"]
        locked = locked_claims(old, doc)
        if story:
            questions = s.plan({"questions": old["story"]["items"]}, doc, replay=True)
    if modern:
        abstract = skim.abstract_text(doc)
        topics = skim.locked_topics(old, abstract)
    if additions:
        if not old:
            raise ValueError("Simulations require a locked baseline")
        from .captions import simulate

        images = simulate(doc, images, additions)
    settings = dict(
        input=digest(encode(doc)),
        protocol=protocol,
        forum=forum,
        additions=additions,
        previous=digest(encode(old)) if old else None,
    )
    if modern and old:
        settings["locked_skim"] = digest(encode(old["skim"]))
    if resume:
        if settings != read(root / "settings.json") or (root / "run.json").exists():
            raise ValueError(
                "Resume only an unfinished run with identical inputs and settings."
            )
    else:
        if not embedded:
            root.mkdir(mode=0o700, parents=True, exist_ok=False)
        elif source.resolve() != (root / "input").resolve():
            raise ValueError("Expected embedded input")
        write(root / "settings.json", settings)

    for item, image in zip(doc["exhibits"], images):
        key = item["id"]
        if key not in additions:
            continue
        if not re.fullmatch(r"[FT][1-9][0-9]{0,2}", key):
            raise ValueError("Invalid exhibit ID")
        copy = root / (key + ".png")
        if resume and copy.exists():
            if copy.read_bytes() != image:
                raise ValueError("Caption rendering changed since the interrupted run.")
        else:
            with copy.open("xb") as stream:
                stream.write(image)

    if modern and topics is None:
        def plan_step(name, instruction, payload, schema, validate):
            return step(root, name, instruction, payload, [], schema, engine, validate)

        topics = skim.checklist(abstract, plan_step)
    if story:
        coverage = s.collect(
            root, doc, images, engine, workers, step, questions, english=modern
        )
        if modern:
            retention = skim.collect(
                root, abstract, coverage, engine, workers, step, topics
            )

    def observe(mode):
        return step(
            root,
            "read-" + mode,
            p.READERS[mode],
            p.packet(doc, mode),
            images,
            p.READ_SCHEMA,
            engine,
            p.check_reader,
        )

    def plan():
        return step(
            root,
            "checklist",
            p.PLAN,
            p.packet(doc, "full"),
            images,
            p.PLAN_SCHEMA,
            engine,
            lambda ans: p.check_plan(ans, doc),
        )

    # The checklist is never exposed to any of the free readers.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        target = pool.submit(plan) if locked is None else None
        tasks = {m: pool.submit(observe, m) for m in p.MODES}
        claims = target.result() if target else locked
        readers = {m: t.result() for m, t in tasks.items()}

    # All first answers are sealed before any assessor can see them.
    def assess(mode):
        return step(
            root,
            "check-" + mode,
            p.JUDGE,
            dict(
                claims=claims,
                reader=readers[mode],
                reference=p.packet(doc, "full"),
            ),
            images,
            p.JUDGE_SCHEMA,
            engine,
            lambda r: p.check_judge(r, claims, readers[mode]),
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        judgments = dict(zip(p.MODES, pool.map(assess, p.MODES)))
    steps = sorted((root / "steps").glob("*/observation.json"))
    ids = [read(f)["context"] for f in steps]
    extra = len(skim.extra_steps(abstract, old)) if modern else 0
    if (
        len(ids) != (6 if old else 7) + ((12 if old else 13) if story else 0) + extra
        or not all(ids)
        or len(set(ids)) != len(ids)
        or (old and set(ids) & set(old["contexts"]))
    ):
        raise ValueError("Fresh contexts not established. No score.")
    result = p.aggregate(claims, readers, judgments)
    if story:
        result.update(
            evidence_score=result["score"], score=coverage["score"], story=coverage
        )
    warnings = list(doc["warnings"])
    if modern:
        result.update(skim=retention, score=retention["score"])
        if not abstract:
            warnings.append("Quick Read missing sections: Abstract")
    if any(
        w.startswith(("Quick Read missing sections:", "Duplicate caption "))
        or w.endswith("needs a manual box")
        for w in warnings
    ):
        # Keep all observations, but do not silently compare unequal reading inputs.
        result["score"] = None
        if modern:
            retention["score"] = None
        if story:
            result["evidence_score"] = coverage["score"] = None
        warnings.append("阅读材料可能不完整。保留分项观察，暂不计算总分或同行排名。")
    warnings.append(
        "贡献传达分仅统计三次模型速读中传达的本文贡献。纯背景与展望不计。五问与图表单列，不预测录用。"
        if modern
        else "主分数来自三份独立模型速读摘要。全文摘要用于对照，图表诊断单独计算。未由作者确认，不预测录用。"
        if story
        else "实验分数基于模型选出的图表相关主张，每种读法仅一次独立复述。未由作者确认，不衡量录用概率。"
    )
    if additions:
        warnings.append(
            "模拟文字已绘入对应图表的阅读副本。原 PDF 未改，实际排版效果可能不同。"
        )
    if old:
        warnings.append(
            "沿用上一版核对项，独立重读。分数变化可能来自阅读波动或稿件差异，不能推断因果。"
        )
    if not engine.spec.get("model"):
        warnings.append("使用本机 Codex 的默认模型，版本未固定，不参与跨稿排名或复测。")
    result.update(
        title=doc["title"],
        version=active.VERSION,
        protocol=active.PROTOCOL,
        fingerprint=protocol,
        model=engine.spec["model"] or "Codex · 默认模型",
        engine=engine.spec,
        forum=forum,
        pdf=doc["pdf_sha256"],
        input=settings["input"],
        additions=additions,
        contexts=ids,
        reader_images=[digest(image) for image in images],
        proof={f.parent.name: digest(f.read_bytes()) for f in steps},
        replay=summary(old, True) if old else None,
        warnings=warnings,
    )
    write(root / "run.json", result)
    (root / "run.sha256").write_text(digest(encode(result)) + "\n")
    return result
