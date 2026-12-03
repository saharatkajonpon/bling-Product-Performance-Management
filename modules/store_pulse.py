"""
store_pulse.py : หน้าแรกแบบ 3 ชั้น (ชีพจรร้าน -> วินิจฉัยรายหมวด -> กดทะลุไปจัดการ)
และสะพานเชื่อมส่งรายการจากหน้า Insight เข้าสู่ตาราง Task (group_product_action) พร้อมตัววัดผล 30 วัน

- ตัวเลขทั้งหมดคำนวณจาก SQL โดยตรง (product_health, sales_month, stock_now, category, product_action)
- แสดงวันที่ยอดขายล่าสุดแยกจากวันที่บันทึกสต็อกชัดเจน เพื่อความโปร่งใสในการตัดสินใจจริง
"""
import datetime
from html import escape as _e

from modules import group_page as GP
from modules.importer import no_to_ym
from modules.textlog import log as _log

LOW_STOCK_SQL = "(h.stock_qty <= 0 OR (h.cover_month IS NOT NULL AND h.cover_month < h.should_have_month))"


def _mb(v):
    if v is None:
        return "-"
    v = float(v)
    return f"฿{v / 1e6:,.1f} ล้าน" if abs(v) >= 1e6 else f"฿{v:,.0f}"


def _pct(v):
    if v is None:
        return "-"
    sign = "+" if float(v) > 0 else ""
    return f"{sign}{float(v):.1f}%"


