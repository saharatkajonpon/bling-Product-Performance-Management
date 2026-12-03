"""
charts.py : วาดกราฟของแต่ละ insight (matplotlib) บันทึกเป็น PNG ใน output/charts/
SQL วาดกราฟไม่ได้ จึงใช้ Python ส่วนนี้ (ตัวเลขทั้งหมดมาจาก SQL)
"""
import os

import matplotlib

from modules.settings import CFG, path

if CFG.get("SHOW_CHARTS", "yes").lower() != "yes" or os.environ.get("PH_NO_WINDOW"):
    matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

# ฟอนต์ไทย: Windows มี Tahoma/Leelawadee, Mac มี Thonburi, Linux มี Loma/Noto
_THAI = ["Tahoma", "Leelawadee UI", "Leelawadee", "Thonburi", "Sukhumvit Set",
         "Noto Sans Thai", "Loma", "Garuda", "Sarabun", "TH Sarabun New"]
_have = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in _THAI if f in _have] + ["DejaVu Sans"]
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.spines.right"] = False

# สีชุดเดียวกับระบบ LIFESTYLE MKT
INK, MUTED, ACCENT, GOOD, BAD = "#1A1A1A", "#C9C5BF", "#111111", "#2B7446", "#AE3636"


def save(fig, name):
    os.makedirs(path("output", "charts"), exist_ok=True)
    p = path("output", "charts", f"{name}.png")
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    if matplotlib.get_backend().lower() != "agg":
        plt.show()
    plt.close(fig)
    return p


def bar(labels, values, title, ylabel, name, highlight=None, value_fmt="{:,.0f}", ref_line=None):
    svg_bar(labels, values, title, ylabel, name, highlight, value_fmt, ref_line)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    colors = [ACCENT if (highlight is not None and i == highlight) else MUTED for i in range(len(values))]
    bars = ax.bar(labels, [v or 0 for v in values], color=colors)
    for b, v in zip(bars, values):
        ax.annotate(value_fmt.format(v or 0), (b.get_x() + b.get_width() / 2, b.get_height()),
                    ha="center", va="bottom", fontsize=9, color=INK, xytext=(0, 2), textcoords="offset points")
    if ref_line is not None:
        ax.axhline(ref_line, color=INK, lw=0.8, ls="--")
    ax.set_title(title, fontsize=12, color=INK, loc="left")
    ax.set_ylabel(ylabel, color=MUTED)
    ax.tick_params(colors=INK, labelsize=9)
    return save(fig, name)


def pareto(values, title, name):
    """มูลค่าเรียงมากไปน้อย + เส้นสะสม %"""
    svg_pareto(values, title, name)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    total = sum(values) or 1
    cum, s = [], 0
    for v in values:
        s += v
        cum.append(100 * s / total)
    x = range(1, len(values) + 1)
    ax.bar(x, values, color=MUTED)
    ax.set_xlabel("ลำดับสินค้า (มูลค่ามากไปน้อย)", color=MUTED)
    ax.set_ylabel("มูลค่าที่ต้องระบาย (บาท)", color=MUTED)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax2 = ax.twinx()
    ax2.plot(x, cum, color=ACCENT, lw=2)
    ax2.axhline(80, color=INK, lw=0.8, ls="--")
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("สะสม %", color=ACCENT)
    ax2.spines["top"].set_visible(False)
    ax.set_title(title, fontsize=12, color=INK, loc="left")
    return save(fig, name)


def paired_bars(labels, a, b, la, lb, title, ylabel, name, value_fmt="{:,.0f}"):
    svg_paired(labels, a, b, la, lb, title, ylabel, name, value_fmt)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    w = 0.38
    xs = range(len(labels))
    b1 = ax.bar([x - w / 2 for x in xs], [v or 0 for v in a], w, color=ACCENT, label=la)
    b2 = ax.bar([x + w / 2 for x in xs], [v or 0 for v in b], w, color=MUTED, label=lb)
    for bars, vals in ((b1, a), (b2, b)):
        for bb, v in zip(bars, vals):
            ax.annotate(value_fmt.format(v or 0), (bb.get_x() + bb.get_width() / 2, bb.get_height()),
                        ha="center", va="bottom", fontsize=8, xytext=(0, 2), textcoords="offset points")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.legend(frameon=False, fontsize=9)
    ax.set_title(title, fontsize=12, color=INK, loc="left")
    return save(fig, name)


