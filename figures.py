"""The same vector drawing is used by the live preview and the offline archive."""
from html import escape
from math import ceil, floor, log10

PALETTE = ["#087d68", "#e18a3b", "#5578cd", "#ac65a5", "#437f9f", "#999130",
           "#006149", "#cb5549", "#6157b6", "#8e664d", "#079faf", "#566374"]


def num(x):
    return f"{x:.6g}"


def chart(exp, fig):
    points, names = exp["points"], exp["series"]
    bars = fig["kind"] == "bar"
    dims = [(c["mean"], (c["sd"] or 0) if fig["errors"] else 0)
            for p in points for c in p["cells"]]
    low, high = min(m - s for m, s in dims), max(m + s for m, s in dims)
    if bars or fig["zero"]:
        low, high = min(0, low), max(0, high)
    if low == high:
        low, high = low - 1, high + 1
    base = 10 ** floor(log10((high - low) / 4))
    tick = next(v * base for v in [1, 2, 2.5, 5, 10] if v * base >= (high - low) / 5)
    lo, hi = floor(low / tick), ceil(high / tick)
    n, k = len(points), len(names)
    left, right = 76, 782
    top = 52 + 26 * ((k - 1) // 4)
    bottom = top + 226
    width = (right - left) / (n if bars or n == 1 else n - 1)
    def y(v):
        return bottom - (bottom - top) * (v / tick - lo) / (hi - lo)
    def x(i):
        return left + width * (i + (.5 if bars or n == 1 else 0))
    def short(s, length):
        return escape(s if len(s) <= length else s[:length-1] + "…")
    def label(xx, yy, value, align="middle", color="#586976"):
        return f'<text x="{xx:g}" y="{yy:g}" text-anchor="{align}" fill="{color}">{value}</text>'
    def line(a,b,c,d,color,opts=""):
        return f'<path d="M{a:g} {b:g}L{c:g} {d:g}" fill="none" stroke="{color}" {opts}/>'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 {bottom+70}" width="820" height="{bottom+70}" role="img" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="15">',
           f'<title>{escape(fig["title"])}</title><rect width="100%" height="100%" fill="white"/>']
    for j, name in enumerate(names):
        xx, yy = left + 184 * (j % 4), 14 + 26 * (j // 4)
        out.append(f'<circle cx="{xx}" cy="{yy}" r="5" fill="{PALETTE[j]}"/>')
        out.append(label(xx+12, yy+5, short(name, 11), "start", "#314552"))
    for t in range(lo, hi+1):
        yy = y(t*tick)
        out.extend([line(left,yy,right,yy,"#dde6e6",'stroke-dasharray="4 5"' if t != lo else ""),
                    label(left-12, yy+5, f"{t*tick:.4g}", "end")])
    for i,p in enumerate(points):
        if i % ceil(n/8) == 0:
            out.append(label(x(i), bottom+26, short(p["x"], 10 if n <= 8 else 6)))
    out.append(label((left+right)/2,bottom+58,short(fig["axis"], 55)))
    out.append(f'<g transform="translate(16 {(bottom+top)/2}) rotate(-90)">'+
               label(0,0,short(fig["metric"], 17))+'</g>')
    for j, name in enumerate(names):
        color = PALETTE[j]
        if not bars and n > 1:
            coords = " ".join(f'{x(i):g},{y(p["cells"][j]["mean"]):g}' for i,p in enumerate(points))
            out.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="3.1" stroke-linejoin="round" fill="none"/>')
        for i,p in enumerate(points):
            c = p["cells"][j]
            m, sd = c["mean"], c["sd"]
            xx, yy = x(i), y(m)
            hint = f'{name} · {p["x"]}  {num(m)}  n={c["n"]}' + (f'  SD={num(sd)}' if sd is not None else "")
            out.append(f'<g><title>{escape(hint)}</title>')
            if bars:
                w = min(65, width*.74/k)
                xx += w*(j-(k-1)/2)
                out.append(f'<rect x="{xx-w*.43:g}" y="{min(yy,y(0)):g}" width="{w*.86:g}" height="{abs(yy-y(0)):g}" fill="{color}" rx="1.5"/>')
            if not bars:
                out.append(f'<circle cx="{xx:g}" cy="{yy:g}" r="4.4" stroke="{color}" stroke-width="2.6" fill="white"/>')
            # Small uncertainty intervals must stay visible over the point marker.
            if sd and fig["errors"]:
                a, b = y(m+sd), y(m-sd)
                for u,v,r,s in [(xx,a,xx,b),(xx-4,a,xx+4,a),(xx-4,b,xx+4,b)]:
                    out.append(line(u,v,r,s,"#263e48",'stroke-width="1.5"'))
            if k==1 and n<=3 and sd is not None and fig["errors"]:
                summary=f"{m:.4g} ± {sd:.3g}"
                anchor="middle" if bars or n==1 else "start" if i==0 else "end" if i==n-1 else "middle"
                out.append(f'<text x="{xx:g}" y="{y(m+sd)-12:g}" text-anchor="{anchor}" font-weight="600" '
                           f'fill="#263e48" stroke="white" stroke-width="3" paint-order="stroke">{summary}</text>')
            out.append("</g>")
    return "".join(out)+"</svg>"