def pulse_metrics(db, m, scope):
    """ชั้นที่ 1: ชีพจรของร้านวันนี้ + วันที่ข้อมูล + สัญญาณเตือน 3 ด้าน (SQL ทั้งหมด)"""
    val_expr, cost_join, has_cost = GP.valuation(db)
    base_from = (
        "FROM product_health h JOIN product p ON p.product_id = h.product_id "
        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id " + cost_join +
        "WHERE h.as_of_month_no = ? AND " + scope
    )
    ov = db.one(
        "SELECT COUNT(*) AS n_all, "
        "       SUM(CASE WHEN h.decision <> 'เลิกขายแล้ว' THEN 1 ELSE 0 END) AS n_act, "
        "       SUM(COALESCE(h.normal_baht, 0)) AS normal_baht, "
        "       SUM(CASE WHEN h.stock_qty > 0 THEN h.stock_qty * (" + val_expr + ") ELSE 0 END) AS total_stock_val, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stock_qty > 0 THEN h.stock_qty * (" + val_expr + ") ELSE 0 END) AS clear_val, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' THEN 1 ELSE 0 END) AS clear_n, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stars >= 3 AND h.headline NOT LIKE 'เลิกขายแล้ว%' THEN 1 ELSE 0 END) AS hidden_n, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stars >= 3 AND h.headline NOT LIKE 'เลิกขายแล้ว%' "
        "                THEN h.stock_qty * (" + val_expr + ") ELSE 0 END) AS hidden_val, "
        "       SUM(CASE WHEN h.decision = 'ดัน' THEN 1 ELSE 0 END) AS push_n, "
        "       SUM(CASE WHEN h.decision IN ('ดัน', 'จับตา') AND " + LOW_STOCK_SQL + " THEN 1 ELSE 0 END) AS low_n, "
        "       SUM(CASE WHEN h.age_month < 6 AND h.score_launch >= 60 THEN 1 ELSE 0 END) AS new_star_n, "
        "       SUM(CASE WHEN h.age_month < 6 AND h.score_launch >= 60 AND " + LOW_STOCK_SQL + " THEN 1 ELSE 0 END) AS new_star_low_n "
        + base_from, (m,)
    ) or {}

    # ยอดขาย 3 เดือนล่าสุด เทียบช่วงเดียวกันปีก่อน (เฉพาะสินค้าในขอบเขตพอร์ต)
    sales_yoy = db.one(
        "SELECT SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3_ly, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3_ly "
        "FROM sales_month s JOIN product p ON p.product_id = s.product_id "
        "LEFT JOIN stock_now sn ON sn.product_id = p.product_id "
        "WHERE " + scope + " AND (s.month_no BETWEEN ? AND ? OR s.month_no BETWEEN ? AND ?)",
        (m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12),
    ) or {}

    b3 = float(sales_yoy.get("b3") or 0)
    b3_ly = float(sales_yoy.get("b3_ly") or 0)
    q3 = int(sales_yoy.get("q3") or 0)
    q3_ly = int(sales_yoy.get("q3_ly") or 0)
    yoy_baht_pct = (100.0 * (b3 - b3_ly) / b3_ly) if b3_ly > 0 else None
    yoy_qty_pct = (100.0 * (q3 - q3_ly) / q3_ly) if q3_ly > 0 else None

    # วันที่บันทึกสต็อกล่าสุด (แยกให้ชัดจากเดือนยอดขาย)
    st_row = db.one("SELECT MAX(updated_at) AS d FROM stock_now") or {}
    stock_date = str(st_row.get("d") or "")[:10]

    # จำนวนรุ่นที่หลุดจาก "ดัน" ใน 3 เดือน (ถ้ามีข้อมูลย้อนหลัง 3 เดือนใน product_health)
    drop_row = db.one(
        "SELECT COUNT(*) AS n FROM product_health a "
        "JOIN product_health b ON b.product_id = a.product_id AND b.as_of_month_no = ? "
        "WHERE a.as_of_month_no = ? AND a.decision = 'ดัน' AND b.decision <> 'ดัน'",
        (m, m - 3),
    ) or {}

    tot_st = float(ov.get("total_stock_val") or 0)
    clr_st = float(ov.get("clear_val") or 0)
    clear_share = (100.0 * clr_st / tot_st) if tot_st > 0 else 0.0
    healthy_share = max(0.0, 100.0 - clear_share)

    return dict(
        ym=no_to_ym(m),
        ym_3m=f"{no_to_ym(m - 2)} – {no_to_ym(m)}",
        stock_date=stock_date or "ไม่ทราบวันที่",
        has_cost=has_cost,
        n_all=int(ov.get("n_all") or 0),
        n_act=int(ov.get("n_act") or 0),
        normal_baht=float(ov.get("normal_baht") or 0),
        b3=b3, b3_ly=b3_ly, q3=q3, q3_ly=q3_ly,
        yoy_baht_pct=yoy_baht_pct, yoy_qty_pct=yoy_qty_pct,
        total_stock_val=tot_st, clear_val=clr_st,
        clear_share=clear_share, healthy_share=healthy_share,
        clear_n=int(ov.get("clear_n") or 0),
        hidden_n=int(ov.get("hidden_n") or 0),
        hidden_val=float(ov.get("hidden_val") or 0),
        push_n=int(ov.get("push_n") or 0),
        low_n=int(ov.get("low_n") or 0),
        dropped_n=int(drop_row.get("n") or 0),
        new_star_n=int(ov.get("new_star_n") or 0),
        new_star_low_n=int(ov.get("new_star_low_n") or 0),
    )