def heatmap(row_labels, col_labels, matrix, title, name, xlabel="สถานะปัจจุบัน", ylabel="สถานะเมื่อ 3 เดือนก่อน"):
    """ตารางความร้อน (Transition Matrix) แสดงการเปลี่ยนกลุ่มสินค้า + สร้างไฟล์ SVG แบบชี้ดูตัวเลข"""
    svg_heatmap(row_labels, col_labels, matrix, title, name, xlabel, ylabel)
    if not row_labels or not col_labels:
        return None
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    vmax = max((max(r) for r in matrix if r), default=1) or 1
    ax.imshow(matrix, cmap="YlOrBr", vmin=0, vmax=vmax, aspect="auto")
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels, fontsize=9, color=INK)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels, fontsize=9, color=INK)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=9)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    for i, r in enumerate(matrix):
        row_sum = sum(r) or 1
        for j, v in enumerate(r):
            txt_color = "#FFFFFF" if v > vmax * 0.55 else INK
            pct_val = 100.0 * v / row_sum
            ax.text(j, i, f"{v:,}\n({pct_val:.0f}%)", ha="center", va="center", fontsize=8.5, color=txt_color)
    ax.set_title(title, fontsize=12, color=INK, loc="left", pad=10)
    return save(fig, name)


def show_image(file_path, title=""):
    """เปิดรูป (เช่น ER diagram) ในหน้าต่างของ Python เอง ไม่ต้องเปิดโปรแกรมดูรูป"""
    import matplotlib.image as mpimg
    img = mpimg.imread(file_path)
    fig, ax = plt.subplots(figsize=(14, 9.5))
    ax.imshow(img)
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=12, color=INK, loc="left")
    fig.tight_layout()
    if matplotlib.get_backend().lower() != "agg":
        plt.show()
    plt.close(fig)


# ---------- กราฟแบบ SVG: เอาเมาส์ชี้แท่งแล้วเห็นตัวเลข (ใช้ในหน้าแอป Jupyter) ----------
# วาดจากตัวเลขชุดเดียวกับรูป PNG ด้านบน บันทึกเป็น output/charts/<ชื่อ>.svg
_SVG_CSS = ("<style>.pc text{font-family:'Sukhumvit Set',Tahoma,sans-serif}.pc .b rect{transition:opacity .15s}"
            ".pc .b:hover rect{opacity:.75}.pc .tip{opacity:0;pointer-events:none;transition:opacity .12s}"
            ".pc .b:hover .tip{opacity:1}</style>")


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _nice_max(v):
    if v <= 0:
        return 1
    import math
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * e:
            return m * e
    return 10 * e


def _tip(x, y, text, W):
    w = 12 + 7.2 * len(text)
    x = min(max(x - w / 2, 4), W - w - 4)
    return (f'<g class="tip"><rect x="{x:.0f}" y="{y - 30:.0f}" width="{w:.0f}" height="24" rx="8" fill="#111"/>'
            f'<text x="{x + w / 2:.0f}" y="{y - 13:.0f}" fill="#fff" font-size="12" text-anchor="middle">{_esc(text)}</text></g>')


def _frame(title, ylabel, ymax, W, H, L, T, B, fmt):
    out = [f'<svg class="pc" viewBox="0 0 {W} {H}" width="100%" style="max-width:{int(W * 1.15)}px" xmlns="http://www.w3.org/2000/svg">{_SVG_CSS}',
           f'<text x="{L}" y="22" font-size="15" font-weight="600" fill="{INK}">{_esc(title)}</text>',
           f'<text x="12" y="{T - 10}" font-size="11" fill="#8A8785">{_esc(ylabel)}</text>']
    for i in range(5):
        v = ymax * i / 4
        y = H - B - (H - T - B) * i / 4
        out.append(f'<line x1="{L}" x2="{W - 12}" y1="{y:.1f}" y2="{y:.1f}" stroke="#EEECE9"/>'
                   f'<text x="{L - 6}" y="{y + 4:.1f}" font-size="11" fill="#8A8785" text-anchor="end">{_esc(fmt(v))}</text>')
    return out


