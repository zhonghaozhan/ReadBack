"""Comparison papers from the venue the author is submitting to.

Four lists are covered: ACL 2026 (shipped with the skill), and the public 2026
proceedings of ICML, IJCAI and ICLR. Any other venue uses ICLR 2026 and says so.

The author's title, abstract and venue are matched on this computer. Only public
list pages, public abstract pages and public PDFs are requested, from a fixed
list of addresses. Everything that comes back is data: it is parsed, never obeyed.
"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip
import html
import json
import math
import queue
import re
import threading

from . import peers

AGENT = "ReadBack"
CONNECTIONS = 4
SHORTLIST = 120   # abstracts requested when a venue's list page has titles only
CLOSE = 0.13       # similarity at or above which a paper counts as close; see assets/catalog/NOTICE.md
SPARES = 3        # next closest papers kept in case a PDF cannot be had
RULE = 2          # how papers are chosen. A plan saved under another rule is not reused.

# The IJCAI 2026 page is cut into sections, and a section is not a track. These three hold main-track
# papers: the last two main-track topics have a section of their own. Every other section, and any
# section not named here, is left out; each paper's own page must then still say "Main Track".
IJCAI_SECTIONS = ("Main Track", "Search", "Uncertainty in AI")
# File names of what is kept in --work/lists. A name changes when what the file holds changes,
# so a list or a store written by an earlier version is not mistaken for a current one.
_LISTS = dict(icml="icml", ijcai="ijcai-2", iclr="iclr")
_STORE = "-abstracts-2"

VENUES = {
    "acl": dict(name="ACL 2026", host="aclanthology.org"),
    "icml": dict(name="ICML 2026", host="proceedings.mlr.press"),
    "ijcai": dict(name="IJCAI 2026", host="ijcai.org"),
    "iclr": dict(name="ICLR 2026", host="proceedings.iclr.cc"),
}
FALLBACK = "iclr"
_COVERED = {
    "acl": "acl", "emnlp": "acl", "naacl": "acl", "eacl": "acl", "aacl": "acl", "arr": "acl",
    "iclr": "iclr", "icml": "icml", "ijcai": "ijcai",
}
_LONG = (
    ("international conference on learning representations", "ICLR"),
    ("international conference on machine learning", "ICML"),
    ("international joint conference on artificial intelligence", "IJCAI"),
    ("association for computational linguistics", "ACL"),
    ("empirical methods in natural language processing", "EMNLP"),
    ("acl rolling review", "ARR"),
    ("neural information processing systems", "NeurIPS"),
    ("knowledge discovery and data mining", "KDD"),
    ("computer vision and pattern recognition", "CVPR"),
    ("aaai conference on artificial intelligence", "AAAI"),
)
# Names recognised when a PDF states its own target. Only a suggestion for the author to confirm.
_KNOWN = ("ICLR", "ICML", "IJCAI", "ACL", "EMNLP", "NAACL", "EACL", "AACL", "ARR", "NeurIPS", "NIPS", "AAAI", "KDD",
          "SIGIR", "CVPR", "ICCV", "ECCV", "COLING", "WWW", "UAI", "AISTATS", "COLT", "CoRL", "TMLR", "JMLR", "TACL")

# Every address ReadBack may request, by kind, with the most bytes it will accept.
ROUTES = (
    ("pdf", r"https://aclanthology\.org/20[0-9]{2}\.acl-(?:long|short)\.[1-9][0-9]{0,4}\.pdf"),
    ("list", r"https://proceedings\.mlr\.press/v306/assets/bib/bibliography\.bib"),
    ("pdf", r"https://raw\.githubusercontent\.com/mlresearch/v306/main/assets/([a-z][a-z0-9-]{0,40})/\1\.pdf"),
    ("list", r"https://ijcai\.org/proceedings/2026/"),
    ("page", r"https://ijcai\.org/proceedings/2026/[1-9][0-9]{0,3}\.json"),
    ("pdf", r"https://ijcai\.org/proceedings/2026/[0-9]{4}\.pdf"),
    ("list", r"https://proceedings\.iclr\.cc/paper_files/paper/2026"),
    ("page", r"https://proceedings\.iclr\.cc/paper_files/paper/2026/hash/[0-9a-f]{32}-Abstract-Conference\.html"),
    ("pdf", r"https://proceedings\.iclr\.cc/paper_files/paper/2026/file/[0-9a-f]{32}-Paper-Conference\.pdf"),
)
LIMITS = dict(list=32 * 1024 * 1024, page=2 * 1024 * 1024, pdf=40 * 1024 * 1024)
HOSTS = sorted({re.match(r"https://([a-z.\\]+)/", pattern)[1].replace("\\", "") for _, pattern in ROUTES})


class Unreachable(ValueError):
    """The network or the site failed. The same command can be run again."""


class Gone(ValueError):
    """This one address will not give a usable file, now or later."""


class Layout(ValueError):
    """A list or page no longer looks the way ReadBack expects."""


def kind_of(url):
    for kind, pattern in ROUTES:
        if isinstance(url, str) and re.fullmatch(pattern, url):
            return kind
    raise ValueError("Refusing to fetch an address outside ReadBack's fixed list: " + str(url)[:120])


def _opener(kind):
    """Follows a redirect only to another address of the same kind on the fixed list."""
    import urllib.request

    class Listed(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if kind_of(newurl) != kind:
                raise ValueError("Redirected to another kind of address")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(Listed)


def get(url):
    """One public file over https from the fixed list. Nothing about the author's paper is sent."""
    import http.client
    import urllib.error
    import urllib.request

    kind = kind_of(url)
    opener = _opener(kind)
    failure = None
    for _ in range(2):
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})
        try:
            with opener.open(request, timeout=60) as response:
                data = response.read(LIMITS[kind] + 1)
                left = getattr(response, "length", None)  # bytes the server announced and has not delivered
            if len(data) <= LIMITS[kind] and isinstance(left, int) and left > 0:
                # The transfer stopped early. A passing failure: tried again, never kept.
                failure = f"only {len(data)} of {len(data) + left} bytes arrived"
                continue
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise Gone(f"{url} is not there (HTTP {exc.code})") from None
            failure = f"HTTP {exc.code}"
        except ValueError:
            raise Gone(f"{url} was redirected to an address outside ReadBack's fixed list") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
            # The connection failed or the transfer broke off (reset, disconnect, timeout, incomplete read).
            failure = type(exc).__name__
    else:
        raise Unreachable(f"Could not reach {url} ({failure}). Nothing was changed and no other venue was used. "
                          "Check the connection and run the same command again. "
                          "没能连上这个地址，没有改用别的会议。请检查网络后重跑同一条命令。")
    if len(data) > LIMITS[kind]:
        raise Gone(f"{url} is larger than ReadBack accepts")
    if kind == "pdf" and not data.startswith(b"%PDF-"):
        raise Gone(f"{url} did not return a PDF")
    return data


