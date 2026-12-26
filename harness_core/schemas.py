"""Offline contract validation. Bibliographic database verification belongs to the literature gate."""
from datetime import datetime, timezone
import math
import re
import unicodedata
from urllib.parse import urlsplit

from . import closed, require

TRACKS = ("mainstream_app", "pure_theory", "legacy_sandbox")
STAGES = ("S0_TOPIC_ANCHOR", "S1_BASELINE_LOCK", "S2_KILLER_PILOT", "S3_FULL_MATRIX",
          "S4_DRAFT_LATEX", "S5_CROSS_MODEL_REDTEAM", "S6_SUBMIT_BUNDLE")
ARCHIVED = "KILLED_ARCHIVED"
HUMAN = ("S0", "S2", "S5")
VENUES = set("ICML NEURIPS ICLR ACL EMNLP NAACL CVPR ICCV ECCV AAAI IJCAI KDD SIGIR COLT ALT AISTATS JMLR TACL TMLR".split()) | {"ACM MM", "ICML-THEORY"}
BENCHMARKS = {s.casefold() for s in (
    "LoCoMo", "LongMemEval", "ALFWorld", "MELD", "IEMOCAP", "MMLU", "MMLU-Pro", "GSM8K",
    "HumanEval", "SWE-bench", "SWE-bench Verified", "ImageNet", "COCO", "VQAv2", "MMMU",
    "MMBench", "LongBench", "HotpotQA", "SQuAD", "WebArena", "GAIA", "GPQA", "MATH", "ARC-Challenge",
    "TriviaQA", "WMT", "XNLI", "GLUE", "SuperGLUE", "BEIR", "MS MARCO", "AgentBench", "RULER")}
COSTS = {"tokens": "total_tokens", "latency_ms": "avg_latency_ms", "gpu_sec": "gpu_sec",
         "usd": "usd"}
SHA = r"[0-9a-f]{64}"


def fields(obj, keys, where, optional=None):
    require(type(obj) is dict, f"{where}: expected object")
    names = set(keys.split())
    for name in sorted(names):
        require(name in obj, f"{where}: missing {name}")
    if optional is not None:
        require(set(obj) <= names | set(optional.split()), f"{where}: unknown field")


def text(value, key, low=1, high=4096):
    require(isinstance(value, str) and value == value.strip() and low <= len(value) <= high
            and not any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in value),
            f"{key}: missing or malformed text")
    return value


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", text(value, "name")).casefold().split())


def number(n, name, *, integer=False, lo=None, hi=None):
    require(type(n) in ((int,) if integer else (int, float)) and math.isfinite(n)
            and (lo is None or n >= lo) and (hi is None or n <= hi), f"invalid {name}")
    return n


def items(values, name, n=1):
    require(type(values) is list and len(values) >= n, f"{name}: need at least {n} entries")
    return values


def names(values, name, n=1):
    keys = [norm(x) for x in items(values, name, n)]
    require(len(keys) == len(set(keys)), f"{name}: duplicate")
    return keys


def token(value, name):
    require(re.fullmatch(r"[\w][\w./:+-]{0,159}", text(value, name)) and ".." not in value,
            f"invalid {name}")
    return value


def sha(value, name):
    require(isinstance(value, str) and re.fullmatch(SHA, value), f"invalid {name}")
    return value


def venue(value):
    name = re.sub(r"\s*20\d\d$", "", text(value, "venue").upper())
    require(name in VENUES, "venue outside conference list")
    return name


def citation(value):
    s = re.sub(r"^(?:https?://(?:dx\.)?doi.org/|doi:|https?://arxiv.org/abs/|arxiv:)", "", norm(value))
    if re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?", s):
        return re.sub(r"v\d+$", "", s)
    require(re.fullmatch(r"10\.\d{4,9}/[^\s]+", s), "invalid DOI or arXiv identifier")
    return s


