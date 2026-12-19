"""Clean, editable manuscript. Only cited references and figures travel with the prose."""
import base64
import io
import re
import struct
import zipfile
from html import escape as h

from figures import chart

EN = ("Abstract", "Introduction", "Related work", "Methods", "Results", "Discussion", "Limitations and future work")
SURVEY_EN = (*EN[:2], "Eligibility criteria", "Study comparison", "Thematic synthesis", *EN[5:])


def blocks(p, lang):
    if lang not in ("both","zh","en"):
        raise ValueError("请选择稿件语言。")
    title_en=p.get("agent",{}).get("titleEn")
    yield "title", title_en if lang=="en" and title_en else p["title"]
    if lang=="both" and title_en:
        yield "subtitle", title_en
    if p.get("agent",{}).get("dataKind")=="simulation":
        note={"zh":"模拟研究，结论限于所设数据生成条件。","en":"Simulation study. Findings apply to the specified data-generating process."}
        yield "note", " ".join(note.values()) if lang=="both" else note[lang]
    elif p["demo"] or any(e["synthetic"] for e in p["experiments"]):
        yield "note", "含合成示例，不可作实证引用。 / Includes synthetic examples."
    english = SURVEY_EN if p.get("route")=="survey" else EN
    cited, shown = set(), set()
    for i, s in enumerate(p["sections"]):
        texts = [s[k] for k in ("zh","en") if lang in ("both",k) and s[k]]
        if not texts:
            continue
        yield "heading", {"zh":s["title"],"en":english[i],"both":s["title"]+" · "+english[i]}[lang]
        for text in texts:
            cited.update(re.findall(r"\[([SF]\d+)\]",text))
            for para in text.splitlines():
                if para.strip():
                    yield "text", para
        for f in p["figures"]:
            if f["id"] in cited and f["id"] not in shown:
                shown.add(f["id"])
                yield "figure", f
                yield "note", f'[{f["id"]}] {f["title"]} · [{f["exp"]}] '+f["caption"]+(" · ±1 SD" if f["errors"] else "")
    sources = [s for s in p["sources"] if s["id"] in cited]
    if sources:
        yield "heading", "参考文献" if lang=="zh" else "References"
    for s in sources:
        yield "text", "["+s["id"]+"] "+" · ".join(str(v) for v in
            (s["authors"],s["year"],s["title"],s["doi"],s["url"]) if v)


def print_view(p, lang="both"):
    html = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<title>'+h(p["title"])+'</title><link rel="stylesheet" href="/flow.css"><body class="paper">']
    for kind, content in blocks(p, lang):
        if kind == "figure":
            exp = next(e for e in p["experiments"] if e["id"]==content["exp"])
            html.append(chart(exp,content))
        else:
            tag = {"title":"h1","heading":"h2","subtitle":"h3","text":"p","note":"aside"}[kind]
            html.append(f"<{tag}>{h(content)}</{tag}>")
    return "".join(html).encode()


PKG = "http://schemas.openxmlformats.org/package/2006/"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAW = "http://schemas.openxmlformats.org/drawingml/2006/"


def drawing(i, width, height):
    size = f'cx="5486400" cy="{5486400 * height // width}"'
    return f"""<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline>
      <wp:extent {size}/><wp:docPr id="{i}" name="Figure {i}"/>
      <a:graphic><a:graphicData uri="{DRAW}picture"><pic:pic>
        <pic:nvPicPr><pic:cNvPr id="{i}" name="F{i}.png"/><pic:cNvPicPr/></pic:nvPicPr>
        <pic:blipFill><a:blip r:embed="rId{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
        <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext {size}/></a:xfrm>
        <a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
      </pic:pic></a:graphicData></a:graphic>
    </wp:inline></w:drawing></w:r></w:p>"""


def docx(p, lang, images):
    if not isinstance(images, dict):
        raise ValueError("图表格式错误。")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f"""<Types xmlns="{PKG}content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Default Extension="png" ContentType="image/png"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""")
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}relationships"><Relationship Id="rId1" Type="{OFFICE}/officeDocument" Target="word/document.xml"/></Relationships>')
        links = []
        body = []
        for kind, content in blocks(p,lang):
            if kind=="figure":
                i = int(content["id"][1:])
                raw = base64.b64decode(images.get(content["id"],""),validate=True)
                if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw)<32:
                    raise ValueError("图表渲染失败，请刷新。")
                width, height = struct.unpack(">II", raw[16:24])
                if not (50<=width<=3000 and 20<=height<=3000):
                    raise ValueError("图表尺寸错误。")
                z.writestr(f"word/media/F{i}.png",raw)
                links.append(f'<Relationship Id="rId{i}" Type="{OFFICE}/image" Target="media/F{i}.png"/>')
                body.append(drawing(i,width,height))
                continue
            size = dict(title=36,subtitle=29,heading=30,text=24,note=20)[kind]
            face = "<w:b/>" if kind in ("title","heading") else ""
            keep = "<w:keepNext/>" if face or kind=="subtitle" else ""
            body.append(f"""<w:p><w:pPr>{keep}<w:widowControl/><w:spacing w:before="{240 if kind=='heading' else 0}" w:after="120" w:line="270" w:lineRule="auto"/></w:pPr>
              <w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/>{face}<w:sz w:val="{size}"/></w:rPr>
              <w:t xml:space="preserve">{h(content)}</w:t></w:r></w:p>""")
        z.writestr("word/_rels/document.xml.rels",f'<Relationships xmlns="{PKG}relationships">{"".join(links)}</Relationships>')
        z.writestr("word/document.xml", f"""<w:document xmlns:w="{W}" xmlns:r="{OFFICE}" xmlns:wp="{DRAW}wordprocessingDrawing"
            xmlns:a="{DRAW}main" xmlns:pic="{DRAW}picture"><w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr></w:body></w:document>""")
    return buf.getvalue()