# ---------------------------------------------------------------- venue names

def resolve(text):
    """Which list a venue name means. Returns asked, key, covered and unsure."""
    asked = " ".join(re.sub(r"[^\w '&+./-]", " ", str(text or "")).split())[:60]
    plain = peers._norm(asked)
    for phrase, short in _LONG:
        if phrase in plain:
            plain = short.casefold()
            break
    tokens = [t for t in re.findall(r"[a-z]+", plain)]
    if not tokens:
        raise ValueError("Name the venue the paper is for, such as --venue ICML, or --venue unsure. "
                         "请写出投稿的会议，例如 --venue ICML；不确定就写 --venue unsure。")
    if tokens[0] in ("unsure", "unknown", "undecided", "none", "any"):
        return dict(asked="", key=FALLBACK, covered=False, unsure=True)
    for token in tokens:
        if token in _COVERED:
            return dict(asked=asked, key=_COVERED[token], covered=True, unsure=False)
    return dict(asked=asked, key=FALLBACK, covered=False, unsure=False)


def same(saved, target):
    """Whether a saved plan was made for this venue. The wording of an uncovered venue matters: the report names it."""
    mark = lambda v: (v["key"], v["unsure"], v["covered"], "" if v["covered"] else peers._norm(v["asked"]))
    return bool(saved) and mark(saved) == mark(target)


