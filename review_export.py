"""Standalone, script-free reader and a glossary for bilingual editing tools."""
import csv
import io
import re
from html import escape as h

from figures import chart, num


def terms_csv(terms):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["en", "zh", "note"])
    for line in terms.splitlines():
        if "=" in line:
            zh, en = map(str.strip, line.split("=",1))
            writer.writerow([en, zh, ""])
    return buf.getvalue().encode("utf-8-sig")


STYLE = """
body{margin:0 auto;max-width:950px;padding:4vw;color:#18312b;font:16px/1.8 'Segoe UI','Microsoft YaHei',sans-serif}
h1,h2,h3{line-height:1.45}h2{margin:2em 0 .7em;padding-bottom:.35em;border-bottom:2px solid #dce9e4}
h3{margin-top:1.6em}small,figcaption{color:#566d68}a{color:#056a58;font-weight:600}
p,blockquote,li{white-space:pre-wrap;overflow-wrap:anywhere}p:empty{display:none}
blockquote{background:#f1f7f4;padding:1em;margin:1em 0;border-left:3px solid #298a76}
svg{display:block;width:100%;height:auto}figure{margin:20px 0}table{font-size:14px;border-collapse:collapse}
td,th{padding:6px 12px;text-align:left;border-bottom:1px solid #dae4e0}th{background:#f0f5f3}
article:target,figure:target{background:#f2faf8;outline:6px solid #d9f1e9}
.scroll{overflow:auto}section{scroll-margin-top:2em}
@media print{body{padding:0;font-size:11pt}h2,h3{break-after:avoid}figure,tr{break-inside:avoid}.scroll{overflow:visible}table{font-size:8pt}}
"""


def reader(p, issues):
    refs = {x["id"]:x for k in ("sources","experiments","figures") for x in p[k]}

    def cite(m):
        key=m[1]
        return f'<a href="#{key}">[{key}]</a>' if key in refs else f'<mark>[{key}]</mark>'

    def para(s):
        return "<p>"+re.sub(r"\[([SEF]\d+)\]",cite,h(s))+"</p>"

    out = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           """<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">""",
           f'<title>{h(p["title"])}</title><style>{STYLE}</style><body>',
           f'<small>TRYCE RESEARCH　/　研究复查稿　·　{p["updated"][:10]}　·　修订 {p["rev"]}</small>',
           f'<h1>{h(p["title"])}</h1>',para(p["question"])]
    if p["demo"] or any(e["synthetic"] for e in p["experiments"]):
        out += ["<blockquote>含合成演示数据，不可作实证引用。</blockquote>"]
    out += ['<p><a href="#checks">复查提醒</a>　<a href="#evidence">文献证据</a>　<a href="#experiments">实验与图表</a></p>']
    for s in p["sections"]:
        if s["zh"] or s["en"]:
            out += [f'<h2>{h(s["title"])}</h2>',para(s["zh"]),para(s["en"])]
    out.append('<h2 id="evidence">文献证据</h2>')
    for s in p["sources"]:
        url = h(s["url"])
        out += [f'<article id="{s["id"]}"><h3>[{s["id"]}] {h(s["title"])}</h3>',
                para(" · ".join(str(v) for v in [s["authors"],s["year"],s["doi"],s["origin"],s.get("license")] if v)),
                f'<a href="{url}" rel="noreferrer">查看原文</a>' if url.startswith("https://") else "",
                f'<blockquote>{h(s["quote"] or "仅有题录")}</blockquote>',para(s["note"]),'</article>']
    out.append('<h2 id="experiments">实验与图表</h2>')
    for e in p["experiments"]:
        out += [f'<article id="{e["id"]}"><h3>[{e["id"]}] {h(e["name"])}</h3>',
                para(e["idea"].get("hypothesis","")),para(e["idea"].get("plan","")),para(e["note"]),
                para(f'{e["metric"]} · {e["rows"]} 行'),
                '<div class="scroll"><table><tr>'+"".join(f"<th>{h(k)}</th>" for k in [e["axis"],*e["series"]])+"</tr>"]
        for pt in e["points"]:
            out.append("<tr><td>"+h(pt["x"])+"</td>")
            for c in pt["cells"]:
                sd = " ± "+num(c["sd"]) if c["sd"] is not None else ""
                out.append(f'<td>{num(c["mean"])}{sd} (n={c["n"]})</td>')
            out.append("</tr>")
        out += ['</table></div>']
        if e.get("pairs"):
            for t in e["pairs"]:
                out.append(para(f'{t["name"]} · 均正确 {t["both"]}，由对变错 {t["lost"]}，由错变对 {t["gained"]}，均错误 {t["neither"]}。'))
        if e.get("holdout"):
            t=e["holdout"]
            out.append(para(f'训练 n={t["train_n"]}，开发集 n={t["dev_n"]}，选定 {t["winner"]}。留出集 n={t["test_n"]}，多数类基线 {num(t["baseline"])}%，所选配置 {num(t["selected"])}%。'))
        if e.get("test"):
            t=e["test"]
            out.append(para(f'开发集选定阈值 {t["threshold"]}。留出集 n={t["test_n"]}，基线准确率 {num(t["baseline"])}%，所选配置 {num(t["selected"])}%。'))
        out += [para("CSV · SHA-256 "+e["sha256"]),'</article>']
        for f in p["figures"]:
            if f["exp"]==e["id"]:
                out += [f'<figure id="{f["id"]}"><h3>[{f["id"]}] {h(f["title"])}</h3>',chart(e,f),
                        f'<figcaption>{h(f["caption"])} [{e["id"]}]'+(" · ±1 SD (n≥2)" if f["errors"] else "")+'</figcaption></figure>']
    out.append('<h2 id="checks">复查提醒</h2><ul>')
    out += ['<li>'+h(i["text"])+'</li>' for i in issues]
    out.append("</ul>")
    out += [para(r["note"]) for r in p["reviews"]]
    out.append("</body></html>")
    return "\n".join(out).encode()
