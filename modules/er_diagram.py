"""
er_diagram.py : วาดภาพ ER Diagram จากไฟล์ sql/01_schema.sql และ sql/02_overview_plan.sql อัตโนมัติ (ครบทั้ง 18 ตาราง)
"""
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from modules.settings import path  # noqa: E402

# ตำแหน่งกล่อง (x, y มุมบนซ้าย) · ตารางทำงาน calc_ ไม่วาด (เป็นตารางชั่วคราวของการคำนวณ)
LAYOUT = {
    "category": (0.2, 9.6), "blf_class": (0.2, 6.6), "calendar": (0.2, 4.4),
    "product": (4.3, 9.6), "branch": (12.4, 9.6),
    "sales_month": (4.3, 5.4), "stock_month": (4.3, 2.2), "repeat_order": (0.2, 2.0),
    "sales_branch_month": (8.35, 9.6), "display_branch": (12.4, 6.6), "stock_now": (8.35, 6.2),
    "product_health": (8.35, 3.6), "product_action": (12.4, 3.6), "team_feedback": (12.4, 1.25),
    "promo_price": (4.3, 0.15), "product_cost": (0.2, -0.9),
    "group_product_action": (8.35, -0.9), "overview_action_plan": (12.4, -2.35),
}
W, ROW, HEAD = 3.6, 0.27, 0.42


def parse_schema():
    sql_parts = [open(path("sql", "01_schema.sql"), encoding="utf-8").read()]
    for extra in ("02_overview_plan.sql", "30_inv_schema.sql"):   # 30 = ตารางเมนู Inventory Class
        p2 = path("sql", extra)
        if os.path.exists(p2):
            sql_parts.append(open(p2, encoding="utf-8").read())
    sql = "\n\n".join(sql_parts)
    tables = {}
    for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+) \((.*?)\n\);", sql, re.S):
        name, body = m.group(1), m.group(2)
        cols, pk, fks = [], set(), []
        for line in body.splitlines():
            s = line.strip().rstrip(",")
            if not s or s.startswith("--"):
                continue
            s = s.split("--")[0].strip().rstrip(",")
            fk = re.search(r"FOREIGN KEY \((\w+)\)\s+REFERENCES (\w+)\((\w+)\)", s)
            if fk:
                fks.append((fk.group(1), fk.group(2)))
                continue
            pkm = re.match(r"PRIMARY KEY \((.*?)\)", s)
            if pkm:
                pk |= {c.strip() for c in pkm.group(1).split(",")}
                continue
            if s.startswith("CONSTRAINT"):
                continue
            for part in s.split(", "):
                cm = re.match(r"(\w+)\s+([A-Z]+(?:\(\d+(?:,\d+)?\))?)", part.strip())
                if cm:
                    cols.append((cm.group(1), cm.group(2)))
                    if "PRIMARY KEY" in part:
                        pk.add(cm.group(1))
        tables[name] = dict(cols=cols, pk=pk, fks=fks)
    return tables


# ER ของเมนู Inventory Class: ตาราง inv_* 7 ตาราง + ตารางแม่เดิม 3 ตาราง (product / category / calendar)
INV_LAYOUT = {
    "category": (0.2, 9.6), "blf_class": (0.2, 7.6), "inv_group_rule": (0.2, 5.7), "inv_setting": (0.2, 3.6), "repeat_order": (0.2, 1.35),
    "product": (4.3, 9.6), "sales_month": (4.3, 6.35), "stock_month": (4.3, 3.35), "stock_now": (4.3, 1.6),
    "calendar": (8.4, 9.6), "inv_result": (8.4, 7.65), "inv_stock_month": (8.4, 3.0), "product_cost": (8.4, 0.25),
    "inv_kpi_target": (12.5, 9.6), "inv_action_rule": (12.5, 6.05), "inv_action_log": (12.5, 3.0),
}
INV_RESULT_KEEP = ["month_no", "product_id", "product_status", "class_code", "inv_status", "trim_qty", "stock_qty",
                   "repeat_qty", "cover_month", "need_month", "excess_coi", "profit_restock", "rule_no"]