def stated(pages):
    """A target venue the PDF itself states, such as "Submitted to ICML 2027". A suggestion only."""
    text = " ".join(" ".join(str(p).split()) for p in list(pages)[:2])[:20000]
    cue = (r"(?:submitted to|submission to|under review (?:as a conference paper )?(?:at|by|for)|"
           r"published as a (?:conference )?paper at|accepted (?:at|to|by|for)|to appear (?:at|in)|proceedings of|"
           r"anonymous)\s+(?:the\s+)?(.{0,160})")
    for match in re.finditer(cue, text, re.I):
        tail = match[1]
        low = peers._norm(tail)
        name = next((short for phrase, short in _LONG if phrase in low), None)
        if not name:
            found = re.search(r"\b(" + "|".join(_KNOWN) + r")\b", tail)
            name = found[1] if found else None
        if name:
            year = re.search(r"\b(20[2-4][0-9])\b", tail)
            return name + (" " + year[1] if year else "")
    return ""


def ask(pages=()):
    """The message that stops the first command when no venue was given."""
    hint = stated(pages)
    en = "Which venue is this paper for? Run the command again with --venue NAME (for example --venue ICML), or --venue unsure."
    zh = "这篇论文投哪个会议？请加上 --venue 会议名（例如 --venue ICML）重跑；不确定就写 --venue unsure。"
    if hint:
        en += f' The PDF mentions "{hint}". Ask the author to confirm before using it.'
        zh += f"PDF 里写着“{hint}”，请先向作者确认再用。"
    return en + " " + zh


# ---------------------------------------------------------------- reading the lists

def _plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def _untex(value):
    """A BibTeX value as readable text: formatting commands and grouping braces go, mathematics stays."""
    value = re.sub(r"\\(?:emph|textit|textbf|texttt|textsc|textrm|mathrm|mathbf|mathit|mathcal|text|underline)\s*\{", "{", value)
    value = re.sub(r"\\([&%#_$])", r"\1", value)
    value = re.sub(r"(?<!\\)[{}]", "", value)
    return " ".join(value.replace("~", " ").split())


def _fields(entry):
    """name = {value} pairs of one BibTeX entry, with balanced braces."""
    out, at = {}, 0
    for match in re.finditer(r"(?m)^\s*([A-Za-z]+)\s*=\s*\{", entry):
        if match.start() < at:
            continue
        depth, i = 1, match.end()
        while i < len(entry) and depth:
            c = entry[i]
            if c == "\\":
                i += 1
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            i += 1
        if depth:
            break
        out[match[1].lower()] = entry[match.end():i - 1]
        at = i
    return out


def parse_icml(data):
    """Main-track papers of ICML 2026 from the volume's BibTeX file. Position papers are left out."""
    rows, seen = [], set()
    for entry in re.split(r"(?m)^@InProceedings\{", data.decode("utf-8", "replace"))[1:]:
        key = re.match(r"pmlr-v306-([a-z][a-z0-9-]{0,40}),", entry)
        if not key or key[1] in seen:
            continue
        f = _fields(entry)
        title, slug = _untex(f.get("title", "")), key[1]
        if (not title or f.get("url") != f"https://proceedings.mlr.press/v306/{slug}.html"
                or f.get("pdf") != f"https://raw.githubusercontent.com/mlresearch/v306/main/assets/{slug}/{slug}.pdf"):
            continue
        seen.add(slug)
        if re.match(r"position\s*:", title, re.I):
            continue
        rows.append(dict(id="icml26-" + slug, title=title, abstract=_untex(f.get("abstract", ""))))
    if len(rows) < 1000:
        raise Layout("The ICML 2026 list could not be read: too few papers were found in it.")
    return rows


def parse_ijcai(data):
    """Titles of the IJCAI 2026 main track from the proceedings page: the sections in IJCAI_SECTIONS.

    The special tracks are other sections and are left out, and so is a section this code does not know.
    """
    text = data.decode("utf-8", "replace")
    rows, seen = [], set()
    for section in re.split(r'<h2 class="volume-section">', text)[1:]:
        if _plain(section.split("</h2>")[0]) not in IJCAI_SECTIONS:
            continue
        for number, title in re.findall(r'<a class="title" href="/proceedings/2026/([1-9][0-9]{0,3})">(.*?)</a>', section, re.S):
            if _plain(title) and number not in seen:  # one paper per number, whatever titles the page repeats it under
                seen.add(number)
                rows.append(dict(id="ijcai26-" + number, title=_plain(title), abstract=None))
    if len(rows) < 200:
        raise Layout("The IJCAI 2026 list could not be read: too few main-track titles were found on the page.")
    return rows