def svg_bar(labels, values, title, ylabel, name, highlight=None, value_fmt="{:,.0f}", ref_line=None):
    W, H, L, T, B = 820, 380, 64, 52, 48
    vals = [v or 0 for v in values]
    ymax = _nice_max(max(vals + [ref_line or 0]))
    sy = lambda v: H - B - (H - T - B) * v / ymax  # noqa: E731
    out = _frame(title, ylabel, ymax, W, H, L, T, B, lambda v: f"{v:,.0f}" if ymax >= 10 else f"{v:,.1f}")
    n = max(len(vals), 1)
    step = (W - 12 - L) / n
    bw = min(step * .62, 90)
    for i, (lb, v) in enumerate(zip(labels, vals)):
        x = L + step * i + (step - bw) / 2
        c = ACCENT if (highlight is not None and i == highlight) else MUTED
        out.append(f'<g class="b"><rect x="{x:.1f}" y="{sy(v):.1f}" width="{bw:.1f}" height="{H - B - sy(v):.1f}" rx="6" fill="{c}"/>'
                   f'<text x="{x + bw / 2:.1f}" y="{sy(v) - 6:.1f}" font-size="12" text-anchor="middle" fill="{INK}">{_esc(value_fmt.format(v))}</text>'
                   f'<text x="{x + bw / 2:.1f}" y="{H - B + 18}" font-size="12" text-anchor="middle" fill="#4A4848">{_esc(lb)}</text>'
                   + _tip(x + bw / 2, sy(v) - 18, f"{lb} : {value_fmt.format(v)} {ylabel}".strip(), W) + "</g>")
    if ref_line is not None:
        out.append(f'<line x1="{L}" x2="{W - 12}" y1="{sy(ref_line):.1f}" y2="{sy(ref_line):.1f}" stroke="{INK}" stroke-dasharray="5 4"/>')
    _svg_save(name, out)


def svg_pareto(values, title, name):
    W, H, L, T, B = 820, 380, 76, 52, 40
    vals = [v or 0 for v in values]
    total = sum(vals) or 1
    ymax = _nice_max(max(vals or [1]))
    sy = lambda v: H - B - (H - T - B) * v / ymax  # noqa: E731
    sp = lambda p: H - B - (H - T - B) * p / 100  # noqa: E731
    out = _frame(title, "บาท · เส้น = สะสม %", ymax, W, H, L, T, B, lambda v: f"{v:,.0f}")
    n = max(len(vals), 1)
    step = (W - 52 - L) / n
    s, pts = 0, []
    for i, v in enumerate(vals):
        s += v
        p = 100 * s / total
        x = L + step * i
        pts.append(f"{x + step / 2:.1f},{sp(p):.1f}")
        out.append(f'<g class="b"><rect x="{x:.1f}" y="{T}" width="{max(step, 1):.1f}" height="{H - T - B}" fill="transparent"/>'
                   f'<rect x="{x + step * .1:.1f}" y="{sy(v):.1f}" width="{max(step * .8, .6):.1f}" height="{H - B - sy(v):.1f}" fill="{MUTED}"/>'
                   + _tip(x + step / 2, T + 30, f"อันดับ {i + 1} : {v:,.0f} บาท · สะสม {p:.0f}%", W) + "</g>")
    out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{ACCENT}" stroke-width="2" pointer-events="none"/>')
    out.append(f'<line x1="{L}" x2="{W - 52}" y1="{sp(80):.1f}" y2="{sp(80):.1f}" stroke="{INK}" stroke-dasharray="5 4" pointer-events="none"/>'
               f'<text x="{W - 48}" y="{sp(80) + 4:.1f}" font-size="11" fill="{INK}">80%</text>')
    out.append(f'<text x="{(L + W) / 2:.0f}" y="{H - 12}" font-size="11" fill="#8A8785" text-anchor="middle">ลำดับสินค้า (มูลค่ามากไปน้อย)</text>')
    _svg_save(name, out)


def svg_paired(labels, a, b, la, lb, title, ylabel, name, value_fmt="{:,.0f}"):
    W, H, L, T, B = 820, 380, 64, 64, 48
    a = [v or 0 for v in a]
    b = [v or 0 for v in b]
    ymax = _nice_max(max(a + b + [0]))
    sy = lambda v: H - B - (H - T - B) * v / ymax  # noqa: E731
    out = _frame(title, ylabel, ymax, W, H, L, T, B, lambda v: f"{v:,.1f}" if ymax < 10 else f"{v:,.0f}")
    out.append(f'<rect x="{L}" y="32" width="12" height="12" rx="3" fill="{ACCENT}"/><text x="{L + 18}" y="42" font-size="12" fill="#4A4848">{_esc(la)}</text>'
               f'<rect x="{L + 160}" y="32" width="12" height="12" rx="3" fill="{MUTED}"/><text x="{L + 178}" y="42" font-size="12" fill="#4A4848">{_esc(lb)}</text>')
    n = max(len(labels), 1)
    step = (W - 12 - L) / n
    bw = min(step * .34, 44)
    for i, lab in enumerate(labels):
        cx = L + step * i + step / 2
        for v, c, x, nm in ((a[i], ACCENT, cx - bw - 2, la), (b[i], MUTED, cx + 2, lb)):
            out.append(f'<g class="b"><rect x="{x:.1f}" y="{sy(v):.1f}" width="{bw:.1f}" height="{H - B - sy(v):.1f}" rx="5" fill="{c}"/>'
                       f'<text x="{x + bw / 2:.1f}" y="{sy(v) - 5:.1f}" font-size="11" text-anchor="middle" fill="{INK}">{_esc(value_fmt.format(v))}</text>'
                       + _tip(x + bw / 2, sy(v) - 16, f"{lab} · {nm} : {value_fmt.format(v)}", W) + "</g>")
        out.append(f'<text x="{cx:.1f}" y="{H - B + 18}" font-size="11.5" text-anchor="middle" fill="#4A4848">{_esc(lab)}</text>')
    _svg_save(name, out)