def category_diagnosis(db, m, scope, limit=6):
    """ชั้นที่ 2: วินิจฉัยรายหมวดสินค้า (ยอด 3 ด. เทียบปีก่อน + ของค้าง + ของไม่พอ + ดาวรุ่ง พร้อมกัน)"""
    val_expr, cost_join, _ = GP.valuation(db)
    rows = db.query(
        "WITH cat_h AS ("
        "  SELECT c.mch1_name AS cat, COUNT(*) AS n_all, "
        "         SUM(CASE WHEN h.decision = 'ดัน' THEN 1 ELSE 0 END) AS push_n, "
        "         SUM(CASE WHEN h.decision = 'เคลียร์' THEN 1 ELSE 0 END) AS clear_n, "
        "         SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stock_qty > 0 THEN h.stock_qty * (" + val_expr + ") ELSE 0 END) AS clear_val, "
        "         SUM(CASE WHEN h.decision IN ('ดัน', 'จับตา') AND " + LOW_STOCK_SQL + " THEN 1 ELSE 0 END) AS low_n, "
        "         SUM(CASE WHEN h.age_month < 6 AND h.score_launch >= 60 THEN 1 ELSE 0 END) AS new_n, "
        "         SUM(COALESCE(h.normal_baht, 0)) AS normal_baht "
        "  FROM product_health h JOIN product p ON p.product_id = h.product_id "
        "  JOIN category c ON c.mch_code = p.mch_code "
        "  LEFT JOIN stock_now sn ON sn.product_id = h.product_id " + cost_join +
        "  WHERE h.as_of_month_no = ? AND " + scope + " GROUP BY c.mch1_name"
        "), cat_s AS ("
        "  SELECT c.mch1_name AS cat, "
        "         SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3, "
        "         SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3_ly, "
        "         SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3, "
        "         SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3_ly "
        "  FROM sales_month s JOIN product p ON p.product_id = s.product_id "
        "  JOIN category c ON c.mch_code = p.mch_code "
        "  LEFT JOIN stock_now sn ON sn.product_id = p.product_id "
        "  WHERE " + scope + " AND (s.month_no BETWEEN ? AND ? OR s.month_no BETWEEN ? AND ?) "
        "  GROUP BY c.mch1_name"
        ") "
        "SELECT h.cat, h.n_all, h.push_n, h.clear_n, h.clear_val, h.low_n, h.new_n, h.normal_baht, "
        "       COALESCE(s.b3, 0) AS b3, COALESCE(s.b3_ly, 0) AS b3_ly, "
        "       COALESCE(s.q3, 0) AS q3, COALESCE(s.q3_ly, 0) AS q3_ly "
        "FROM cat_h h LEFT JOIN cat_s s ON s.cat = h.cat "
        "ORDER BY COALESCE(s.b3, h.normal_baht) DESC, h.clear_val DESC LIMIT ?",
        (m, m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12, int(limit)),
    )
    for r in rows:
        q3, q3_ly = float(r.get("q3") or 0), float(r.get("q3_ly") or 0)
        b3, b3_ly = float(r.get("b3") or 0), float(r.get("b3_ly") or 0)
        r["yoy_qty"] = (100.0 * (q3 - q3_ly) / q3_ly) if q3_ly > 0 else None
        r["yoy_baht"] = (100.0 * (b3 - b3_ly) / b3_ly) if b3_ly > 0 else None
    # เลือกหมวดนำร่อง: หมวดขายหลักที่ทั้งยอดลดลง (หรือมีของค้างสูง) และมีทั้งของค้าง+ของไม่พอพร้อมกัน
    mixed = [r for r in rows if int(r["clear_n"] or 0) > 0 and int(r["low_n"] or 0) > 0]
    pilot = None
    if mixed:
        falling = [r for r in mixed if (r["yoy_qty"] or 0) < 0]
        pilot = max(falling or mixed, key=lambda r: float(r["b3"] or 0))
    elif rows:
        pilot = rows[0]
    return rows, pilot