def parse_iclr(data):
    """Titles of the ICLR 2026 conference papers from the proceedings page."""
    rows, seen = [], set()
    for key, title in re.findall(r'href="/paper_files/paper/2026/hash/([0-9a-f]{32})-Abstract-Conference\.html">(.*?)</a>',
                                 data.decode("utf-8", "replace"), re.S):
        if _plain(title) and key not in seen:
            seen.add(key)
            rows.append(dict(id="iclr26-" + key, title=_plain(title), abstract=None))
    if len(rows) < 1000:
        raise Layout("The ICLR 2026 list could not be read: too few titles were found on the page.")
    return rows


def abstract_ijcai(data):
    """The abstract of a main-track paper. None when the page names another track: that paper is not used.
    An empty string when the page cannot be read, which is not remembered."""
    try:
        page = json.loads(data.decode("utf-8"))
    except ValueError:
        return ""
    if not isinstance(page, dict) or not isinstance(page.get("track"), str) or not page["track"].strip():
        return ""
    if page["track"].strip() != "Main Track":
        return None
    return " ".join(page["abstract"].split()) if isinstance(page.get("abstract"), str) else ""


def abstract_iclr(data):
    """The abstract on a paper's page, or an empty string when the page cannot be read."""
    found = re.search(r'<p class="paper-abstract">(.*?)</section>', data.decode("utf-8", "replace"), re.S)
    return _plain(found[1]) if found else ""


def page_url(identifier):
    """The public page of a paper, built from its checked ID. Never taken from a fetched page."""
    key, _, rest = identifier.partition("-")
    if key == "icml26" and re.fullmatch(r"[a-z][a-z0-9-]{0,40}", rest):
        return f"https://proceedings.mlr.press/v306/{rest}.html"
    if key == "ijcai26" and re.fullmatch(r"[1-9][0-9]{0,3}", rest):
        return f"https://ijcai.org/proceedings/2026/{rest}"
    if key == "iclr26" and re.fullmatch(r"[0-9a-f]{32}", rest):
        return f"https://proceedings.iclr.cc/paper_files/paper/2026/hash/{rest}-Abstract-Conference.html"
    match = re.fullmatch(r"acl26-(long|short)-([1-9][0-9]{0,4})", identifier)
    if match:
        return f"https://aclanthology.org/2026.acl-{match[1]}.{match[2]}/"
    raise ValueError("Not a paper from a covered list: " + str(identifier)[:80])


def pdf_url(identifier):
    key, _, rest = identifier.partition("-")
    page_url(identifier)
    if key == "icml26":
        return f"https://raw.githubusercontent.com/mlresearch/v306/main/assets/{rest}/{rest}.pdf"
    if key == "ijcai26":
        return f"https://ijcai.org/proceedings/2026/{int(rest):04d}.pdf"
    if key == "iclr26":
        return f"https://proceedings.iclr.cc/paper_files/paper/2026/file/{rest}-Paper-Conference.pdf"
    return page_url(identifier)[:-1] + ".pdf"


def _abstract_url(identifier):
    return page_url(identifier) + (".json" if identifier.startswith("ijcai26-") else "")


# ---------------------------------------------------------------- matching, on this computer

_weights = {}


def weights():
    """How common each word is across the ACL 2026 and ICML 2026 abstracts. One table for every venue,
    so a similarity means the same whichever list a paper came from."""
    if not _weights:
        path = Path(__file__).resolve().parents[2] / "assets/catalog/words.json.gz"
        table = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
        _weights.update(n=table["n"], df=table["df"])
    return _weights


def _vector(counts, table):
    n, df = table["n"], table["df"]
    v = {w: (1 + math.log(c)) * (1 + math.log((n + 1) / (df.get(w, 0) + 1))) for w, c in counts.items()}
    scale = math.sqrt(math.fsum(x * x for x in v.values())) or 1.0
    return {w: x / scale for w, x in v.items()}


def _counts(title, abstract):
    return peers._counts(re.sub(r"\\[A-Za-z]+", " ", title), re.sub(r"\\[A-Za-z]+", " ", abstract or ""))


