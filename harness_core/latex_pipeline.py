"""Single-source results and bounded, no-shell TeX compilation for anonymous review."""
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from . import (GateFailure, canonical, closed, digest, file, load, parse_json, read, require, safe, save_state,
               write, writer)
from . import state_machine as sm
from .literature import tex_escape, verify_bibliography
from .schemas import COSTS, STAGES, venue

TEMPLATES = Path(__file__).resolve().parents[1]/"templates"/"latex"
# Internal drafting ceilings. A working template cannot certify a venue's current submission rules.
WORKING = {
    "acl": {"ACL":8, "EMNLP":8, "NAACL":8, "TACL":8, "CVPR":8, "ICCV":8, "AAAI":7,
            "IJCAI":7, "KDD":8, "SIGIR":8, "ACM MM":8},
    "iclr": {"ICLR":9, "ECCV":9, "COLT":9, "ALT":9, "AISTATS":8, "JMLR":9,
             "TMLR":9, "ICML-THEORY":8},
    "icml": {"ICML":8}, "neurips": {"NEURIPS":9},
}
LIMITS = {v:n for group in WORKING.values() for v,n in group.items()}
TEMPLATE_FOR = {v:t for t,group in WORKING.items() for v in group}
MAIN = "paper/main.tex"
PDF = "paper/main.pdf"
AUDIT = "paper/audit.json"
GENERATED = ("paper/macros.tex", "paper/tables/main_table.tex", "paper/tables/ablation_table.tex")
LEAK = re.compile(r"(?i)(?:(?<![a-z])[a-z]:[\\/]|/(?:Users|home)/|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
                  r"github\.com/[\w.-]+(?:/|$)|(?:sk-|gh[pousr]_|github_pat_|hf_)[a-z0-9_-]{16,}|"
                  r"(?:api[_-]?key|(?:access|auth|refresh)[_-]?token|client[_-]?secret|secret[_-]?key|password)"
                  r"[\"']?\s*[:=]|(?:token|secret)[\"']?\s*[:=]\s*[\"']?[a-z0-9._~+/=-]{16,}|"
                  r"file://|/(?:tmp|root|mnt|var/tmp|private/tmp|Volumes)/|"
                  r"-----BEGIN .*PRIVATE KEY|bearer\s+\S{12,})")
DIARY = re.compile(r"we began with|after seeing (?:those|the) results|we initially tried|we had inspected the cells|"
                   r"the initial estimate had one control|internal research draft|requires independent author verification|"
                   r"exploratory draft|no human verification", re.I)
ENDING = re.compile(r"cannot establish|all (?:human )?data are archival|studies are exploratory|"
                    r"requires further assumptions|leaves .{0,100}confounded|cannot prove", re.I)
INTERNAL = re.compile(r"\b[a-z][a-z0-9]*_[a-z0-9]+_[a-z0-9_]+\b", re.I)


def _context(root):
    s = sm._active(root)
    require(s["current_stage"] in STAGES[4:6], "publication requires S4 or S5")
    t = sm._topic(root, s)
    lock, base = sm._baseline(root, s, t)
    winner = sm._winner(root, s, t, lock, base)
    sm._approved(root, s, "S2")
    sm._matrix(root, s, t, lock, winner)
    return s


@closed
def init_paper(root):
    with writer(root):
        s = sm._active(root)
        name = venue(s["venue"])
        require(name in LIMITS, "no built-in template for this venue")
        require(not read(root, MAIN).strip(), "refusing to overwrite a manuscript")
        write(root, MAIN, (TEMPLATES/(TEMPLATE_FOR[name]+".tex")).read_bytes())
        return {"template":TEMPLATE_FOR[name].upper(), "body_limit":LIMITS[name]}