def model_info(model):
    """Recognize model IDs, including MoE total and active counts; never trust a supplied family."""
    raw = token(model, "model_id").casefold()
    s = raw.split("/")[-1]
    require(not re.search(r"ridge|regress|extra[-_]?trees|random|toy|dummy|mlp|tiny", raw), "toy model")
    if s in {"gpt-oss-120b", "gpt-oss-20b"}:
        return "openai", float(s.split("-")[-1][:-1])
    for family, pattern in (("openai", r"gpt-(?:4o|[456](?:\.\d+)*)|o[134]"),
                            ("claude", r"claude-(?:[345]|(?:sonnet|opus|haiku)-[45])(?:\.\d+)?"),
                            ("grok", r"grok-\d+(?:\.\d+)*"),
                            ("gemini", r"gemini-[234](?:\.\d+)*"),
                            ("deepseek", r"deepseek-(?:v3|r1)(?:\.\d+)?"),
                            ("kimi", r"kimi-k2(?:\.\d+)?")):
        if re.fullmatch(r"(?:"+pattern+r")(?:-[\w.-]+)?", s) and "distill" not in s:
            if not re.search(r"\d+[bm](?:$|[-_.])", s):
                return family, None
    match = re.match(r"(?:meta-|pixtral-)?(qwen|llama|gemma|mistral|mixtral|olmo|aya|deepseek|"
                     r"internvl|phi|yi|glm|falcon|llava|minicpm|molmo|kimi)(?=[0-9._-]|$)", s)
    require(match, "unrecognized model family")
    family = match[1]
    if s in {"llava", "minicpm", "molmo"}:
        return family, None
    sizes = re.findall(r"(?:^|[-_])(?:(\d+)x)?(\d+(?:\.\d+)?)([bm])(?=$|[-_.])", s)
    require(len(sizes) == 1, "missing or ambiguous parameter count")
    experts, count, scale = sizes[0]
    size = float(count) / (1000 if scale == "m" else 1)
    require(1.5 <= size <= 10000, "toy or invalid model size")
    if experts:
        size *= int(experts)
        require(1.5 <= size <= 10000, "invalid MoE expert count")
    active = re.findall(r"[-_]a(\d+(?:\.\d+)?)([bm])(?=$|[-_.])", s)
    if active:
        require(len(active) == 1 and active[0][1] == "b" and 1.5 <= float(active[0][0]) <= size,
                "invalid MoE active size")
    if "distill-" in s:
        base = re.search(r"distill-(qwen|llama)-", s)
        require(base, "unknown distillation family")
        family = base[1]
    return ("mistral" if family == "mixtral" else family), size


def validate_benchmarks(benchmarks, published):
    canonical = {re.sub(r"[\W_]+", "", b.removesuffix(" verified")) for b in benchmarks}
    deny = r"timezone|stackoverflow|8puzzle|eightpuzzle|synthetic|simulat|toy|staticscore|tagmatch|时区|合成|仿真|模拟|玩具|标签匹配"
    require(not any(re.search(deny, b) for b in canonical), "proxy benchmark")
    require(set(benchmarks) <= BENCHMARKS | published and len(canonical) >= 2 and "" not in canonical,
            "unknown or duplicate benchmark")


def validate_criteria(k):
    fields(k, "primary_metric direction min_gain_over_best_baseline cost_budget_metric "
           "max_cost_overhead_ratio max_pilot_rounds", "kill_criteria", "")
    token(k["primary_metric"], "primary_metric")
    require(k["direction"] in ("max", "min") and k["cost_budget_metric"] in COSTS, "direction or cost unit")
    for key in ("min_gain_over_best_baseline", "max_cost_overhead_ratio"):
        require(number(k[key], key) > 0, f"{key} must be positive")
    number(k["max_pilot_rounds"], "pilot limit", integer=True, lo=3, hi=12)


def validate_baselines(topic, sources):
    baselines = items(topic["external_baselines"], "external_baselines", 2)
    ids, methods = set(), set()
    for b in baselines:
        fields(b, "name source_id", "external baseline", "")
        name = norm(b["name"])
        ref = norm(b["source_id"])
        require(ref in sources and name in sources[ref], "baseline missing recent anchor evidence")
        require(not re.search(r"(^|\W)(empty|random|uniform|counts?|dummy|majority|zero|toy)(\W|$)", name),
                "weak baseline")
        require(ref not in ids and name not in methods, "duplicate external baseline or source")
        ids.add(ref)
        methods.add(name)
    if topic["contribution_type"] == "audit":
        urls, linked = set(), set()
        for repo in items(topic["audit_only_guard"], "audit_only_guard", 2):
            fields(repo, "url commit source_id", "audit repository", "")
            u = urlsplit(text(repo["url"], "repository URL"))
            require(u.scheme == "https" and u.hostname in ("github.com", "gitlab.com", "codeberg.org")
                    and u.netloc == u.hostname and not u.query and not u.fragment
                    and re.fullmatch(r"/[\w.-]+/[\w.-]+/?", u.path) and ".." not in u.path
                    and re.fullmatch(r"[a-fA-F0-9]{40}", repo["commit"]), "unpinned audit repository")
            urls.add((u.hostname, u.path.casefold().rstrip("/").removesuffix(".git")))
            linked.add(norm(repo["source_id"]))
        require(len(urls) >= 2 and len(linked) >= 2 and linked <= ids, "audit needs two external repositories")