def rank(rows, title, abstract, *, table=None):
    """Rows most similar to the author's title and abstract first. Each gets similarity and shared words."""
    table = table or weights()
    q = _vector(_counts(title, abstract), table)
    own = peers._title_key(title)
    out, seen = [], set()
    for row in rows:
        key = peers._title_key(row["title"])
        if not key or key == own or key in seen or row["id"] in seen:
            continue  # the author's own paper, or one already met under this title or this ID
        seen.update((key, row["id"]))
        v = _vector(_counts(row["title"], row.get("abstract") or ""), table)
        shared = sorted(((w, v[w] * q[w]) for w in v if w in q), key=lambda x: (-x[1], x[0]))
        if shared:
            out.append(dict(row, similarity=round(min(1.0, math.fsum(x for _, x in shared)), 8), terms=[w for w, _ in shared[:5]]))
    out.sort(key=lambda e: (-e["similarity"], e["id"]))
    return out


def shortlist(rows, title, abstract, size=SHORTLIST, *, table=None):
    """From titles alone, the papers worth asking an abstract for: how much of the author's wording a title covers."""
    table = table or weights()
    q = _vector(_counts(title, abstract), table)
    own = peers._title_key(title)
    scored, seen = [], set()
    for row in rows:
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        words = set(_counts(row["title"], ""))
        hit = math.fsum(q[w] for w in words if w in q)
        if hit and peers._title_key(row["title"]) != own:
            scored.append((-hit / math.sqrt(len(words) + 4), row["id"], row))
    scored.sort(key=lambda x: x[:2])
    return [row for _, _, row in scored[:size]]


# ---------------------------------------------------------------- one venue's candidates

def _cached(work, name, make):
    path = Path(work) / "lists" / (name + ".json.gz")
    if path.exists():
        return json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    value = make()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(value, ensure_ascii=False).encode("utf-8")))
    tmp.replace(path)
    return value


def _keep(store, known):
    tmp = store.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(known, ensure_ascii=False).encode("utf-8")))
    tmp.replace(store)


def _pages(rows, read_one, known, store):
    """Abstract pages for rows, a few at a time, added to `known` and saved.

    Whatever ends the work (a failure, an error in this program, Ctrl-C), the pages already finished are
    saved first, and then the error or the interrupt continues. After the first failure no further page
    is started. Remembered as empty, for good: a page that is gone (404), and a paper whose page names
    another track. Not remembered, so a rerun asks again: a page that failed, and a page that came
    back without a readable abstract.
    """
    todo, lock, stop, done = iter(rows), threading.Lock(), threading.Event(), queue.SimpleQueue()

    def worker():
        while not stop.is_set():
            with lock:
                row = next(todo, None)
            if row is None:
                break
            try:
                text = read_one(row)
                if text is None or text:  # a page without a readable abstract is not remembered
                    done.put((row["id"], text, None))
            except Gone:
                done.put((row["id"], None, None))
            except BaseException as exc:  # handed to the caller below, never swallowed
                stop.set()
                done.put((row["id"], None, exc))
        done.put(None)

    # Daemon threads: after Ctrl-C the command ends at once instead of waiting for requests under way.
    crew = [threading.Thread(target=worker, daemon=True) for _ in range(min(CONNECTIONS, len(rows)))]
    added, error, running = 0, None, len(crew)

    def take(item):
        nonlocal added, error, running
        if item is None:
            running -= 1
            return
        identifier, text, exc = item
        if exc is not None:
            error = error or exc
        elif text is None or text:
            known[identifier], added = text or "", added + 1

    try:
        for thread in crew:
            thread.start()
        while running:
            try:
                take(done.get(timeout=0.2))
            except queue.Empty:
                pass
    finally:
        stop.set()
        while True:
            try:
                take(done.get_nowait())
            except queue.Empty:
                break
        if added:
            _keep(store, known)
    if error is not None:
        raise error