PULSE_CSS = """
<style>
.sp-wrap{display:flex;flex-direction:column;gap:16px;margin:0 0 18px}
.sp-hero{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 22px;
  display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.sp-hero-k{font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--pearl-muted);font-weight:600;margin-bottom:4px}
.sp-hero-h{font-size:19px;font-weight:700;color:var(--pearl-ink);line-height:1.35;margin:0}
.sp-hero-badges{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.sp-badge{display:inline-flex;align-items:center;gap:5px;background:var(--pearl-inset);border:1px solid var(--pearl-line);
  border-radius:999px;padding:4px 11px;font-size:12px;color:var(--pearl-muted);white-space:nowrap}
.sp-badge b{color:var(--pearl-ink);font-weight:600}
.sp-badge.warn{background:rgba(217,119,6,.10);border-color:rgba(217,119,6,.32);color:#B45309}
.sp-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
@media (max-width:860px){.sp-kpis{grid-template-columns:1fr}}
.sp-kpi{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 20px}
.sp-kpi .lb{font-size:12.5px;color:var(--pearl-muted);font-weight:500}
.sp-kpi .v{font-size:28px;font-weight:700;color:var(--pearl-ink);margin:6px 0 4px;line-height:1.15;letter-spacing:-.02em}
.sp-kpi .sub{font-size:12.5px;color:var(--pearl-muted);line-height:1.45}
.sp-kpi .sub b{color:var(--pearl-ink)}
.sp-kpi.ok .v{color:#15803D} .sp-kpi.bad .v{color:#B91C1C} .sp-kpi.wait .v{color:#B45309}
.sp-grid2{display:grid;grid-template-columns:1.15fr 1fr;gap:16px;align-items:stretch}
@media (max-width:980px){.sp-grid2{grid-template-columns:1fr}}
.sp-flow{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 20px;
  display:flex;flex-direction:column;gap:10px}
.sp-flow-h{font-size:15.5px;font-weight:700;color:var(--pearl-ink);margin:0 0 2px}
.sp-flow-s{font-size:12.5px;color:var(--pearl-muted);margin:0 0 6px}
.sp-step{display:flex;gap:12px;align-items:center;text-align:left;width:100%;background:var(--pearl-inset);
  border:1px solid var(--pearl-line);border-radius:14px;padding:13px 15px;cursor:pointer;font:inherit;color:var(--pearl-ink);
  transition:transform .12s,border-color .15s,background .15s}
.sp-step:hover{transform:translateY(-1px);border-color:var(--pearl-ink)}
.sp-step.primary{background:linear-gradient(135deg,rgba(16,185,129,.12),rgba(56,189,248,.10));border-color:rgba(16,185,129,.38)}
.sp-step-no{width:28px;height:28px;border-radius:999px;background:var(--pearl-card);border:1px solid var(--pearl-line);
  display:grid;place-items:center;font-size:13px;font-weight:700;flex:none;color:var(--pearl-ink)}
.sp-step.primary .sp-step-no{background:#10B981;border-color:#10B981;color:#06281E}
.sp-step-body{flex:1;min-width:0}
.sp-step-t{font-size:14.5px;font-weight:700;color:var(--pearl-ink);margin:0 0 2px}
.sp-step-d{font-size:12.5px;color:var(--pearl-muted);line-height:1.4;margin:0}
.sp-step-go{font-size:16px;color:var(--pearl-muted);flex:none}
.sp-cat-card{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 20px}
.sp-cat-card h3{font-size:15.5px;font-weight:700;margin:0 0 4px;color:var(--pearl-ink)}
.sp-cat-card .sub{font-size:12.5px;color:var(--pearl-muted);margin:0 0 12px}
.sp-neg{color:#B91C1C;font-weight:600}
.sp-pos{color:#15803D;font-weight:600}
.ppm-shell.theme-dark .sp-badge.warn{background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.32);color:#FCD34D}
.ppm-shell.theme-dark .sp-kpi.ok .v,.ppm-shell.theme-dark .sp-pos,.ppm-shell.theme-dark .ppm table.t td.sp-pos{color:#4ADE80 !important}
.ppm-shell.theme-dark .sp-kpi.bad .v,.ppm-shell.theme-dark .sp-neg,.ppm-shell.theme-dark .ppm table.t td.sp-neg{color:#F87171 !important}
.ppm-shell.theme-dark .sp-kpi.wait .v{color:#FBBF24 !important}
.ppm-shell.theme-dark .sp-step.primary{background:linear-gradient(135deg,rgba(16,185,129,.16),rgba(56,189,248,.10));border-color:rgba(74,222,128,.40)}
</style>
"""