@closed
def validate_topic(t):
    fields(t, "track target_venue anchor_papers plain_pitch premortem_rejects", "S0_topic",
           "planned_models planned_benchmarks contribution_type external_baselines kill_criteria "
           "exemptions audit_only_guard")
    require(t["track"] in TRACKS, "invalid track")
    require(t["track"] != "legacy_sandbox", "NON_PUBLISHABLE")
    venue(t["target_venue"])
    theory = t["track"] == "pure_theory"
    year = datetime.now(timezone.utc).year
    recent, sources, titles, papers, identifiers = 0, {}, set(), set(), set()
    published = set()
    for p in items(t["anchor_papers"], "anchor_papers", 3):
        fields(p, "title venue year doi_or_arxiv models_used benchmarks_used baselines_used", "anchor", "id proposed_method")
        title, ref = norm(p["title"]), citation(p["doi_or_arxiv"])
        label = norm(p["id"]) if "id" in p else ref
        require(ref not in papers and title not in titles and label not in identifiers, "duplicate anchor")
        titles.add(title)
        papers.add(ref)
        identifiers.add(label)
        y = number(p["year"], "publication year", integer=True, lo=1900, hi=year)
        v = text(p["venue"], "anchor venue").upper()
        for key in ("models_used", "benchmarks_used", "baselines_used"):
            names(p[key], key, 0 if theory or (key == "baselines_used" and "proposed_method" in p) else 1)
        proposed = {norm(p["proposed_method"])} if "proposed_method" in p else set()
        if v in VENUES:
            published.update(map(norm, p["benchmarks_used"]))
        if v in VENUES and y >= year-2:
            sources[label] = set(map(norm, p["baselines_used"])) | proposed
            recent += int(y >= year-1)
    require(recent >= 3, "G0: need three distinct accepted anchors dated this or last calendar year")
    pitch = t["plain_pitch"]
    fields(pitch, "who_cares core_idea expected_table1", "plain_pitch", "")
    for key, value in pitch.items():
        line = norm(text(value, key, 20, 600))
        require(20 <= len(line) <= 600 and not re.search(r"[$\\]", line), "plain pitch must be prose")
    rejects = items(t["premortem_rejects"], "premortem_rejects", 3)
    require(len(rejects) == 3, "exactly three premortems")
    for entry in rejects:
        fields(entry, "attack mitigation", "premortem", "")
        require(not re.search(r"limitation|caveat|诚实说明|局限性?中|如实披露", norm(entry["mitigation"])),
                "premortem needs a concrete fix")
    names([x["attack"] for x in rejects], "attacks")
    if theory:
        require(t["contribution_type"] == "theory" and not t.get("exemptions")
                and not t.get("audit_only_guard"), "pure_theory requires a theory contribution")
        require(not re.search(r"智能体|多模态|\bagents?\b|multi[ -]?modal", norm(" ".join(pitch.values()))),
                "pure_theory: application framing")
        if not any(k in t for k in ("planned_models","planned_benchmarks","external_baselines","kill_criteria")):
            return True
    else:
        require(t["contribution_type"] in ("method", "audit", "empirical", "benchmark"), "invalid contribution")
        require(t["contribution_type"] == "audit" or "audit_only_guard" not in t, "unexpected audit declaration")
    fields(t, "planned_models planned_benchmarks external_baselines kill_criteria", "experiment plan")
    models = items(t["planned_models"], "planned_models", 2)
    names(models, "planned_models")
    benchmarks = names(t["planned_benchmarks"], "planned_benchmarks", 2)
    if not theory:
        require(not t.get("exemptions"), "toy model exemptions disabled")
        require(len({model_info(m)[0] for m in models}) >= 2, "two modern families")
        validate_benchmarks(benchmarks, published)
    validate_baselines(t, sources)
    validate_criteria(t["kill_criteria"])
    return True