def draw_inventory(out=None):
    """ER Diagram ของเมนู Inventory Class (sql/30_inv_schema.sql)"""
    return draw(out or path("output", "ER_inventory_class.png"), layout=INV_LAYOUT, size=(17, 12.6), ylim=(-1.6, 10.4),
                title="15-6 Bling · Inventory Class DB (MySQL 8 · 16 tables) · PK = Primary Key · FK = Foreign Key · arrow: child -> parent")


def draw(out=None, layout=None, size=(17, 14.8), ylim=(-4.6, 10.4), title=None):
    t = parse_schema()
    layout = layout or LAYOUT
    fig, ax = plt.subplots(figsize=size)
    ax.set_xlim(0, 16.3)
    ax.set_ylim(*ylim)
    ax.axis("off")
    boxes = {}
    for name, (x, y) in layout.items():
        if name not in t:
            continue
        info = t[name]
        fk_cols = {c for c, _ in info["fks"]}
        cols = info["cols"]
        if name == "product_health" and len(cols) > 12:     # ตารางผลลัพธ์ยาว: แสดงคอลัมน์หลัก
            keep = ["as_of_month_no", "product_id", "peer_level", "peer_name", "normal_qty", "cover_month",
                    "score_money", "score_total", "rank_money", "stars", "headline", "keep_selling"]
            cols = [c for c in cols if c[0] in keep] + [("... +%d" % (len(info["cols"]) - len(keep)), "")]
        if name == "inv_result" and len(cols) > 14:
            cols = [c for c in cols if c[0] in INV_RESULT_KEEP] + [("... +%d" % (len(info["cols"]) - len(INV_RESULT_KEEP)), "")]
        h = HEAD + ROW * len(cols) + 0.1
        boxes[name] = (x, y, h)
        ax.add_patch(FancyBboxPatch((x, y - h), W, h, boxstyle="round,pad=0.02",
                                    fc="#fbfaf7", ec="#8a6d3b", lw=1.2))
        ax.add_patch(FancyBboxPatch((x, y - HEAD), W, HEAD, boxstyle="round,pad=0.02",
                                    fc="#8a6d3b", ec="#8a6d3b"))
        ax.text(x + 0.12, y - HEAD / 2, name, va="center", color="white", fontsize=10.5, weight="bold")
        for i, (c, typ) in enumerate(cols):
            yy = y - HEAD - ROW * (i + 0.6)
            tag = "PK" if c in info["pk"] else ""
            tag += (" FK" if tag else "FK") if c in fk_cols else ""
            ax.text(x + 0.12, yy, tag, fontsize=7, color="#a8503f", weight="bold", va="center")
            ax.text(x + 0.62, yy, c, fontsize=8.2, color="#2b2b2b", va="center",
                    weight="bold" if c in info["pk"] else "normal")
            ax.text(x + W - 0.1, yy, typ, fontsize=7, color="#9a948a", va="center", ha="right")
    for name, info in t.items():
        if name not in boxes:
            continue
        for _col, ref in info["fks"]:
            if ref not in boxes:
                continue
            x1, y1, h1 = boxes[name]
            x2, y2, h2 = boxes[ref]
            p1 = (x1 + W / 2, y1 - h1 / 2)
            p2 = (x2 + W / 2, y2 - h2 / 2)
            sx = x1 if x2 < x1 else x1 + W if x2 > x1 + W / 2 else x1 + W / 2
            ex = x2 + W if x2 < x1 else x2 if x2 > x1 + W / 2 else x2 + W / 2
            sy = p1[1] if sx != x1 + W / 2 else (y1 if y2 > y1 else y1 - h1)
            ey = p2[1] if ex != x2 + W / 2 else (y2 - h2 if y2 > y1 else y2)
            ax.annotate("", xy=(ex, ey), xytext=(sx, sy),
                        arrowprops=dict(arrowstyle="-|>", color="#9a948a", lw=0.9,
                                        connectionstyle="arc3,rad=0", shrinkA=2, shrinkB=2, alpha=0.75))
    if title:
        ax.text(8.15, ylim[0] + 0.15, title, fontsize=9, color="#9a948a", ha="center")
    else:
        ax.text(8.15, -4.3, f"Product Health DB (MySQL 8 · {len(boxes)} tables) · PK = Primary Key · FK = Foreign Key · arrow: child -> parent"
                " · calc_* working tables not shown", fontsize=9, color="#9a948a", ha="center")
    out = out or path("output", "ER_diagram.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


if __name__ == "__main__":
    print(draw())
