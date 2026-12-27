"""Is a checklist unit only a statement that something can be obtained?

"The authors make their code available." says nothing about the work, so it is
shown but not scored. "The authors release STOCKBENCH as an open-source
resource." says what was built, so it is scored as before. The decision reads
only the unit's own sentence. It is a fixed set of patterns, no model. When a
sentence does not fit a pattern exactly, the unit is scored as before.
"""

import re

_WHO = r"(?:the authors?|the paper|this paper|this work|the work|the study|this study|we|they)"
_ADV = r"(?:publicly|freely|openly|fully|also|now|already|all|both)"
# Words that name a thing to obtain without saying anything about it.
_THING = (r"(?:(?:source |training |evaluation |inference |experiment |experimental |analysis |pre-?trained |trained |"
          r"model |benchmark |annotation |data |project |accompanying |associated |corresponding |related |"
          r"supplementary |full |complete |entire |resulting |generated |open-source )*"
          r"(?:code(?:base)?|codes|data|datasets?|models?|weights|checkpoints?|benchmarks?|implementations?|scripts?|"
          r"resources?|materials?|prompts?|annotations?|tools?|toolkits?|leaderboards?|websites?|web ?pages?|demos?|"
          r"software|artifacts?|repositor(?:y|ies)|pipelines?|suites?|librar(?:y|ies)|packages?|logs|results|outputs|"
          r"templates|configurations?|configs|environments?|simulators?|interfaces?|platforms?|frameworks?|corpus|corpora))")
_DET = r"(?:the|their|our|its|all|all of the|all of their|all the|both the|both|these|those|this|that)"
# A bare name, or a name with one such word: "MCP-Flow", "the CLARC dataset".
_NAME = r"(?:(?:[A-Z][\w.+-]*|[\w.+-]*[A-Z\d][\w.+-]*)(?:'s)?)"
_ITEM = rf"(?:(?:{_DET} )?(?:{_NAME} ){{0,3}}{_THING}|(?:{_DET} )?{_NAME}(?: {_NAME}){{0,2}})"
_LIST = rf"{_ITEM}(?:(?:, (?:and |as well as )?| and | as well as | along with | together with ){_ITEM}){{0,5}}"
_WHAT_FOR = (r"(?: for (?:reproducing|replicating) (?:the |their |our |all )?(?:experiments?|results|findings|work|study|paper)"
             r"| for (?:the |this |their |our )(?:experiments?|paper|work|study)| (?:used|developed|created|built) in (?:the |this |their )(?:experiments?|paper|work|study))?")
_WHERE = (r"(?: online| publicly| openly| freely| anonymously"
          r"| (?:at|on|via|through|from|in|under) (?:https?://\S+|\S+\.(?:com|org|io|ai|net|edu|dev)\S*|github|hugging ?face|zenodo"
          r"|(?:the |their |our |an? )?(?:anonymous |anonymized |public |open |project |supplementary |accompanying |provided |online )*"
          r"(?:repository|url|link|website|web ?page|page|github repository|materials?|license))"
          r"| upon (?:acceptance|publication|request)| after (?:acceptance|publication|the review period)"
          r"| as open[- ]source| under an? [\w.-]+(?: [\w.-]+)? licen[sc]e)*")
_WHY = (r"(?:,? (?:to|for|in order to) (?:facilitate|support|enable|encourage|foster|promote|accelerate|ensure|aid|advance|"
        r"allow|help|benefit|assist|spur|stimulate|drive)(?: (?:future|further|reproducible|open|follow-up|subsequent|"
        r"community|additional|more|the|and|research|reproducibility|reproduction|replication|work|study|studies|"
        r"comparisons?|development|progress|community|transparency|benchmarking|use|exploration|investigation|"
        r"researchers|practitioners|others|in|on|of|this|area|field|direction|topic|domain))+"
        r"|,? (?:for|to) (?:the )?(?:research |scientific |academic |broader |wider )?(?:community|public|researchers)"
        r"|,? for (?:research|academic|public|community) (?:use|purposes))?")