def _letters(index):
    return (_letters(index//26-1) if index >= 26 else "")+chr(65+index%26)


def _label(value):
    return tex_escape(value.split("/")[-1].replace("_", " "))


def _tables(root):
    plan = load(root, sm.TOPIC)["kill_criteria"]
    metric = plan["primary_metric"]
    unit = COSTS[plan["cost_budget_metric"]]
    direction = r"$\uparrow$" if plan["direction"] == "max" else r"$\downarrow$"
    macros = []
    tables = {}
    for group, srcs, path, caption in (
        ("Main", [("Judge",sm.JUDGE), ("Dev",sm.FULL)], GENERATED[1], "Main comparison"),
        ("Ablation", [("Dev",sm.ABLATION)], GENERATED[2], "Component ablations")):
        lines = [r"\begin{table*}[t]",r"\centering",
                 r"\caption{"+caption+". "+_label(metric)+" "+direction+
                 r", 95\% cluster confidence intervals and effective sample size $n$. Cost in "+
                 _label(plan["cost_budget_metric"])+r" ($\downarrow$).}",
                 r"\label{tab:"+group.lower()+"}",r"\resizebox{\linewidth}{!}{%",
                 r"\begin{tabular}{llllrrrr}",r"\hline",
                 "Split & Model & Benchmark & Method & "+_label(metric)+r" & 95\% CI & $n$ & Cost \\",
                 r"\hline"]
        index = 0
        for split, src in srcs:
            for row in load(root, src)["runs"]:
                prefix = "Tryce"+group+"Row"+_letters(index)
                index += 1
                ci = row["cluster_ci95"]
                cells = {"Value":row["metrics"][metric], "Low":ci["lo"], "High":ci["hi"],
                         "Count":row["n_effective"], "Cost":row["cost"][unit]}
                refs = {}
                for key, value in cells.items():
                    name = "\\"+prefix+key
                    formatted = format(value, ".6f") if isinstance(value, float) else str(value)
                    macros.append(r"\newcommand{"+name+"}{"+formatted+"}")
                    refs[key] = name
                labels = [split]+[_label(row[k]) for k in ("model_id","benchmark","method_name")]
                values = [refs["Value"], "["+refs["Low"]+", "+refs["High"]+"]", refs["Count"], refs["Cost"]]
                lines.append(" & ".join(labels+values)+r" \\")
        lines.extend([r"\hline",r"\end{tabular}}",r"\end{table*}"])
        tables[path] = ("\n".join(lines)+"\n").encode()
    tables[GENERATED[0]] = ("\n".join(macros)+"\n").encode()
    return tables


@closed
def render_tables(root):
    with writer(root):
        _context(root)
        tables = _tables(root)
        for path, raw in tables.items():
            write(root, path, raw)
        return {"files":list(tables), "cells":len(tables[GENERATED[0]].splitlines())}


@closed
def verify_tables(root):
    for path, raw in _tables(root).items():
        require(read(root, path) == raw, "generated table or macro differs from verified evidence")
    return True


def _blind(content, names):
    visible = content.replace(r"\_", "_").replace(r"\textbackslash{}", "\\")
    require(not LEAK.search(visible), "identifying path, address, credential or repository")
    for name in names:
        require(name.casefold() not in visible.casefold(), "author identity detected")


def _prose(value):
    return " ".join(re.sub(r"\\[a-zA-Z]+\*?|[{}]", " ", value).split())


@closed
def scan_manuscript(source):
    require(not re.search(r"\?\?|(?<![\\a-zA-Z])ef\{|\x09abcolsep|\x0dceil\b|(?<![\\a-z])ceil\{", source),
            "unresolved reference or Python escape residue")
    require(not re.search(r"\\(?:enlargethispage|setcounter\s*\{page|pagenumbering|write|openout|openin|read\b|"
                          r"immediate|directlua|catcode|csname|include\b|inputminted|special\b|typeout|"
                          r"pdfinfo|pdfobj|addtocounter\s*\{page|nocite|thanks|affiliation|authornote|"
                          r"tiny\s*\\bibliography)|\^\^|(?:TODO|FIXME|TRYCEPLACEHOLDER)\b", source, re.I),
            "unsafe command, unfinished draft or page manipulation")
    authors = re.findall(r"\\author\s*\{([^}]*)\}",source)
    require(len(authors) == len(re.findall(r"\\author\b", source)) and
            all(a.strip().lower() in ("anonymous", "anonymous authors", "") for a in authors),
            "nonanonymous author block")
    require(not re.search(r"\\(?:renewcommand|providecommand|newcommand|(?:g|x|e)?def|let)\s*\{?\s*\\Tryce",
                          source), "attempted replacement of a generated macro")
    prose = _prose(source)
    require(not DIARY.search(prose), "draft language or experiment diary")
    abstract = re.search(r"\\begin\{abstract\}(.+?)\\end\{abstract\}",source,re.S)
    intro = re.search(r"\\section\*?\{Introduction\}(.+?)(?=\\section|\\bibliography|\\end\{document\})",
                      source, re.I|re.S)
    require(abstract and intro, "abstract or introduction missing")
    for part in (abstract, intro):
        sentences = re.split(r"(?<=[.!?。！？])\s+", _prose(part[1]))
        require(sentences[0] and not ENDING.search(" ".join(sentences[-2:])), "defensive section ending")
    for block in re.findall(r"\\begin\{figure\*?\}.*?\\end\{figure\*?\}",source,re.S):
        require(not INTERNAL.search(block.replace(r"\_", "_")), "internal identifier in figure")
    return True


def _assets(root):
    """Allow only the paper inputs and reproducibility code, never package session state or raw inputs."""
    files = {p:read(root,p) for p in (MAIN,"paper/refs.bib",*GENERATED)}
    for sub in ("paper/figures", "method", "eval_harness"):
        base = file(root, sub)
        for item in base.rglob("*"):
            safe(item)
            if not item.is_file() or "__pycache__" in item.parts:
                continue
            rel = item.relative_to(root).as_posix()
            if sub == "paper/figures":
                require(item.suffix.lower() in (".pdf",".png",".jpg",".jpeg"), "unsafe figure type")
            elif sub == "eval_harness" and item.suffix.lower() != ".py" and rel != "eval_harness/config.json":
                continue
            files[rel] = read(root,rel)
    return files


def _identities(root):
    if not file(root, "reviews/identities.json").exists():
        return []
    names = load(root, "reviews/identities.json")
    require(type(names) is list and all(isinstance(x,str) and x.strip() for x in names), "invalid identities")
    return names


@closed
def static_audit(root):
    verify_tables(root)
    protected = _identities(root)
    assets = _assets(root)
    for path, raw in assets.items():
        _blind(path, protected)
        if path.startswith("paper/figures/"):
            if path.lower().endswith(".pdf"):
                from pypdf import PdfReader
                fig = PdfReader(io.BytesIO(raw), strict=True)
                metadata = fig.metadata or {}
                _blind(str(metadata), protected)
                require(not metadata.get("/Author"), "figure contains author metadata")
                for page in fig.pages:
                    labels = page.extract_text()
                    _blind(labels, protected)
                    require(not INTERNAL.search(labels), "internal identifier in PDF figure")
            continue
        content = raw.decode("utf8")
        _blind(content, [] if path.endswith(".bib") else protected)
        if path.startswith("paper/tables/"):
            require(not INTERNAL.search(content.replace(r"\_", "_")), "code identifier in table")
    for path in file(root, "paper").rglob("*"):
        if path.suffix.lower() in (".tex", ".bib") and path.relative_to(root).as_posix() not in assets:
            raise GateFailure("extra TeX or bibliography outside the reviewed source set")
    source = assets[MAIN].decode("utf8")
    source = re.sub(r"(?<!\\)%[^\n]*", "", source)
    scan_manuscript(source)
    inputs = re.findall(r"\\input\s*\{([^}]+)\}",source)
    require(sorted(inputs) == sorted(p.removeprefix("paper/") for p in GENERATED)
            and len(re.findall(r"\\input\b",source)) == 3, "missing or unexpected manuscript input")
    require(source.index("tables/main_table.tex") < source.index("tables/ablation_table.tex"),
            "main comparison must precede ablation")
    require(source.count(r"\bibliography{refs}") == 1 and source.count(r"\appendix") <= 1,
            "missing bibliography or ambiguous appendix")
    require(source.split(r"\bibliography{refs}",1)[1].strip().startswith((r"\appendix",r"\end{document}")),
            "unexpected body text after bibliography")
    if r"\appendix" in source:
        require(source.index(r"\appendix") > source.index(r"\bibliography{refs}"), "appendix must follow references")
    cites = re.findall(r"\\cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}", source)
    cited = {k.strip() for part in cites for k in part.split(",")}
    return verify_bibliography(root, cited)


def _fingerprint(root):
    hashes = {k:digest(v) for k,v in _assets(root).items()}
    hashes["protected"] = digest(canonical(_identities(root)))
    return digest(canonical(hashes))


def _compile(root):
    engine, bibtex = shutil.which("pdflatex"), shutil.which("bibtex")
    latexmk = shutil.which("latexmk")
    require((engine and bibtex) or latexmk, "static checks passed; install pdflatex with bibtex or latexmk for G4")
    with tempfile.TemporaryDirectory(prefix="tryce-tex-") as folder:
        tmp = Path(folder)
        for rel, data in _assets(root).items():
            if rel.startswith("paper/"):
                target = tmp/rel.removeprefix("paper/")
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
        src = (tmp/"main.tex").read_text("utf8")
        for command, marker in ((r"\bibliography{refs}", "REFERENCES"), (r"\appendix","APPENDIX")):
            src = src.replace(command, r"\clearpage\typeout{TRYCE"+marker+r"=\thepage}"+command)
        (tmp/"main.tex").write_text(src,encoding="utf8")
        env = {**os.environ,"openin_any":"p","openout_any":"p","shell_escape":"f","TEXMFOUTPUT":str(tmp)}
        latex = [engine,"-no-shell-escape","-halt-on-error","-interaction=nonstopmode","main.tex"]
        commands = (latex,[bibtex,"main"],latex,latex) if engine and bibtex else (
            [latexmk,"-norc","-pdf","-pdflatex=pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode %O %S",
             "main.tex"],)
        for argv in commands:
            result = subprocess.run(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            require(result.returncode == 0, "TeX/BibTeX compilation failed")
        log = read(tmp,"main.log").decode("utf8","replace")
        require(not re.search(r"undefined|rerun to get|multiply defined|^!|\?\?",log,re.I|re.M),
                "compiler reported unresolved references")
        aux = read(tmp, "main.aux").decode("utf8","replace")
        require(re.search(r"\\newlabel\{tab:main\}\{\{1\}\{[123]\}", aux), "main table not first or too late")
        require(re.search(r"\\@writefile\{lof\}.*?\\numberline\s*\{1\}",aux), "missing numbered figure")
        keys = {key.strip() for part in re.findall(r"\\citation\{([^}]+)\}",aux) for key in part.split(",")}
        verify_bibliography(root,keys)
        starts = {key:int(page) for key,page in re.findall(r"TRYCE(REFERENCES|APPENDIX)=(\d+)",log)}
        require("REFERENCES" in starts and ("APPENDIX" in starts) == (r"\appendix" in src), "page boundary absent")
        return read(tmp, "main.pdf"), starts


@closed
def check_pages(pages, starts, target, metadata, protected=()):
    body = starts["REFERENCES"]-1
    appendix = len(pages)-starts.get("APPENDIX", len(pages)+1)+1
    require(1 <= body <= LIMITS[venue(target)] and 0 <= appendix <= 10 and
            body+appendix < len(pages), "body or appendix exceeds venue limit")
    early = "\n".join(pages[:min(3,body)])
    for name in ("Figure", "Table"):
        require(re.search(r"\b"+name+r"\s*1\s*[:.]", early), f"{name} 1 missing from first three pages")
    require(not any("??" in page for page in pages), "unresolved PDF reference")
    require(str(metadata.get("/Author","")).strip().casefold() in ("","anonymous","anonymous authors"),
            "PDF author metadata")
    _blind(str(metadata), protected)
    for page in pages:
        _blind(page, [])
    for page in pages[:body]+pages[len(pages)-appendix:]:
        _blind(page, protected)
    return {"body_pages":body,"appendix_pages":appendix,"total_pages":len(pages)}


@closed
def audit_paper(root):
    with writer(root):
        s = _context(root)
        report = {"gate":"FAIL","static":"FAIL"}
        try:
            fingerprint = _fingerprint(root)
            report.update(static_audit(root))
            report["static"] = "PASS"
            pdf, starts = _compile(root)
            from pypdf import PdfReader
            doc = PdfReader(io.BytesIO(pdf),strict=True)
            pages = [p.extract_text() for p in doc.pages]
            report.update(check_pages(pages, starts, s["venue"], doc.metadata or {}, _identities(root)))
            require(fingerprint == _fingerprint(root), "publication files changed during compilation")
            write(root, PDF, pdf)
            report.update(gate="PASS", inputs=fingerprint, pdf_sha256=digest(pdf))
            write(root, AUDIT, report)
            s["audit_sha256"] = digest(read(root,AUDIT))
            save_state(root,s)
            return report
        except Exception as e:
            report.update(gate="FAIL", blocker=str(e) if isinstance(e,GateFailure) else type(e).__name__)
            write(root, AUDIT, report)
            raise


@closed
def check_g4(root, s):
    static_audit(root)
    report = load(root, AUDIT)
    require(s["audit_sha256"] == digest(read(root, AUDIT)) and report["gate"] == "PASS" and
            report["inputs"] == _fingerprint(root) and report["pdf_sha256"] == digest(read(root,PDF)),
            "G4 requires a fresh passing paper audit")
    return report


def _public_results(root, files):
    """Produce public measurements, never copy the local evaluator bindings or execution receipts."""
    config_path = "eval_harness/config.json"
    config = parse_json(files[config_path])
    public = {key:config[key] for key in ("ablations","cluster_unit","judge_scope") if key in config}
    public.update(dev_split="development",heldout_test_split="heldout")
    files[config_path] = canonical(public)
    metric = load(root,sm.TOPIC)["kill_criteria"]["primary_metric"]
    protected = _identities(root)
    for source,label in ((sm.BASE,"baselines"),(sm.PILOT,"pilot"),(sm.FULL,"main"),
                         (sm.ABLATION,"ablations"),(sm.JUDGE,"heldout")):
        raw = read(root,source)
        _blind(raw.decode("utf8"),protected)
        measurements = []
        for run in parse_json(raw)["runs"]:
            row = {key:run[key] for key in ("method_name","model_id","benchmark","dtype","n_total",
                   "n_effective","parse_fails","truncations","convergence_warnings","cluster_ci95")}
            row["metrics"] = {metric:run["metrics"][metric]}
            row["cost"] = {k:v for k,v in run["cost"].items() if k in COSTS.values()}
            row["hardware"] = {k:run["hardware"][k] for k in ("device_name","peak_vram_gb","wall_seconds")}
            measurements.append(row)
        files["results/"+label+".json"] = canonical(dict(runs=measurements))


def submission_bundle(root, s):
    """Include only anonymous evidence and reproducibility inputs. No review packets or local credentials."""
    from io import BytesIO
    import json
    from zipfile import ZipFile, ZIP_DEFLATED
    check_g4(root,s)
    files = _assets(root)
    files[PDF] = read(root,PDF)
    files["literature/verification_table.csv"] = read(root,"literature/verification_table.csv")
    _public_results(root,files)
    protected = _identities(root)
    for path,raw in files.items():
        _blind(path,protected)
        if path != PDF and not path.startswith("paper/figures/"):
            _blind(raw.decode("utf8"),[] if path.endswith((".bib",".csv")) else protected)
    # Recheck the audited inputs after reading the assets, before creating any file.
    check_g4(root,s)
    manifest = {path:digest(raw) for path,raw in sorted(files.items())}
    output = BytesIO()
    with ZipFile(output,"w",compression=ZIP_DEFLATED) as z:
        for path, data in files.items():
            z.writestr(path,data)
        z.writestr("manifest.json",json.dumps(manifest,sort_keys=True,indent=2))
    dest = "exports/"+Path(root).resolve().name+"_submission.zip"
    write(root,dest,output.getvalue())
    return dest