def pulse_html(db, m, scope, bus_fn, groups_card_html=""):
    """เรนเดอร์หน้าแรกแบบเรียบหรู โล่ง อ่านจบใน 20 วินาที ไม่มีส่วนซ้ำซ้อน"""
    pm = pulse_metrics(db, m, scope)
    cats, _ = category_diagnosis(db, m, scope, limit=6)
    val_note = "ต้นทุนจริง" if pm["has_cost"] else "ราคาอ้างอิง (เดโม)"
    yoy_txt = f"{_pct(pm['yoy_baht_pct'])} เทียบปีก่อน" if pm["yoy_baht_pct"] is not None else "ไม่มีปีก่อนเทียบ"
    yoy_cls = "ok" if (pm["yoy_baht_pct"] or 0) >= 0 else "bad"
    qty_yoy = pm["yoy_qty_pct"]
    qty_txt = f"{_pct(qty_yoy)}" if qty_yoy is not None else "-"

    hero = (
        f'<div class="sp-hero" data-code="ov-pulse">'
        f'<div><div class="sp-hero-k">ภาพรวมร้าน · เดือน {_e(pm["ym"])}</div>'
        f'<h2 class="sp-hero-h">ตอนนี้มี 2 โจทย์พร้อมกัน: ของค้าง {pm["clear_n"]:,} รุ่น แต่รุ่นขายดีของไม่พอ {pm["low_n"]:,} รุ่น</h2></div>'
        f'<div class="sp-hero-badges">'
        f'<span class="sp-badge"><b>ยอดขายถึง</b> {_e(pm["ym"])}</span>'
        f'<span class="sp-badge warn"><b>สต็อก ณ</b> {_e(pm["stock_date"])}</span>'
        f'<span class="sp-badge"><b>มูลค่า:</b> {_e(val_note)}</span>'
        f'</div></div>'
    )

    kpis = (
        f'<div class="sp-kpis" data-code="ov-pulse">'
        f'<div class="sp-kpi {yoy_cls}"><div class="lb">ยอดขาย 3 เดือนล่าสุด ({_e(pm["ym_3m"])})</div>'
        f'<div class="v">{_mb(pm["b3"])}</div>'
        f'<div class="sub">{_e(yoy_txt)} · <b>ขายได้ {pm["q3"]:,} ชิ้น</b> ({_e(qty_txt)})</div></div>'
        f'<div class="sp-kpi bad"><div class="lb">ของค้างในคลัง (ควรหยุดสั่ง / ระบาย)</div>'
        f'<div class="v">{pm["clear_n"]:,} รุ่น</div>'
        f'<div class="sub">คิดเป็น <b>{pm["clear_share"]:.0f}%</b> ของมูลค่าคลัง ({_mb(pm["clear_val"])})</div></div>'
        f'<div class="sp-kpi wait"><div class="lb">รุ่นขายดีและจับตาที่ของไม่พอ</div>'
        f'<div class="v">{pm["low_n"]:,} รุ่น</div>'
        f'<div class="sub">รวมสินค้าใหม่ดาวรุ่งที่ของไม่พอ <b>{pm["new_star_low_n"]:,} รุ่น</b></div></div>'
        f'</div>'
    )

    flow_col = (
        f'<div class="sp-flow" data-code="ov-pulse">'
        f'<div><div class="sp-flow-h">เริ่มทำงานวันนี้ (3 ขั้นตอนง่าย ๆ)</div>'
        f'<div class="sp-flow-s">กดเลือกงานที่ต้องการ ระบบพาไปหน้าจัดการทันที</div></div>'
        f'<button type="button" class="sp-step primary" {bus_fn("goto:plan")}>'
        f'<span class="sp-step-no">1</span>'
        f'<div class="sp-step-body"><div class="sp-step-t">วางแผนสั่งซื้อรายโรงงาน &amp; จัดสรรงบ</div>'
        f'<div class="sp-step-d">เลือกโรงงานที่ถึงรอบ → กรอกงบ → ดูว่ารุ่นไหนตามของ / เติมเพิ่ม / พักสั่ง</div></div>'
        f'<span class="sp-step-go">→</span></button>'
        f'<button type="button" class="sp-step" {bus_fn("goto:ins:clear")}>'
        f'<span class="sp-step-no">2</span>'
        f'<div class="sp-step-body"><div class="sp-step-t">ดูรายชื่อของค้างที่ควรระบายก่อน</div>'
        f'<div class="sp-step-d">คัดรุ่นที่เงินจมสูงที่สุด พร้อมดูว่าลดราคาช่วงไหนแล้วขายออกจริง</div></div>'
        f'<span class="sp-step-go">→</span></button>'
        f'<button type="button" class="sp-step" {bus_fn("goto:task")}>'
        f'<span class="sp-step-no">3</span>'
        f'<div class="sp-step-body"><div class="sp-step-t">ติดตามงานที่สั่งทีมไว้ (Task)</div>'
        f'<div class="sp-step-d">ดูคิวงานที่มอบหมายให้จัดซื้อและการตลาด พร้อมติ๊กลบหรือล้างงานที่เสร็จ</div></div>'
        f'<span class="sp-step-go">→</span></button>'
        f'</div>'
    )

    mid_grid = f'<div class="sp-grid2">{groups_card_html}{flow_col}</div>' if groups_card_html else flow_col

    cat_rows_html = "".join(
        f'<tr><td><b>{_e(r["cat"])}</b></td>'
        f'<td class="r">{_mb(r["b3"])}</td>'
        f'<td class="r {"sp-neg" if (r["yoy_qty"] or 0) < 0 else "sp-pos"}">{int(r["q3"] or 0):,} ชิ้น ({_pct(r["yoy_qty"])})</td>'
        f'<td class="r">{int(r["low_n"] or 0):,} รุ่น</td>'
        f'<td class="r"><b>{int(r["clear_n"] or 0):,} รุ่น</b> <span class="muted small">({_mb(r["clear_val"])})</span></td></tr>'
        for r in cats
    )
    cat_card = (
        f'<div class="sp-cat-card" data-code="ov-catdiag">'
        f'<h3>สรุป 6 หมวดขายหลักของร้าน</h3>'
        f'<div class="sub">เทียบยอดขาย 3 เดือน (บาทและชิ้น) คู่กับจำนวนรุ่นที่ของไม่พอและของค้างในหมวดเดียวกัน</div>'
        f'<table class="t"><thead><tr><th>หมวดสินค้า</th><th class="r">ยอดขาย 3 เดือน</th>'
        f'<th class="r">ขายได้ (ชิ้น · เทียบปีก่อน)</th><th class="r">ของไม่พอ</th><th class="r">ของค้าง (มูลค่า)</th></tr></thead>'
        f'<tbody>{cat_rows_html}</tbody></table></div>'
    )

    return f'{PULSE_CSS}<div class="sp-wrap">{hero}{kpis}{mid_grid}{cat_card}</div>'