_STATE = r"(?:available|released|open[- ]sourced|accessible|public|open[- ]source|shared|published|provided)"
_BE = r"(?:is|are|will be|has been|have been|is being|are being|will soon be|can be|will also be|are also|is also)"
_GIVE = (r"(?:(?:will |have |has |plan to |commit to |intend to |also |publicly |openly |freely )*"
         r"(?:make|makes|made|making|release|releases|released|releasing|open[- ]source|open[- ]sources|open[- ]sourced|"
         r"open[- ]sourcing|provide|provides|provided|share|shares|shared|publish|publishes|published|host|hosts))")
_PATTERNS = [re.compile(x, re.I) for x in (
    # "The CLARC dataset is publicly available." "Code and data will be released upon acceptance."
    rf"^{_LIST}{_WHAT_FOR} {_BE} (?:made )?(?:{_ADV} )*{_STATE}{_WHERE}{_WHY}$",
    # "The authors make their code available." "They release the dataset and code."
    rf"^{_WHO} {_GIVE} {_LIST}{_WHAT_FOR}(?: (?:{_ADV} )*{_STATE})?{_WHERE}{_WHY}$",
    # "The authors provide open-source code." "They release open-source code and data."
    rf"^{_WHO} {_GIVE} (?:{_ADV} )?(?:open[- ]source |public |publicly available )?{_LIST}{_WHAT_FOR}{_WHERE}{_WHY}$",
    # "The paper provides a link to its code."
    rf"^{_WHO} (?:also )?(?:provides?|provided|gives?|includes?|included|shares?|shared) (?:an? |the )?(?:anonymous |public )?"
    rf"(?:links?|urls?|pointers?) (?:to|for) {_LIST}{_WHAT_FOR}{_WHERE}{_WHY}$",
)]
# "The authors release the X benchmark" may be the sentence that introduces the benchmark, so it stays scored.
# "The X benchmark is publicly available" and "make the X benchmark available" only say it can be obtained.
_KIND = (r"(?:frameworks?|benchmarks?|toolkits?|tools?|platforms?|simulators?|environments?|librar(?:y|ies)|packages?|suites?|"
         r"pipelines?|corpus|corpora|datasets?|models?|leaderboards?|interfaces?|software)")
_INTRODUCES = re.compile(rf"^{_WHO} (?!.*\b(?:available|accessible|public)\b).*{_NAME} (?:[\w-]+ ){{0,2}}{_KIND}\b", re.I)
# Any of these means the sentence says more than "you can get it".
_MORE = re.compile(r"\b(?:as an?|as the|that|which|containing|contains?|comprising|comprises?|consisting|consists?|"
                   r"including|includes?|covering|covers?|spanning|spans?|with|of|featuring|"
                   r"introduc\w+|propos\w+|present\w*|develop\w*|build\w*|built|construct\w*|creat\w+|design\w*|"
                   r"first|new|novel|large(?:st|r)?|comprehensive|unified|standardi[sz]ed)\b|\d", re.I)


def access_only(text):
    """True only for a sentence that says nothing except that something can be obtained, or where."""
    if not isinstance(text, str):
        return False
    s = " ".join(text.replace("’", "'").split()).strip().rstrip(".").strip()
    if not 8 <= len(s) <= 220:
        return False
    # The place and the reason carry no claim; anything else that describes the thing does.
    bare = re.sub(r"https?://\S+|\S+\.(?:com|org|io|ai|net|edu|dev)\S*", "URL.org", s)
    if _MORE.search(re.sub(r"\bURL\.org\b", "", bare)):
        return False
    if not any(p.match(bare) for p in _PATTERNS):
        return False
    # re.I would let any word pass for a name here, so the name is checked with its capitals.
    named = re.search(rf"(?:{_NAME} )(?:[\w-]+ ){{0,2}}{_KIND}\b", bare)
    return not (_INTRODUCES.match(bare) and named and not re.fullmatch(_DET, named.group(0).split()[0], re.I))


def mark(units):
    """IDs of the units that are shown but not scored.

    Nothing is marked when that would leave the paper with no scored contribution.
    """
    scored = [u for u in units if u.get("role", "contribution") == "contribution"]
    marked = {u["id"] for u in scored if access_only(u.get("text"))}
    top = [u for u in scored if not u.get("up") and not u.get("base")]
    if top and all(u["id"] in marked for u in top):
        return set()
    return marked