def svg_heatmap(row_labels, col_labels, matrix, title, name, xlabel="สถานะปัจจุบัน", ylabel="สถานะเมื่อ 3 เดือนก่อน"):
    if not row_labels or not col_labels:
        return
    W, L, T, B, R = 820, 128, 66, 52, 24
    nrows, ncols = len(row_labels), len(col_labels)
    cw = (W - L - R) / max(ncols, 1)
    ch = 54
    H = T + nrows * ch + B
    vmax = max((max(r) for r in matrix if r), default=1) or 1
    out = [
        f'<svg class="pc" viewBox="0 0 {W} {H}" width="100%" style="max-width:{int(W * 1.05)}px" xmlns="http://www.w3.org/2000/svg">{_SVG_CSS}',
        f'<text x="16" y="24" font-size="15" font-weight="600" fill="{INK}">{_esc(title)}</text>',
        f'<text x="{L + (W - L - R) / 2:.0f}" y="{H - 12}" font-size="11.5" fill="#8A8785" text-anchor="middle">{_esc(xlabel)}</text>',
        f'<text x="16" y="46" font-size="11" fill="#8A8785">{_esc(ylabel)} \\ {_esc(xlabel)}</text>',
    ]
    for j, cl in enumerate(col_labels):
        cx = L + j * cw + cw / 2
        out.append(f'<text x="{cx:.1f}" y="{T - 10}" font-size="12" font-weight="600" fill="{INK}" text-anchor="middle">{_esc(cl)}</text>')
    for i, (rl, row) in enumerate(zip(row_labels, matrix)):
        ry = T + i * ch
        row_sum = sum(row) or 1
        out.append(f'<text x="{L - 10}" y="{ry + ch / 2 + 4:.1f}" font-size="12" font-weight="600" fill="{INK}" text-anchor="end">{_esc(rl)}</text>')
        for j, v in enumerate(row):
            cx = L + j * cw
            ratio = min(max(v / vmax, 0.0), 1.0)
            # warm cream (#F7F3EC) -> amber-brown (#7C4A1F)
            r_c = int(247 - ratio * (247 - 124))
            g_c = int(243 - ratio * (243 - 74))
            b_c = int(236 - ratio * (236 - 31))
            fill = f"rgb({r_c},{g_c},{b_c})"
            tc = "#FFFFFF" if ratio > 0.55 else INK
            sub_tc = "#F4ECE2" if ratio > 0.55 else "#6F6860"
            pct_v = 100.0 * v / row_sum
            tip_txt = f"{rl} -> {col_labels[j]} : {v:,} ตัว ({pct_v:.1f}% ของกลุ่มเดิม)"
            out.append(
                f'<g class="b"><rect x="{cx + 3:.1f}" y="{ry + 3:.1f}" width="{cw - 6:.1f}" height="{ch - 6:.1f}" rx="8" fill="{fill}" stroke="#E6DDD1"/>'
                f'<text x="{cx + cw / 2:.1f}" y="{ry + ch / 2 - 2:.1f}" font-size="13" font-weight="700" fill="{tc}" text-anchor="middle">{v:,}</text>'
                f'<text x="{cx + cw / 2:.1f}" y="{ry + ch / 2 + 14:.1f}" font-size="10.5" fill="{sub_tc}" text-anchor="middle">({pct_v:.0f}%)</text>'
                + _tip(cx + cw / 2, max(ry - 2, 34), tip_txt, W) + "</g>"
            )
    _svg_save(name, out)


def _svg_save(name, parts):
    os.makedirs(path("output", "charts"), exist_ok=True)
    with open(path("output", "charts", f"{name}.svg"), "w", encoding="utf-8") as f:
        f.write("".join(parts) + "</svg>")