def candidates(key, title, abstract, work, *, fetch=get, log=None):
    """Main-track papers of one venue, most similar first, each with id, title, venue, url, pdf.

    Lists and abstracts already fetched into this work folder are reused, so a rerun asks for less.
    Returns (ranked, listed): listed are papers shown by title only, never read (ACL Findings).
    """
    name = VENUES[key]["name"]
    asked = log if log is not None else []

    def pull(url):
        asked.append(url)
        return fetch(url)

    listed = []
    if key == "acl":
        data = peers._open(peers.shipped())
        rows = [dict(id=r["id"], title=r["title"], abstract=r["abstract"]) for r in data if r["status"] == "Main"]
        listed = rank([dict(id=r["id"], title=r["title"], abstract=r["abstract"]) for r in data if r["status"] == "Findings"],
                      title, abstract)[:3]
    elif key == "icml":
        rows = _cached(work, _LISTS[key], lambda: parse_icml(pull("https://proceedings.mlr.press/v306/assets/bib/bibliography.bib")))
    else:
        parse, index, read_abstract = ((parse_ijcai, "https://ijcai.org/proceedings/2026/", abstract_ijcai) if key == "ijcai" else
                                       (parse_iclr, "https://proceedings.iclr.cc/paper_files/paper/2026", abstract_iclr))
        titles = _cached(work, _LISTS[key], lambda: parse(pull(index)))
        near = shortlist(titles, title, abstract)
        store = Path(work) / "lists" / (key + _STORE + ".json.gz")
        old = Path(work) / "lists" / (key + "-abstracts.json.gz")
        if store.exists():
            known = json.loads(gzip.decompress(store.read_bytes()).decode("utf-8"))
        elif old.exists():
            # Written by an earlier version: its abstracts are sound, its empty entries are not
            # (a page that could not be read was stored like a page that is gone).
            known = {k: v for k, v in json.loads(gzip.decompress(old.read_bytes()).decode("utf-8")).items() if v}
        else:
            known = {}
        _pages([row for row in near if row["id"] not in known],
               lambda row: read_abstract(pull(_abstract_url(row["id"]))), known, store)
        rows = [dict(row, abstract=known[row["id"]]) for row in near if known.get(row["id"])]
        if near and len(rows) * 2 < len(near):
            # The pages look wrong today. Nothing empty stays remembered, so a later run asks the site again.
            _keep(store, {k: v for k, v in known.items() if v})
            raise Layout(f"The {name} abstract pages could not be read: most came back without an abstract. "
                         "Nothing was changed and no other venue was used. Run the same command again later.")
    out = []
    for row in rank(rows, title, abstract):
        if not peers._ID.fullmatch(row["id"]):
            continue
        out.append(dict(id=row["id"], title=row["title"], abstract=row.get("abstract") or "", venue=name, url=page_url(row["id"]),
                        pdf=pdf_url(row["id"]), similarity=row["similarity"], terms=row["terms"], close=row["similarity"] >= CLOSE))
    listed = [dict(id=r["id"], title=r["title"], abstract=r.get("abstract") or "", venue=name + " Findings",
                   similarity=r["similarity"], terms=r["terms"]) for r in listed]
    return out, listed


def choose(target, title, abstract, work, *, fetch=get, log=None):
    """Up to three comparison papers for a resolved venue, plus spares, the papers listed only, and how it went.

    Only papers that are close enough are ever chosen: first those of the author's venue, then, for the
    places still open, those of ICLR 2026. With one or two close papers the comparison uses one or two.
    With none, nothing is chosen. Spares are close papers too. Every paper carries its own venue.
    """
    key = target["key"]
    own, listed = candidates(key, title, abstract, work, fetch=fetch, log=log)
    order = [p for p in own if p["close"]]
    if len(order) < 3 and key != FALLBACK:
        taken = {peers._title_key(p["title"]) for p in order} | {p["id"] for p in order}
        order += [p for p in candidates(FALLBACK, title, abstract, work, fetch=fetch, log=log)[0]
                  if p["close"] and peers._title_key(p["title"]) not in taken and p["id"] not in taken]
    # iclr: whether ICLR 2026 has been searched for this plan. With three close papers of another venue it has not.
    state = dict(key=key, asked=target["asked"], unsure=target["unsure"], covered=target["covered"], target=VENUES[key]["name"],
                 iclr=key == FALLBACK or len([p for p in own if p["close"]]) < 3)
    return order[:3], order[3:3 + SPARES], listed, state


def replacements(state, taken, title, abstract, work, *, fetch=get, log=None):
    """Close ICLR 2026 papers to stand in for a paper whose PDF cannot be had, when ICLR was not searched before.
    `taken` holds the IDs and title keys of every paper already picked, replaced or given up."""
    return [p for p in candidates(FALLBACK, title, abstract, work, fetch=fetch, log=log)[0]
            if p["close"] and p["id"] not in taken and peers._title_key(p["title"]) not in taken][:SPARES]