def send_insight_to_task(db, kind, top=10, category=""):
    """ส่ง Top รายการจากหน้า Insight เข้าตาราง Task (group_product_action) พร้อมทีมผู้รับผิดชอบและกำหนดวัดผล 30 วัน"""
    GP.ensure_tables(db)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    due_str = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    cat_filter = (category or "").strip()

    if kind == "clear":
        sql = (
            "SELECT ph.product_id, c.mch1_name, a.action_qty AS qty, a.action_text AS method, "
            "       a.action_qty * COALESCE(NULLIF(pc.coi, 0), b.own_price, pr.price) AS val "
            "FROM product_health ph JOIN calc_param cp ON cp.m = ph.as_of_month_no "
            "JOIN product_action a ON a.as_of_month_no = ph.as_of_month_no AND a.product_id = ph.product_id "
            "     AND a.action_text LIKE 'ระบาย%' "
            "JOIN product pr ON pr.product_id = ph.product_id JOIN category c ON c.mch_code = pr.mch_code "
            "JOIN calc_base b ON b.product_id = ph.product_id "
            "LEFT JOIN product_cost pc ON pc.product_id = ph.product_id "
            + ("WHERE c.mch1_name = ? " if cat_filter else "")
            + "ORDER BY val DESC, ph.product_id LIMIT ?"
        )
        rows = db.query(sql, (cat_filter, int(top)) if cat_filter else (int(top),))
        up = [
            ("clear", r["product_id"],
             f"[จัดซื้อ/การตลาด] ระบาย {int(r['qty'] or 0):,} ชิ้น + ห้ามสั่งซ้ำ",
             f"Insight 1 (#{i} · {r['mch1_name']} · มูลค่า {_mb(r['val'])}) · ทบทวน {due_str}: วัดชิ้นค้างที่ลดลง",
             now_str)
            for i, r in enumerate(rows, 1)
        ]
    elif kind == "short":
        rows = db.query(
            "SELECT ph.product_id, ph.decision, ph.cover_month, ph.should_have_month, "
            "       ph.normal_baht, c.mch1_name "
            "FROM product_health ph JOIN calc_param cp ON cp.m = ph.as_of_month_no "
            "JOIN product pr ON pr.product_id = ph.product_id JOIN category c ON c.mch_code = pr.mch_code "
            "WHERE ph.decision IN ('ดัน', 'จับตา') AND "
            "      (ph.stock_qty <= 0 OR (ph.cover_month IS NOT NULL AND ph.cover_month < ph.should_have_month)) "
            "ORDER BY ph.normal_baht DESC, ph.product_id LIMIT ?",
            (int(top),),
        )
        up = [
            (GP.GROUP_KEY.get(r["decision"], "good"), r["product_id"],
             "[จัดซื้อ] เช็กของรอเข้า/เติมสต็อกก่อนของขาด",
             f"Insight 5/6 (#{i} · {r['mch1_name']} · ยอดขายเฉลี่ยสำหรับวางแผน {_mb(r['normal_baht'])}/เดือน) · ทบทวน {due_str}: วัดวันขาดสต็อก",
             now_str)
            for i, r in enumerate(rows, 1)
        ]
    elif kind == "grow":
        rows = db.query(
            "SELECT ph.product_id, ph.rank_launch, ph.launch_n, ph.normal_baht, c.mch1_name, "
            "       CASE WHEN ph.stock_qty <= 0 OR (ph.cover_month IS NOT NULL AND ph.cover_month < ph.should_have_month) "
            "            THEN 1 ELSE 0 END AS need_stock "
            "FROM product_health ph JOIN calc_param cp ON cp.m = ph.as_of_month_no "
            "JOIN product pr ON pr.product_id = ph.product_id JOIN category c ON c.mch_code = pr.mch_code "
            "WHERE ph.age_month < 6 AND ph.score_launch >= 60 "
            "ORDER BY need_stock DESC, ph.normal_baht DESC, ph.product_id LIMIT ?",
            (int(top),),
        )
        up = [
            ("good", r["product_id"],
             "[จัดซื้อ/VM] เติมของดาวรุ่งก่อนดัน" if r["need_stock"] else "[VM/การตลาด] เพิ่มจุดโชว์สินค้าดาวรุ่ง",
             f"Insight 7 (#{i} · {r['mch1_name']} · เปิดตัวอันดับ {r['rank_launch']}/{int(r['launch_n'] or 0) + 1}) · ทบทวน {due_str}: วัดยอดขายต่อสาขา",
             now_str)
            for i, r in enumerate(rows, 1)
        ]
    else:
        return 0, due_str

    if up:
        db.upsert("group_product_action",
                  ["group_key", "product_id", "action_text", "note", "updated_at"],
                  up, ["group_key", "product_id"])
        db.conn.commit()
        _log("ส่งงานจาก Insight เข้า Task", f"kind={kind} | cat={cat_filter or 'all'} | {len(up)} รุ่น | review={due_str}")
    return len(up), due_str