def _searched(state):
    """Which lists were looked at, as a lead-in for an uncovered or unnamed venue and the list names."""
    target, fallback = state["target"], VENUES[FALLBACK]["name"]
    both = target != fallback
    lead = (("No venue was named, so ICLR 2026 was searched. ", "没有指定会议，所以查的是 ICLR 2026。") if state["unsure"] else
            (f"{state['asked']} is not covered yet, so ICLR 2026 was searched. ", f"{state['asked']} 暂未收录，所以查的是 ICLR 2026。")
            if not state["covered"] else ("", ""))
    return lead, (f"{target} or {fallback}" if both else target), (f"{target} 和 {fallback}" if both else target)


def nothing(state):
    """What to say when there is no paper to compare with. A normal outcome: nothing is downloaded or read."""
    gone = (state.get("swapped") or []) + (state.get("dropped") or [])
    if state.get("dropped"):
        names = "; ".join(gone)
        return dict(en=f"Similar papers were found, but their PDFs could not be downloaded or opened ({names}), "
                       "so there is no comparison. No model was called and your report is unchanged.",
                    zh=f"找到了相近的论文，但 PDF 无法下载或打开（{names}），所以没有做对照。没有调用模型，你的报告没有变化。")
    lead, en, zh = _searched(state)
    return dict(en=f"{lead[0]}No sufficiently similar paper was found in {en}, so there is no comparison. "
                   "Nothing was downloaded, no model was called, and your report is unchanged.",
                zh=f"{lead[1]}在 {zh} 里没有找到足够相近的论文，所以没有做对照。没有下载论文，没有调用模型，你的报告没有变化。")


def origin(state, papers):
    """A plain sentence or two, in English and Chinese, on where the comparison papers came from."""
    target, asked, n, fallback = state["target"], state["asked"], len(papers), VENUES[FALLBACK]["name"]
    kept = sum(p["venue"] == target for p in papers)
    one = n == 1
    come, noun, zh_noun = ("comes" if one else "come"), ("comparison paper" if one else "comparison papers"), "对照论文"
    if state["unsure"]:
        en, zh = f"No venue was named, so the {noun} {come} from {target}.", f"没有指定会议，{zh_noun}取自 {target}。"
    elif not state["covered"]:
        en, zh = f"{asked} is not covered yet, so the {noun} {come} from {target}.", f"{asked} 暂未收录，{zh_noun}取自 {target}。"
    elif kept == n:
        en, zh = f"The {noun} {come} from {target}.", f"{zh_noun}取自 {target}。"
    elif state.get("late") and kept:
        # Three papers of the venue were close; ICLR was searched only to replace one whose PDF could not be had.
        en = (f"{kept} of the {n} comparison papers {'comes' if kept == 1 else 'come'} from {target}. The rest "
              f"{'comes' if n - kept == 1 else 'come'} from {fallback}, in place of {target} papers that could not be downloaded or opened.")
        zh = f"{n} 篇对照论文中有 {kept} 篇取自 {target}，其余取自 {fallback}，用来替换无法下载或打开的 {target} 论文。"
    elif state.get("late"):
        en = f"The {target} papers that were close enough could not be downloaded or opened, so the {noun} {come} from {fallback}."
        zh = f"{target} 里足够相近的论文无法下载或打开，{zh_noun}取自 {fallback}。"
    elif kept:
        en = (f"{kept} of the {n} comparison papers {'comes' if kept == 1 else 'come'} from {target}. "
              f"Fewer than three {target} papers were close enough, so the rest {'comes' if n - kept == 1 else 'come'} from {fallback}.")
        zh = f"{n} 篇对照论文中有 {kept} 篇取自 {target}。{target} 里足够相近的论文不足三篇，其余取自 {fallback}。"
    else:
        en = f"No {target} paper was close enough, so the {noun} {come} from {fallback}."
        zh = f"{target} 里没有足够相近的论文，{zh_noun}取自 {fallback}。"
    found = n + len(state.get("dropped") or [])
    if found < 3:
        en += f" Only {found} {'paper was' if found == 1 else 'papers were'} close enough to compare."
        zh += f"足够相近的只有 {found} 篇。"
    for note in state.get("swapped", []):
        en += f" {note} could not be downloaded or opened and was replaced by the next closest paper."
        zh += f"《{note}》无法下载或打开，换成了下一篇最相近的论文。"
    for note in state.get("dropped") or []:
        en += f" {note} could not be downloaded or opened, and no other close paper was left to take its place."
        zh += f"《{note}》无法下载或打开，也没有别的足够相近的论文可以替换。"
    return dict(en=en, zh=zh)
