"""
store_pulse.py : หน้าแรกแบบ 3 ชั้น (ชีพจรร้าน -> วินิจฉัยรายหมวด -> กดทะลุไปจัดการ)
และสะพานเชื่อมส่งรายการจากหน้า Insight เข้าสู่ตาราง Task (group_product_action) พร้อมตัววัดผล 30 วัน

- ตัวเลขทั้งหมดคำนวณจาก SQL โดยตรง (product_health, sales_month, stock_now, category, product_action)
- แสดงวันที่ยอดขายล่าสุดแยกจากวันที่บันทึกสต็อกชัดเจน เพื่อความโปร่งใสในการตัดสินใจจริง
"""
import datetime
import math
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


CLEAR_STOCK_SQL = "h.decision = 'เคลียร์' AND h.stock_qty > 0"
CLEAR_QTY_SQL = "LEAST(h.stock_qty, COALESCE(ca.qty, 0))"


def _cost_basis(db, alias="h"):
    """คืน (cost_expr, cost_join, cost_mode) โดยใช้ต้นทุนจริงจาก product_cost เมื่อมีข้อมูล
    และสลับเป็นต้นทุนจำลอง 50% ของราคาขายจริงเฉลี่ยในชุดเดโม (ติดป้ายชัดเจน ไม่เปิดเผยทุนจริงบริษัท)"""
    has_real = bool(
        db.table_exists("product_cost")
        and (db.one("SELECT COUNT(*) AS n FROM product_cost WHERE coi > 0") or {}).get("n")
    )
    if has_real:
        return (
            "pc.coi",
            f"LEFT JOIN product_cost pc ON pc.product_id = {alias}.product_id AND pc.coi > 0 ",
            "real",
        )
    if db.table_exists("calc_price_now"):
        return (
            "ROUND(COALESCE(NULLIF(cb.own_price, 0), NULLIF(p.price, 0) * 0.65) * 0.50, 2)",
            f"LEFT JOIN calc_price_now cb ON cb.product_id = {alias}.product_id ",
            "mock",
        )
    return "ROUND(NULLIF(p.price, 0) * 0.325, 2)", "", "mock"


def _capital_basis(db):
    """คืน (val_expr, joins, cost_mode) รวม action_qty ของรายการที่เสนอให้ระบาย"""
    ca_join = (
        " LEFT JOIN (SELECT as_of_month_no, product_id, MAX(action_qty) AS qty "
        "FROM product_action WHERE action_text LIKE 'ระบาย%' AND action_qty > 0 "
        "GROUP BY as_of_month_no, product_id) ca "
        "ON ca.product_id = h.product_id AND ca.as_of_month_no = h.as_of_month_no "
    )
    val_expr, cost_join, cost_mode = _cost_basis(db, "h")
    return val_expr, ca_join + cost_join, cost_mode


def pulse_metrics(db, m, scope):
    """ชั้นที่ 1: ภาพรวมฐานต้นทุน (ทุนคงคลัง · ทุนขายออก/เดือน & กำไรขั้นต้น · ฝั่งบวม · ฝั่งขาด)"""
    val_expr, cost_join, cost_mode = _capital_basis(db)
    s_val_expr, s_cost_join, _ = _cost_basis(db, "s")
    base_from = (
        "FROM product_health h JOIN product p ON p.product_id = h.product_id "
        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id " + cost_join +
        "WHERE h.as_of_month_no = ? AND " + scope
    )
    ov = db.one(
        "SELECT COUNT(*) AS n_all, "
        "       SUM(CASE WHEN h.decision <> 'เลิกขายแล้ว' THEN 1 ELSE 0 END) AS n_act, "
        "       SUM(CASE WHEN h.stock_qty > 0 THEN 1 ELSE 0 END) AS stock_sku_n, "
        "       SUM(COALESCE(h.normal_baht, 0)) AS normal_baht, "
        f"       SUM(CASE WHEN h.stock_qty > 0 THEN h.stock_qty * ({val_expr}) END) AS total_stock_val, "
        f"       SUM(CASE WHEN {CLEAR_STOCK_SQL} THEN h.stock_qty * ({val_expr}) END) AS clear_val, "
        f"       SUM(CASE WHEN {CLEAR_STOCK_SQL} THEN {CLEAR_QTY_SQL} ELSE 0 END) AS clear_qty, "
        f"       SUM(CASE WHEN {CLEAR_STOCK_SQL} AND ca.qty > 0 "
        f"                THEN {CLEAR_QTY_SQL} * ({val_expr}) END) AS clear_action_val, "
        f"       SUM(CASE WHEN h.stock_qty > 0 AND ({val_expr}) IS NULL THEN 1 ELSE 0 END) AS missing_cost_n, "
        f"       SUM(CASE WHEN {CLEAR_STOCK_SQL} AND ca.qty > 0 AND ({val_expr}) IS NULL "
        "                THEN 1 ELSE 0 END) AS missing_action_cost_n, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' THEN 1 ELSE 0 END) AS clear_n, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stars >= 3 AND h.headline NOT LIKE 'เลิกขายแล้ว%' THEN 1 ELSE 0 END) AS hidden_n, "
        "       SUM(CASE WHEN h.decision = 'เคลียร์' AND h.stars >= 3 AND h.headline NOT LIKE 'เลิกขายแล้ว%' "
        f"                THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS hidden_val, "
        "       SUM(CASE WHEN h.decision = 'ดัน' THEN 1 ELSE 0 END) AS push_n, "
        "       SUM(CASE WHEN h.decision IN ('ดัน', 'จับตา') AND " + LOW_STOCK_SQL + " THEN 1 ELSE 0 END) AS low_n, "
        "       SUM(CASE WHEN h.decision IN ('ดัน', 'จับตา') AND " + LOW_STOCK_SQL + " THEN COALESCE(h.normal_baht, 0) ELSE 0 END) AS low_rev_m, "
        f"       SUM(CASE WHEN h.decision IN ('ดัน', 'จับตา') AND {LOW_STOCK_SQL} AND h.stock_qty > 0 "
        f"                THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS low_stock_val, "
        "       SUM(CASE WHEN h.age_month < 6 AND h.score_launch >= 60 THEN 1 ELSE 0 END) AS new_star_n, "
        "       SUM(CASE WHEN h.age_month < 6 AND h.score_launch >= 60 AND " + LOW_STOCK_SQL + " THEN 1 ELSE 0 END) AS new_star_low_n "
        + base_from, (m,)
    ) or {}

    # ยอดขายและทุนขายออก 3 เดือนล่าสุด เทียบช่วงเดียวกันปีก่อน (เฉพาะสินค้าในขอบเขตพอร์ต)
    sales_yoy = db.one(
        "SELECT SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.sales_baht ELSE 0 END) AS b3_ly, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3, "
        "       SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3_ly, "
        f"       SUM(CASE WHEN s.month_no BETWEEN ? AND ? AND ({s_val_expr}) IS NOT NULL THEN s.qty * ({s_val_expr}) ELSE 0 END) AS cogs3, "
        f"       SUM(CASE WHEN s.month_no BETWEEN ? AND ? AND ({s_val_expr}) IS NOT NULL THEN s.sales_baht ELSE 0 END) AS b3_with_cost, "
        f"       COUNT(DISTINCT CASE WHEN s.month_no BETWEEN ? AND ? AND s.qty > 0 AND ({s_val_expr}) IS NULL THEN s.product_id END) AS missing_cogs_n "
        "FROM sales_month s JOIN product p ON p.product_id = s.product_id "
        "LEFT JOIN stock_now sn ON sn.product_id = p.product_id "
        + s_cost_join +
        "WHERE " + scope + " AND (s.month_no BETWEEN ? AND ? OR s.month_no BETWEEN ? AND ?)",
        (m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12,
         m - 2, m, m - 2, m, m - 2, m,
         m - 2, m, m - 14, m - 12),
    ) or {}

    b3 = float(sales_yoy.get("b3") or 0)
    b3_ly = float(sales_yoy.get("b3_ly") or 0)
    q3 = int(sales_yoy.get("q3") or 0)
    q3_ly = int(sales_yoy.get("q3_ly") or 0)
    cogs3 = float(sales_yoy.get("cogs3") or 0)
    b3_with_cost = float(sales_yoy.get("b3_with_cost") or 0)
    missing_cogs_n = int(sales_yoy.get("missing_cogs_n") or 0)
    yoy_baht_pct = (100.0 * (b3 - b3_ly) / b3_ly) if b3_ly > 0 else None
    yoy_qty_pct = (100.0 * (q3 - q3_ly) / q3_ly) if q3_ly > 0 else None

    rev_m = b3 / 3.0
    cogs_m = cogs3 / 3.0
    gp_m = (b3_with_cost - cogs3) / 3.0 if b3_with_cost > 0 else None
    gp_pct = (100.0 * (b3_with_cost - cogs3) / b3_with_cost) if b3_with_cost > 0 else None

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
    missing_cost_n = int(ov.get("missing_cost_n") or 0)
    clear_share = 100.0 * clr_st / tot_st if tot_st > 0 and missing_cost_n == 0 else None
    cost_cover_m = (tot_st / cogs_m) if (tot_st > 0 and cogs_m > 0) else None

    return dict(
        ym=no_to_ym(m),
        ym_3m=f"{no_to_ym(m - 2)} – {no_to_ym(m)}",
        stock_date=stock_date or "ไม่ทราบวันที่",
        cost_mode=cost_mode,
        is_mock_cost=(cost_mode == "mock"),
        has_cost=(ov.get("total_stock_val") is not None),
        n_all=int(ov.get("n_all") or 0),
        n_act=int(ov.get("n_act") or 0),
        stock_sku_n=int(ov.get("stock_sku_n") or 0),
        normal_baht=float(ov.get("normal_baht") or 0),
        b3=b3, b3_ly=b3_ly, q3=q3, q3_ly=q3_ly,
        rev_m=rev_m, cogs_m=cogs_m, gp_m=gp_m, gp_pct=gp_pct,
        cost_cover_m=cost_cover_m,
        missing_cogs_n=missing_cogs_n,
        yoy_baht_pct=yoy_baht_pct, yoy_qty_pct=yoy_qty_pct,
        total_stock_val=tot_st, clear_val=clr_st,
        clear_share=clear_share,
        clear_qty=int(ov.get("clear_qty") or 0),
        clear_action_val=ov.get("clear_action_val"),
        missing_cost_n=missing_cost_n,
        missing_action_cost_n=int(ov.get("missing_action_cost_n") or 0),
        clear_n=int(ov.get("clear_n") or 0),
        hidden_n=int(ov.get("hidden_n") or 0),
        hidden_val=float(ov.get("hidden_val") or 0),
        push_n=int(ov.get("push_n") or 0),
        low_n=int(ov.get("low_n") or 0),
        low_rev_m=float(ov.get("low_rev_m") or 0),
        low_stock_val=float(ov.get("low_stock_val") or 0),
        dropped_n=int(drop_row.get("n") or 0),
        new_star_n=int(ov.get("new_star_n") or 0),
        new_star_low_n=int(ov.get("new_star_low_n") or 0),
    )


def category_diagnosis(db, m, scope, limit=6, order_by_capital=False):
    """ชั้นที่ 2: วินิจฉัยรายหมวดสินค้า (ทุนคงคลัง + ทุนขายออก/ด. + หมุนทุนกี่ด. + ของค้าง + ของขาด)"""
    val_expr, cost_join, _ = _capital_basis(db)
    s_val_expr, s_cost_join, _ = _cost_basis(db, "s")
    order = "h.stock_val DESC, " if order_by_capital else ""
    rows = db.query(
        "WITH cat_h AS ("
        "  SELECT c.mch1_name AS cat, COUNT(*) AS n_all, "
        "         SUM(CASE WHEN h.decision = 'ดัน' THEN 1 ELSE 0 END) AS push_n, "
        "         SUM(CASE WHEN h.decision = 'เคลียร์' THEN 1 ELSE 0 END) AS clear_n, "
        f"         SUM(CASE WHEN h.stock_qty > 0 THEN h.stock_qty * ({val_expr}) END) AS stock_val, "
        f"         SUM(CASE WHEN {CLEAR_STOCK_SQL} AND ca.qty > 0 "
        f"                  THEN {CLEAR_QTY_SQL} * ({val_expr}) END) AS clear_val, "
        f"         SUM(CASE WHEN {CLEAR_STOCK_SQL} AND ca.qty > 0 AND ({val_expr}) IS NULL "
        "                  THEN 1 ELSE 0 END) AS missing_action_cost_n, "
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
        "         SUM(CASE WHEN s.month_no BETWEEN ? AND ? THEN s.qty ELSE 0 END) AS q3_ly, "
        f"         SUM(CASE WHEN s.month_no BETWEEN ? AND ? AND ({s_val_expr}) IS NOT NULL THEN s.qty * ({s_val_expr}) ELSE 0 END) AS cogs3 "
        "  FROM sales_month s JOIN product p ON p.product_id = s.product_id "
        "  JOIN category c ON c.mch_code = p.mch_code "
        "  LEFT JOIN stock_now sn ON sn.product_id = p.product_id " + s_cost_join +
        "  WHERE " + scope + " AND (s.month_no BETWEEN ? AND ? OR s.month_no BETWEEN ? AND ?) "
        "  GROUP BY c.mch1_name"
        ") "
        "SELECT h.cat, h.n_all, h.push_n, h.clear_n, h.stock_val, h.clear_val, h.missing_action_cost_n, h.low_n, h.new_n, h.normal_baht, "
        "       COALESCE(s.b3, 0) AS b3, COALESCE(s.b3_ly, 0) AS b3_ly, "
        "       COALESCE(s.q3, 0) AS q3, COALESCE(s.q3_ly, 0) AS q3_ly, "
        "       COALESCE(s.cogs3, 0) AS cogs3 "
        "FROM cat_h h LEFT JOIN cat_s s ON s.cat = h.cat "
        f"ORDER BY {order}COALESCE(s.b3, h.normal_baht) DESC, h.cat LIMIT ?",
        (m, m - 2, m, m - 14, m - 12, m - 2, m, m - 14, m - 12, m - 2, m,
         m - 2, m, m - 14, m - 12, int(limit)),
    )
    for r in rows:
        q3, q3_ly = float(r.get("q3") or 0), float(r.get("q3_ly") or 0)
        b3, b3_ly = float(r.get("b3") or 0), float(r.get("b3_ly") or 0)
        cogs_m = float(r.get("cogs3") or 0) / 3.0
        st_v = float(r.get("stock_val") or 0)
        r["cogs_m"] = cogs_m
        r["cost_cover_m"] = (st_v / cogs_m) if (st_v > 0 and cogs_m > 0) else None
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


def portfolio_grades_and_repeat(db, m, scope, stock_date=""):
    """สรุปสถานะ Discontinued/Clearance + แบ่ง 3 เกรดอายุของล้น + ภาพรวม Repeat ค้าง (ฐานมูลค่าทุน)"""
    val_expr, cost_join, cost_mode = _cost_basis(db, "h")
    base_from = (
        "FROM product_health h JOIN product p ON p.product_id = h.product_id "
        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id " + cost_join +
        "WHERE h.as_of_month_no = ? AND " + scope
    )
    rep_expr = "COALESCE(sn.repeat_qty, h.repeat_qty, 0)"
    st_row = db.one(
        "SELECT "
        "  SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%discon%' AND h.stock_qty > 0 THEN 1 ELSE 0 END) AS disc_n, "
        "  SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%discon%' AND h.stock_qty > 0 THEN h.stock_qty ELSE 0 END) AS disc_qty, "
        f" SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%discon%' AND h.stock_qty > 0 THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS disc_val, "
        "  SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%clear%' AND h.stock_qty > 0 THEN 1 ELSE 0 END) AS clr_st_n, "
        "  SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%clear%' AND h.stock_qty > 0 THEN h.stock_qty ELSE 0 END) AS clr_st_qty, "
        f" SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%clear%' AND h.stock_qty > 0 THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS clr_st_val, "
        "  SUM(CASE WHEN (LOWER(COALESCE(p.status, '')) LIKE '%discon%' OR LOWER(COALESCE(p.status, '')) LIKE '%clear%') "
        "                AND h.stock_qty > 0 AND COALESCE(h.age_month, 0) > 12 THEN 1 ELSE 0 END) AS dc_gt12_n, "
        f" SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%discon%' AND {rep_expr} > 0 THEN 1 ELSE 0 END) AS disc_rep_n, "
        f" SUM(CASE WHEN LOWER(COALESCE(p.status, '')) LIKE '%discon%' AND {rep_expr} > 0 THEN {rep_expr} ELSE 0 END) AS disc_rep_qty, "
        f" SUM(CASE WHEN h.decision = 'เคลียร์' AND {rep_expr} > 0 THEN 1 ELSE 0 END) AS clear_rep_n, "
        f" SUM(CASE WHEN h.decision = 'เคลียร์' AND {rep_expr} > 0 THEN {rep_expr} ELSE 0 END) AS clear_rep_qty, "
        f" SUM(CASE WHEN {rep_expr} > 0 THEN 1 ELSE 0 END) AS all_rep_n, "
        f" SUM(CASE WHEN {rep_expr} > 0 THEN {rep_expr} ELSE 0 END) AS all_rep_qty "
        + base_from, (m,)
    ) or {}

    grade_rows = db.query(
        "SELECT "
        "  CASE WHEN COALESCE(h.age_month, 0) <= 6 THEN 'A' "
        "       WHEN COALESCE(h.age_month, 0) <= 12 THEN 'B' "
        "       ELSE 'C' END AS grade, "
        "  COUNT(*) AS n, "
        "  SUM(h.stock_qty) AS qty, "
        f" SUM(CASE WHEN ({val_expr}) IS NOT NULL THEN h.stock_qty * ({val_expr}) ELSE 0 END) AS val, "
        f" SUM(CASE WHEN {rep_expr} > 0 THEN 1 ELSE 0 END) AS rep_n, "
        f" SUM(CASE WHEN {rep_expr} > 0 THEN {rep_expr} ELSE 0 END) AS rep_qty "
        + base_from +
        " AND h.stock_qty > 0 "
        " AND (h.decision = 'เคลียร์' OR LOWER(COALESCE(p.status, '')) LIKE '%discon%' OR LOWER(COALESCE(p.status, '')) LIKE '%clear%') "
        "GROUP BY grade ORDER BY grade",
        (m,),
    )
    gmap = {r["grade"]: r for r in grade_rows}
    grade_defs = [
        ("A", "เกรด A · เฝ้าดู", "อายุ ≤ 6 ด.", "เช็กยอดช่วงเปิดตัวและสต็อกรายสาขา · พักเติมส่วนเกินก่อน"),
        ("B", "เกรด B · ลดส่วนเกิน", "อายุ 7–12 ด.", "ชะลอ Repeat · โอนให้สาขาที่ขายได้ หรือลองจัดชุด"),
        ("C", "เกรด C · เร่งระบาย", "อายุ > 12 ด.", "เรียงตามทุนจมสูงสุด · ตรวจราคาขั้นต่ำก่อนทำโปร · ทบทวน Repeat ค้าง"),
    ]
    tot_g_val = sum(float(r.get("val") or 0) for r in grade_rows) or 1.0
    grades = []
    for code, title, age_lbl, action in grade_defs:
        r = gmap.get(code) or {}
        val = float(r.get("val") or 0)
        grades.append(dict(
            code=code, title=title, age_lbl=age_lbl, action=action,
            n=int(r.get("n") or 0), qty=int(r.get("qty") or 0),
            val=val, share=100.0 * val / tot_g_val if val > 0 else 0.0,
            rep_n=int(r.get("rep_n") or 0), rep_qty=int(r.get("rep_qty") or 0),
        ))

    overdue_n = 0
    open_ro_skus = 0
    if db.table_exists("repeat_order"):
        ref_date = stock_date if (stock_date and len(stock_date) == 10 and stock_date[4] == "-") else datetime.date.today().isoformat()
        ro = db.one(
            "SELECT COUNT(DISTINCT ro.product_id) AS open_skus, "
            "       SUM(CASE WHEN ro.first_eta IS NOT NULL AND TRIM(ro.first_eta) <> '' "
            "                     AND SUBSTR(TRIM(ro.first_eta), 1, 10) < ? THEN 1 ELSE 0 END) AS overdue_n "
            "FROM repeat_order ro JOIN product p ON p.product_id = ro.product_id "
            "LEFT JOIN stock_now sn ON sn.product_id = p.product_id "
            "WHERE (ro.received_date IS NULL OR TRIM(ro.received_date) = '') AND " + scope,
            (ref_date,),
        ) or {}
        overdue_n = int(ro.get("overdue_n") or 0)
        open_ro_skus = int(ro.get("open_skus") or 0)

    return dict(
        cost_mode=cost_mode,
        disc_n=int(st_row.get("disc_n") or 0),
        disc_qty=int(st_row.get("disc_qty") or 0),
        disc_val=float(st_row.get("disc_val") or 0),
        clr_st_n=int(st_row.get("clr_st_n") or 0),
        clr_st_qty=int(st_row.get("clr_st_qty") or 0),
        clr_st_val=float(st_row.get("clr_st_val") or 0),
        dc_gt12_n=int(st_row.get("dc_gt12_n") or 0),
        disc_rep_n=int(st_row.get("disc_rep_n") or 0),
        disc_rep_qty=int(st_row.get("disc_rep_qty") or 0),
        clear_rep_n=int(st_row.get("clear_rep_n") or 0),
        clear_rep_qty=int(st_row.get("clear_rep_qty") or 0),
        all_rep_n=max(int(st_row.get("all_rep_n") or 0), open_ro_skus),
        all_rep_qty=int(st_row.get("all_rep_qty") or 0),
        overdue_n=overdue_n,
        grades=grades,
    )


PULSE_CSS = """
<style>
.sp-wrap{display:flex;flex-direction:column;gap:16px;margin:0 0 18px}
.sp-hero{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 22px;
  display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
.sp-hero-k{font-size:12px;font-weight:700;letter-spacing:.02em;color:var(--pearl-muted);margin:0 0 4px}
.sp-hero-h{font-size:clamp(1.25rem, 1.9vw, 1.75rem);font-weight:700;color:var(--pearl-ink);line-height:1.35;margin:0 0 8px;letter-spacing:-.02em}
.sp-hero-summary{font-size:.95rem;line-height:1.55;color:var(--pearl-muted);margin:0 0 10px}
.sp-hero-badges{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.sp-hero-cta{display:inline-flex;align-items:center;gap:8px;border:0;border-radius:12px;padding:11px 18px;
  background:#10B981;color:#052E22;font:inherit;font-size:14px;font-weight:700;cursor:pointer;white-space:nowrap;
  transition:transform .12s,filter .15s}
.sp-hero-cta:hover{transform:translateY(-1px);filter:brightness(1.06)}
.sp-badge{display:inline-flex;align-items:center;gap:5px;background:var(--pearl-inset);border:1px solid var(--pearl-line);
  border-radius:999px;padding:4px 11px;font-size:12px;color:var(--pearl-muted);white-space:nowrap}
.sp-badge b{color:var(--pearl-ink);font-weight:600}
.sp-badge.warn{background:rgba(217,119,6,.10);border-color:rgba(217,119,6,.32);color:#B45309}
.sp-badge.ok{background:rgba(22,163,74,.10);border-color:rgba(22,163,74,.28);color:#15803D}
.sp-mock-note{background:rgba(217,119,6,.10);border:1px solid rgba(217,119,6,.32);border-radius:14px;
  padding:10px 16px;font-size:12.5px;line-height:1.5;color:#92400E}
.sp-mock-note b{color:#78350F}
.sp-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px}
@media (max-width:1120px){.sp-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:680px){.sp-kpis{grid-template-columns:1fr}}
.sp-kpi{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:16px 18px;display:flex;flex-direction:column;gap:4px}
.sp-kpi .lb{font-size:12.5px;color:var(--pearl-muted);font-weight:600}
.sp-kpi .v{font-size:clamp(21px, 2vw, 26px);font-weight:700;color:var(--pearl-ink);margin:4px 0 2px;line-height:1.18;letter-spacing:-.02em;white-space:nowrap}
.sp-kpi .sub{font-size:12.2px;color:var(--pearl-muted);line-height:1.45}
.sp-kpi .sub b{color:var(--pearl-ink)}
.sp-kpi .foot{font-size:11.5px;color:var(--pearl-muted);margin-top:auto;padding-top:6px;border-top:1px dashed var(--pearl-line);line-height:1.4}
.sp-kpi.ok .v{color:#15803D} .sp-kpi.bad .v{color:#B91C1C} .sp-kpi.wait .v{color:#B45309}
.sp-cat-card{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 20px}
.sp-cat-card h3{font-size:15.5px;font-weight:700;margin:0 0 4px;color:var(--pearl-ink)}
.sp-cat-card .sub{font-size:12.5px;color:var(--pearl-muted);margin:0 0 12px}
.sp-work{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:10px 22px}
.sp-work h3{margin:9px 0;font-size:1.14rem;color:var(--pearl-ink)}
.sp-case{display:grid;grid-template-columns:minmax(128px,.66fr) minmax(240px,1.55fr) minmax(190px,1fr);
  align-items:center;gap:18px;padding:16px 0;border-top:1px solid var(--pearl-line)}
.sp-case h4{font-size:1rem;margin:0 0 4px;color:var(--pearl-ink)}
.sp-case p{font-size:.91rem;line-height:1.55;color:var(--pearl-ink);margin:0}
.sp-case .sp-case-stat{font-size:1.02rem;font-weight:700}
.sp-case .sp-case-measure{font-size:.83rem;color:var(--pearl-muted);margin-top:4px}
.sp-case-product{display:flex;align-items:center;gap:9px;border:0;border-radius:7px;padding:7px;width:100%;
  background:var(--pearl-inset);color:var(--pearl-ink);font:inherit;text-align:left;cursor:pointer}
.sp-case-product small{display:block;color:var(--pearl-muted);line-height:1.5;font-size:.8rem}
.sp-case-link{display:inline-flex;align-items:center;gap:5px;margin:7px 0 0;border:0;background:transparent;
  padding:0;color:var(--pearl-ink);font:inherit;font-size:.88rem;font-weight:700;text-decoration:underline;cursor:pointer}
.sp-case-link:focus-visible,.sp-case-product:focus-visible,.sp-hero-cta:focus-visible{outline:2px solid currentColor;outline-offset:4px}
.sp-more{border:1px solid var(--pearl-line);border-radius:14px;padding:12px 18px;background:var(--pearl-card);color:var(--pearl-ink)}
.sp-more summary{cursor:pointer;font-weight:600}
.sp-more>div{margin-top:14px}
@media(max-width:880px){.sp-case{grid-template-columns:1fr;gap:9px}.sp-work{padding:8px 16px}}
.sp-neg{color:#B91C1C;font-weight:600}
.sp-pos{color:#15803D;font-weight:600}
.sp-missing{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:600;
  background:rgba(217,119,6,.14);color:#B45309;white-space:nowrap}
.sp-side-tag{display:inline-flex;align-items:center;padding:3px 9px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}
.sp-side-tag.swollen{background:rgba(220,38,38,.12);color:#B91C1C}
.sp-side-tag.short{background:rgba(217,119,6,.14);color:#B45309}
.sp-side-tag.normal{background:var(--pearl-inset);color:var(--pearl-muted)}
.sp-data-prod{display:flex;align-items:center;gap:10px;border:0;padding:0;background:transparent;font:inherit;
  color:var(--pearl-ink);text-align:left;cursor:pointer}
.sp-data-prod b{display:block;font-size:13px;line-height:1.35}
.sp-data-prod:hover b{text-decoration:underline;text-underline-offset:3px}
.sp-data-prod small{display:block;font-size:11.5px;color:var(--pearl-muted)}
.sp-hero-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.sp-hero-subbtn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--pearl-line);border-radius:12px;
  padding:10px 14px;background:var(--pearl-inset);color:var(--pearl-ink);font:inherit;font-size:13px;font-weight:600;
  cursor:pointer;white-space:nowrap}
.sp-hero-subbtn:hover{border-color:var(--pearl-ink)}
.sp-sec-foot{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.sp-port-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.18fr);gap:14px;align-items:stretch}
@media (max-width:1080px){.sp-port-grid{grid-template-columns:1fr}}
.sp-port-grid .ov-glass{margin:0;height:100%;display:flex;flex-direction:column;justify-content:space-between}
.sp-grade-card{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 20px;display:flex;flex-direction:column;gap:12px}
.sp-grade-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}
.sp-grade-head h3{font-size:15.5px;font-weight:700;margin:0;color:var(--pearl-ink)}
.sp-grade-head span{font-size:12px;color:var(--pearl-muted)}
.sp-dc-strip{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
@media (max-width:680px){.sp-dc-strip{grid-template-columns:1fr}}
.sp-dc-box{background:var(--pearl-inset);border:1px solid var(--pearl-line);border-radius:12px;padding:10px 12px}
.sp-dc-box .k{font-size:11.5px;color:var(--pearl-muted);font-weight:600}
.sp-dc-box .v{font-size:16px;font-weight:700;color:var(--pearl-ink);margin:2px 0}
.sp-dc-box .s{font-size:11.5px;color:var(--pearl-muted);line-height:1.4}
.sp-rep-alert{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;
  background:rgba(220,38,38,.09);border:1px solid rgba(220,38,38,.28);border-radius:12px;padding:9px 12px;font-size:12.2px;color:#991B1B;line-height:1.45}
.sp-rep-alert b{color:#7F1D1D}
.sp-rep-btn{border:1px solid rgba(220,38,38,.36);background:transparent;color:inherit;border-radius:9px;padding:5px 10px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}
.sp-rep-btn:hover{background:rgba(220,38,38,.12)}
.sp-g-pill{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}
.sp-g-pill.A{background:rgba(59,130,246,.14);color:#1D4ED8}
.sp-g-pill.B{background:rgba(217,119,6,.15);color:#B45309}
.sp-g-pill.C{background:rgba(220,38,38,.13);color:#B91C1C}
.sp-kpi-strip{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px}
.sp-kpi-chip{background:var(--pearl-inset);border:1px solid var(--pearl-line);border-radius:10px;padding:6px 11px;font-size:12px;color:var(--pearl-muted)}
.sp-kpi-chip b{color:var(--pearl-ink)}
.ppm-shell.theme-dark .sp-rep-alert{background:rgba(248,113,113,.12);border-color:rgba(248,113,113,.32);color:#FECACA}
.ppm-shell.theme-dark .sp-rep-alert b{color:#FEE2E2}
.ppm-shell.theme-dark .sp-g-pill.A{background:rgba(96,165,250,.16);color:#93C5FD}
.ppm-shell.theme-dark .sp-g-pill.B{background:rgba(251,191,36,.16);color:#FCD34D}
.ppm-shell.theme-dark .sp-g-pill.C{background:rgba(248,113,113,.16);color:#FCA5A5}
.ppm-shell.theme-dark .sp-missing{background:rgba(251,191,36,.15);color:#FCD34D}
.ppm-shell.theme-dark .sp-badge.warn{background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.32);color:#FCD34D}
.ppm-shell.theme-dark .sp-badge.ok{background:rgba(74,222,128,.12);border-color:rgba(74,222,128,.30);color:#4ADE80}
.ppm-shell.theme-dark .sp-mock-note{background:rgba(251,191,36,.10);border-color:rgba(251,191,36,.32);color:#FDE68A}
.ppm-shell.theme-dark .sp-mock-note b{color:#FEF3C7}
.ppm-shell.theme-dark .sp-side-tag.swollen{background:rgba(248,113,113,.16);color:#FCA5A5}
.ppm-shell.theme-dark .sp-side-tag.short{background:rgba(251,191,36,.16);color:#FCD34D}
.ppm-shell.theme-dark .sp-kpi.ok .v,.ppm-shell.theme-dark .sp-pos,.ppm-shell.theme-dark .ppm table.t td.sp-pos{color:#4ADE80 !important}
.ppm-shell.theme-dark .sp-kpi.bad .v,.ppm-shell.theme-dark .sp-neg,.ppm-shell.theme-dark .ppm table.t td.sp-neg{color:#F87171 !important}
.ppm-shell.theme-dark .sp-kpi.wait .v{color:#FBBF24 !important}
</style>
"""


def _inventory_target(row):
    return max(0, math.ceil(float(row["should_have_month"] or 0) * float(row["normal_qty"] or 0)))


def _example_evidence(tab, row, is_mock=False):
    stock = int(row["stock_qty"])
    if tab == "hold":
        lbl = "ทุนจำลองส่วนนี้" if is_mock else "ทุนส่วนนี้"
        cost = f' · {lbl} {_mb(row["clear_capital"])}' if row["clear_capital"] is not None else ""
        return f'มี {stock:,} ชิ้น · เสนอระบาย {row["clear_qty"]:,} ชิ้น{cost}'
    incoming = int(row["repeat_qty"])
    reserved = int(row["reserve_qty"])
    balance = stock + incoming - reserved
    remaining = f'เหลือพร้อมขาย {balance:,} ชิ้น (เป้า {_inventory_target(row):,})' if balance >= 0 else f'ยังส่งจองไม่ครบ {-balance:,} ชิ้น'
    return f'ในคลัง {stock:,} · รอเข้า {incoming:,} · จอง {reserved:,} → {remaining}'


def _mock_cost_lookup(db):
    """แผนที่ต้นทุนจำลองรายรหัสสินค้า (ใช้เฉพาะโหมดเดโมที่ product_cost ว่าง)"""
    val_expr, cost_join, _ = _cost_basis(db, "p")
    rows = db.query(f"SELECT p.product_id, ({val_expr}) AS mc FROM product p {cost_join}")
    return {str(r["product_id"]): float(r["mc"]) for r in rows if r.get("mc") is not None and float(r["mc"]) > 0}


def _action_insights(db, m, scope, bus_fn, thumb, is_mock_cost=False):
    from modules.purchase_planner import compute_plan

    plan = compute_plan(db, m, scope, 0)
    hold = [r for r in plan["hold_clear"] if r["clear_qty"] > 0]
    follow = [r for r in plan["follow_up"] if r["true_shortage"] == 0]
    reorder = plan["reorder"]
    if is_mock_cost and hold:
        mc_map = _mock_cost_lookup(db)
        for r in hold:
            if r.get("clear_capital") is None:
                mc = mc_map.get(str(r["product_id"]))
                if mc:
                    r["clear_capital"] = r["clear_qty"] * mc
        hold.sort(key=lambda r: (r["clear_capital"] or 0, r["clear_qty"]), reverse=True)
    # ใช้รุ่นที่ต้องพึ่งของรอเข้าจริงเป็นตัวอย่างก่อน
    follow.sort(key=lambda r: (
        r["reserve_qty"] > r["stock_qty"],
        r["stock_qty"] - r["reserve_qty"] < _inventory_target(r),
    ), reverse=True)

    has_full_cost = bool(hold) and all(r["clear_capital"] is not None for r in hold)
    top = hold[:10]
    total_cost = sum(r["clear_capital"] or 0 for r in hold)
    hold_sample = next(iter(hold), None)
    hold_note = f'จัดซื้อพักเติม การตลาดเริ่มทบทวน {len(top):,} รุ่นแรก' if top else "ยังไม่มีรายการเสนอระบาย"
    if has_full_cost and total_cost > 0:
        top_share = sum(r["clear_capital"] for r in top) / total_cost
        hold_note += f' ซึ่งรวม {top_share:.0%} ของต้นทุน{"จำลอง" if is_mock_cost else ""}ส่วนที่เสนอให้ระบาย'
    hold_stat = f'{len(hold):,} รุ่น · {sum(r["clear_qty"] for r in hold):,} ชิ้นที่เสนอให้ระบาย'
    if total_cost > 0:
        if is_mock_cost:
            cost_scope = "ทุนจำลองที่เสนอระบาย"
        else:
            cost_scope = "ทุนส่วนที่เสนอระบาย" if has_full_cost else "ทุนเฉพาะรุ่นที่ทราบต้นทุน"
        hold_stat = f'{_mb(total_cost)} {cost_scope} · {len(hold):,} รุ่น'
    cases = (
        ("hold", "ฝั่งบวม · พักสั่งและเร่งระบาย", hold_stat, hold_sample, hold_note,
         "เทียบจำนวนชิ้นค้างและต้นทุนส่วนเกิน", "ดูรุ่นที่ควรพักสั่ง"),
        ("follow", "ฝั่งขาด · ตามของที่สั่งไว้แล้ว", f"{len(follow):,} รุ่นรอของเข้าก็พอ", next(iter(follow), None),
         "จัดซื้อยืนยันวันรับ (ETA) ก่อน กรณีมีลูกค้าจองให้กันของไว้",
         "วัดการรับของและส่งลูกค้าตรงนัด", "ดูรายการที่ต้องตาม"),
        ("reorder", "ฝั่งขาด · พิจารณาซื้อเพิ่ม", f"{len(reorder):,} รุ่นยังขาดหลังนับของรอเข้า", next(iter(reorder), None),
         "จัดซื้อเช็กราคาซื้อ แล้วจัดคิวภายใต้งบรวมของร้าน",
         "เทียบจำนวนวันขาดสต็อก", "ดูรายการเสนอซื้อ"),
    )
    cards = []
    for tab, title, stat, row, action, measure, link in cases:
        sample = '<p class="sp-case-measure">ไม่มีตัวอย่างในรอบนี้</p>'
        if row:
            pid, name = row["product_id"], row["product_name"]
            photo = thumb(pid, name, 42) if thumb else ""
            evidence = _example_evidence(tab, row, is_mock=is_mock_cost)
            if tab == "reorder":
                evidence += f' · เสนอเติม {row["order_qty"]:,} ชิ้น'
            sample = (f'<button type="button" class="sp-case-product" {bus_fn("p:" + str(pid))}>'
                      f'{photo}<span><b>{_e(name)}</b><small>{_e(evidence)}</small></span></button>')
        cards.append(
            f'<article class="sp-case"><div><h4>{_e(title)}</h4><p class="sp-case-stat">{_e(stat)}</p></div>'
            f'{sample}<div><p>{_e(action)}</p><p class="sp-case-measure">ครบ 30 วัน {_e(measure)}</p>'
            f'<button type="button" class="sp-case-link" {bus_fn("goto:plan:" + tab)}>{_e(link)} →</button>'
            f'</div></article>'
        )
    kpi_strip = (
        '<div class="sp-kpi-strip">'
        '<span class="sp-kpi-chip"><b>KPI 1 (30 วัน):</b> ทุนส่วนเกินที่ลดลง (บาท)</span>'
        '<span class="sp-kpi-chip"><b>KPI 2 (30 วัน):</b> อัตรามีของพร้อมขายรุ่นขายดี (%)</span>'
        '<span class="sp-kpi-chip"><b>KPI 3 (30 วัน):</b> Repeat เข้าตรงนัด ETA (%)</span>'
        '</div>'
    )
    return '<section class="sp-work"><h3>ขั้นต่อไป: รายการที่ควรจัดการในรอบนี้ &amp; KPI ติดตามผล</h3>' + kpi_strip + "".join(cards) + '</section>'


def product_data_snapshot(db, m, scope, limit=12):
    """ดึงข้อมูลจริงรายรุ่นแบบเทียบฝั่งบวม vs ฝั่งขาด (ทุนคงคลัง, ทุนขายออก/ด., อายุ/เกรด, เหลือพร้อมขาย, จอง, Repeat, ETA)"""
    val_expr, cost_join, cost_mode = _cost_basis(db, "h")
    has_rep_tbl = db.table_exists("repeat_order")
    eta_sel = "ro.next_eta AS next_eta" if has_rep_tbl else "NULL AS next_eta"
    eta_join = (
        "LEFT JOIN (SELECT product_id, MIN(NULLIF(TRIM(first_eta), '')) AS next_eta "
        "           FROM repeat_order WHERE received_date IS NULL OR TRIM(received_date) = '' "
        "           GROUP BY product_id) ro ON ro.product_id = h.product_id "
        if has_rep_tbl else ""
    )
    select_cols = (
        "SELECT h.product_id, COALESCE(p.product_name, h.product_id) AS product_name, "
        "       COALESCE(c.mch1_name, '-') AS cat, COALESCE(p.status, '') AS p_status, "
        "       h.decision, COALESCE(h.age_month, 0) AS age_month, "
        "       COALESCE(h.qty3, 0) AS qty3, COALESCE(h.normal_baht, 0) AS normal_baht, "
        "       h.stock_qty AS h_stock, "
        "       sn.stock_qty AS sn_stock, sn.reserved_qty AS sn_reserved, sn.repeat_qty AS sn_repeat, "
        f"      {eta_sel}, ({val_expr}) AS unit_cost "
        "FROM product_health h "
        "JOIN product p ON p.product_id = h.product_id "
        "LEFT JOIN category c ON c.mch_code = p.mch_code "
        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id "
        f"{eta_join}{cost_join}"
    )
    half = max(1, int(limit) // 2)
    swollen = db.query(
        select_cols
        + f"WHERE h.as_of_month_no = ? AND h.decision = 'เคลียร์' AND h.stock_qty > 0 AND {scope} "
        + f"ORDER BY COALESCE(h.stock_qty * ({val_expr}), 0) DESC, h.stock_qty DESC, h.product_id LIMIT ?",
        (m, half),
    )
    short = db.query(
        select_cols
        + f"WHERE h.as_of_month_no = ? AND h.decision IN ('ดัน', 'จับตา') AND {LOW_STOCK_SQL} AND {scope} "
        + "ORDER BY COALESCE(h.normal_baht, 0) DESC, h.product_id LIMIT ?",
        (m, half),
    )
    rows = []
    seen = set()
    for side, grp in (("swollen", swollen), ("short", short)):
        for r in grp:
            pid = str(r["product_id"])
            if pid not in seen:
                r = dict(r)
                r["side"] = side
                rows.append(r)
                seen.add(pid)
    if len(rows) < int(limit):
        more = db.query(
            select_cols
            + f"WHERE h.as_of_month_no = ? AND h.decision <> 'เลิกขายแล้ว' AND {scope} "
            + "ORDER BY COALESCE(h.normal_baht, 0) DESC, h.product_id LIMIT ?",
            (m, int(limit) + len(seen)),
        )
        for r in more:
            pid = str(r["product_id"])
            if pid not in seen and len(rows) < int(limit):
                r = dict(r)
                r["side"] = "normal"
                rows.append(r)
                seen.add(pid)

    # เติมยอดจองเปิดจริงจากชุดภายในถ้ามี (ไม่เขียนทับค่า NULL ของ stock_now หากไม่มีไฟล์)
    try:
        from modules.purchase_planner import load_factory_map
        fmap, _ = load_factory_map(db)
    except Exception:
        fmap = {}
    for r in rows:
        pid = str(r["product_id"]).upper()
        meta = fmap.get(pid)
        if meta and int(meta.get("open_reserve_qty") or 0) > 0:
            r["sn_reserved"] = max(int(r.get("sn_reserved") or 0), int(meta["open_reserve_qty"]))
        uc = r.get("unit_cost")
        st_q = r.get("sn_stock") if r.get("sn_stock") is not None else r.get("h_stock")
        q_m = float(r.get("qty3") or 0) / 3.0
        r["qty_m"] = q_m
        if uc is not None and float(uc) > 0:
            uc_f = float(uc)
            r["stock_cost_val"] = (max(0, int(st_q)) * uc_f) if st_q is not None else None
            r["cogs_m_val"] = q_m * uc_f
        else:
            r["stock_cost_val"] = None
            r["cogs_m_val"] = None
        r["cost_mode"] = cost_mode
    return rows


def _fmt_opt_int(v):
    if v is None:
        return '<span class="sp-missing">ยังไม่มีข้อมูล</span>'
    return f"{int(v):,}"


def pulse_html(db, m, scope, bus_fn, groups_card_html="", thumb=None):
    """เรนเดอร์หน้าแรกแบบฐานต้นทุน: 1. ทุนคงคลัง · ทุนขายออก/ด. · ฝั่งบวม vs ฝั่งขาด -> 2. วิเคราะห์ -> 3. จัดการ"""
    pm = pulse_metrics(db, m, scope)
    is_mock = pm["is_mock_cost"]
    mock_tag = " (จำลอง)" if is_mock else ""
    gr = portfolio_grades_and_repeat(db, m, scope, stock_date=pm["stock_date"])
    cats, _ = category_diagnosis(db, m, scope, limit=6, order_by_capital=pm["has_cost"])
    snap_rows = product_data_snapshot(db, m, scope, limit=12)

    yoy_txt = f"{_pct(pm['yoy_baht_pct'])} เทียบปีก่อน" if pm["yoy_baht_pct"] is not None else "ไม่มีข้อมูลปีก่อนเทียบ"
    gp_cls = "ok" if (pm["gp_pct"] or 0) >= 35 else ("wait" if (pm["gp_pct"] or 0) >= 20 else "bad")
    cover_txt = f"{pm['cost_cover_m']:.1f} เดือน" if pm["cost_cover_m"] is not None else "ยังคำนวณไม่ได้"

    cost_badge = (
        '<span class="sp-badge warn"><b>ต้นทุนจำลอง:</b> 50% ของราคาขาย (เพื่อสาธิตสูตร · ปิดทุนจริงบริษัท)</span>'
        if is_mock else
        '<span class="sp-badge ok"><b>ต้นทุน:</b> ข้อมูลจริงบริษัท</span>'
    )
    mock_banner = (
        '<div class="sp-mock-note">'
        '<b>โหมดสาธิต (Demo):</b> ตัวเลขฝั่งต้นทุนและกำไรขั้นต้นในหน้านี้คำนวณจาก <b>ต้นทุนจำลอง 50% ของราคาขายจริงเฉลี่ย</b> '
        'เพื่อสาธิตโครงสร้างการคิดทุนคงคลังและทุนขายออกโดยไม่เปิดเผยต้นทุนจริงบริษัท · '
        'ในชุดใช้งานภายในบริษัท (Private Viewer) ระบบจะคำนวณจากต้นทุนจริงทุกชิ้นโดยอัตโนมัติ'
        '</div>'
        if is_mock else ""
    )

    hero = (
        f'<div class="sp-hero" data-code="ov-pulse"><div>'
        f'<div class="sp-hero-k">ขั้นที่ 1 · ภาพรวมฐานต้นทุนและข้อมูลจริงของร้าน</div>'
        f'<h2 class="sp-hero-h">ทุนคงคลังตอนนี้กี่บาท · ขายออกเดือนละกี่บาท · อันไหนบวม อันไหนขาด</h2>'
        f'<p class="sp-hero-summary">มองภาพเงินทุนที่จมในคลังเทียบกับทุนที่ขายออกต่อเดือนให้ชัดก่อน แล้วค่อยไปขั้นที่ 2 (วิเคราะห์สาเหตุ) และขั้นที่ 3 (จัดการสั่งซื้อ &amp; ใบงาน)</p>'
        f'<div class="sp-hero-badges">'
        f'<span class="sp-badge"><b>ยอดขายเฉลี่ย 3 ด.</b> {_e(pm["ym_3m"])}</span>'
        f'<span class="sp-badge warn"><b>สต็อก ณ</b> {_e(pm["stock_date"])}</span>'
        f'{cost_badge}'
        f'</div></div>'
        f'<div class="sp-hero-actions">'
        f'<button type="button" class="sp-hero-cta" {bus_fn("goto:ins:clear")}>ไปขั้นที่ 2 · วิเคราะห์สาเหตุ →</button>'
        f'<button type="button" class="sp-hero-subbtn" {bus_fn("goto:plan")}>ไปขั้นที่ 3 · จัดการสั่งซื้อ →</button>'
        f'</div></div>'
    )

    # การ์ดที่ 1: ทุนคงคลังตอนนี้
    c1_val = _mb(pm["total_stock_val"]) if pm["has_cost"] else "ยังไม่มีข้อมูล"
    c1_miss = f' · ขาดต้นทุน {pm["missing_cost_n"]:,} รุ่น' if (not is_mock and pm["missing_cost_n"]) else ""
    card1 = (
        f'<div class="sp-kpi">'
        f'<div class="lb">1. ทุนคงคลังตอนนี้{mock_tag}</div>'
        f'<div class="v">{_e(c1_val)}</div>'
        f'<div class="sub">เทียบเท่าทุนขายออกประมาณ <b>{_e(cover_txt)}</b></div>'
        f'<div class="sub">มีสต็อกในคลัง {pm["stock_sku_n"]:,} รุ่น{_e(c1_miss)}</div>'
        f'<div class="foot">สต็อก ณ {_e(pm["stock_date"])}</div>'
        f'</div>'
    )

    # การ์ดที่ 2: ทุนขายออกต่อเดือน & คุ้มทุนไหม
    c2_val = f'{_mb(pm["cogs_m"])}/ด.' if pm["cogs_m"] > 0 else "ยังไม่มีข้อมูล"
    gp_line = (
        f'กำไรขั้นต้นเฉลี่ย <b>{_mb(pm["gp_m"])}/ด. ({pm["gp_pct"]:.1f}%)</b>'
        if pm["gp_m"] is not None and pm["gp_pct"] is not None else
        'ข้อมูลไม่พอคำนวณกำไรขั้นต้น'
    )
    cogs_miss = f' · ไม่พบต้นทุน {pm["missing_cogs_n"]:,} รุ่นที่ขายได้' if (not is_mock and pm["missing_cogs_n"]) else ""
    card2 = (
        f'<div class="sp-kpi {gp_cls}">'
        f'<div class="lb">2. ทุนขายออกต่อเดือน &amp; คุ้มทุนไหม{mock_tag}</div>'
        f'<div class="v">{_e(c2_val)}</div>'
        f'<div class="sub">ขายได้เฉลี่ย <b>{_mb(pm["rev_m"])}/ด.</b> ({_e(yoy_txt)})</div>'
        f'<div class="sub">{gp_line}</div>'
        f'<div class="foot">ประมาณจากต้นทุนล่าสุด · ก่อนหักค่าใช้จ่ายร้าน (ยืนยันฐาน VAT เพิ่ม){_e(cogs_miss)}</div>'
        f'</div>'
    )

    # การ์ดที่ 3: ฝั่งบวม (จมทุนในกลุ่มของค้าง)
    c3_val = _mb(pm["clear_val"]) if pm["has_cost"] else f'{pm["clear_qty"]:,} ชิ้น'
    c3_share = f'<b>{pm["clear_share"]:.0f}% ของทุนคงคลังทั้งหมด</b> ({pm["clear_n"]:,} รุ่น)' if pm["clear_share"] is not None else f'กลุ่มของค้าง {pm["clear_n"]:,} รุ่น'
    c3_act = (
        f'เสนอเร่งระบาย <b>{_mb(pm["clear_action_val"])}</b> ({pm["clear_qty"]:,} ชิ้น)'
        if pm["has_cost"] and pm["clear_action_val"] is not None else
        f'เสนอเร่งระบาย <b>{pm["clear_qty"]:,} ชิ้น</b>'
    )
    card3 = (
        f'<div class="sp-kpi bad">'
        f'<div class="lb">3. ฝั่งบวม · ทุนจมในกลุ่มของค้าง{mock_tag}</div>'
        f'<div class="v">{_e(c3_val)}</div>'
        f'<div class="sub">คิดเป็น {c3_share}</div>'
        f'<div class="sub">{c3_act}</div>'
        f'<div class="foot">พักสั่งเพิ่ม แล้วเช็กว่าจะลดราคาหรือย้ายรุ่นไหนก่อน</div>'
        f'</div>'
    )

    # การ์ดที่ 4: ฝั่งขาด (ขายดี/เฝ้าดูของต่ำกว่าเป้า)
    c4_stock = f'เหลือทุนสต็อกกลุ่มนี้ <b>{_mb(pm["low_stock_val"])}</b>' if pm["has_cost"] else 'ดูจำนวนพร้อมขายเทียบเป้า'
    card4 = (
        f'<div class="sp-kpi wait">'
        f'<div class="lb">4. ฝั่งขาด · ขายดี/เฝ้าดูของต่ำ</div>'
        f'<div class="v">{pm["low_n"]:,} รุ่น</div>'
        f'<div class="sub">ยอดขายกลุ่มนี้เฉลี่ย <b>{_mb(pm["low_rev_m"])}/ด.</b></div>'
        f'<div class="sub">{c4_stock}</div>'
        f'<div class="foot">เช็กวันของเข้า (ETA) ก่อน แล้วค่อยเติมส่วนที่ยังขาด</div>'
        f'</div>'
    )

    kpis = f'<div class="sp-kpis" data-code="ov-pulse">{card1}{card2}{card3}{card4}</div>'

    # โซนภาพรวมทั้งพอร์ตด้านบน: ซ้าย = กราฟวงกลมฐานมูลค่าทุนทั้งร้าน · ขวา = แบ่ง 3 เกรดของล้น + Discontinued/Clearance & Repeat ค้าง
    dc_n = gr["disc_n"] + gr["clr_st_n"]
    dc_val = gr["disc_val"] + gr["clr_st_val"]
    dc_sub = (
        f'Discontinued {gr["disc_n"]:,} รุ่น ({_mb(gr["disc_val"])}) · '
        f'Clearance {gr["clr_st_n"]:,} รุ่น ({_mb(gr["clr_st_val"])}) · '
        f'อายุเกิน 12 ด. {gr["dc_gt12_n"]:,} รุ่น'
    )
    rep_sub = (
        f'รอเข้าทั้งหมด {gr["all_rep_qty"]:,} ชิ้น'
        + (f' · <span class="sp-neg">เลยกำหนด ETA {gr["overdue_n"]:,} รายการ</span>' if gr["overdue_n"] else ' · ไม่มีรายการเลยกำหนด')
    )
    rep_alert_html = ""
    if gr["disc_rep_n"] > 0 or gr["clear_rep_n"] > 0:
        parts_a = []
        if gr["disc_rep_n"] > 0:
            parts_a.append(f'<b>Discontinued {gr["disc_rep_n"]:,} รุ่น ({gr["disc_rep_qty"]:,} ชิ้น)</b>')
        if gr["clear_rep_n"] > 0:
            parts_a.append(f'<b>กลุ่มของค้าง {gr["clear_rep_n"]:,} รุ่น ({gr["clear_rep_qty"]:,} ชิ้น)</b>')
        rep_alert_html = (
            f'<div class="sp-rep-alert">'
            f'<span>เตือน Repeat ค้าง: พบ {" และ ".join(parts_a)} ยังมีของสั่งซื้อซ้ำรอเข้า — รีบเช็กชะลอ/ปรับยอดก่อนล้นเพิ่ม</span>'
            f'<button type="button" class="sp-rep-btn" {bus_fn("goto:plan:follow")}>เช็กคิว Repeat →</button>'
            f'</div>'
        )
    grade_trs = "".join(
        f'<tr><td><span class="sp-g-pill {g["code"]}">{_e(g["title"])}</span>'
        f'<div class="muted small">{_e(g["age_lbl"])}</div></td>'
        f'<td class="r"><b>{_mb(g["val"])}</b><div class="muted small">{g["n"]:,} รุ่น · {g["share"]:.0f}%</div></td>'
        f'<td class="r">{"<b>" + str(g["rep_n"]) + " รุ่น</b><div class=\"muted small\">" + f"{g['rep_qty']:,} ชิ้น</div>" if g["rep_n"] else "<span class=\"muted small\">ไม่มี</span>"}</td>'
        f'<td class="small">{_e(g["action"])}</td></tr>'
        for g in gr["grades"]
    )
    grades_card = (
        f'<div class="sp-grade-card" data-code="ov-pulse">'
        f'<div class="sp-grade-head"><h3>จัดการฝั่งของล้น 3 เกรดตามอายุ + Discontinued/Clearance &amp; Repeat{mock_tag}</h3>'
        f'<span>เริ่มเก็บ Discontinued &amp; Clearance ก่อน แล้วจัดการตามเกรดอายุ</span></div>'
        f'<div class="sp-dc-strip">'
        f'<div class="sp-dc-box"><div class="k">Discontinued + Clearance (ยังมีของ)</div>'
        f'<div class="v">{_mb(dc_val)} · {dc_n:,} รุ่น</div><div class="s">{dc_sub}</div></div>'
        f'<div class="sp-dc-box"><div class="k">Repeat ทั้งร้านที่ยังค้างรับ</div>'
        f'<div class="v">{gr["all_rep_n"]:,} รุ่น</div><div class="s">{rep_sub}</div></div>'
        f'</div>'
        f'{rep_alert_html}'
        f'<table class="t"><thead><tr><th>เกรดอายุของล้น</th><th class="r">มูลค่าทุน{mock_tag}</th>'
        f'<th class="r">Repeat ค้าง</th><th>วิธีจัดการประจำเกรด</th></tr></thead>'
        f'<tbody>{grade_trs}</tbody></table>'
        f'<div class="muted small">หมายเหตุ: วัดอายุจากเดือนที่รุ่นนั้นเข้าขายครั้งแรกในฐานข้อมูล (age_month) · หากมีวันรับเข้าแยกล็อตจะวัดอายุของล็อตที่เหลือจริงได้ตรงขึ้น</div>'
        f'</div>'
    )
    portfolio_row = (
        f'<div class="sp-port-grid">{groups_card_html}{grades_card}</div>'
        if groups_card_html else grades_card
    )

    # ตารางเปรียบเทียบรายรุ่น: ฝั่งบวม vs ฝั่งขาด บนฐานต้นทุน
    snap_trs = []
    for r in snap_rows:
        pid, pname = str(r["product_id"]), str(r["product_name"])
        pic = thumb(pid, pname, 38) if thumb else ""
        st_v, res_v, rep_v = r.get("sn_stock"), r.get("sn_reserved"), r.get("sn_repeat")
        uc = r.get("unit_cost")
        st_cost = r.get("stock_cost_val")
        cogs_m_v = r.get("cogs_m_val")
        age_m = int(r.get("age_month") or 0)
        p_st = str(r.get("p_status") or "").strip()
        p_st_txt = f" · {p_st}" if p_st and p_st.upper() != "ACTIVE" else ""
        g_code = "A" if age_m <= 6 else ("B" if age_m <= 12 else "C")

        if st_cost is not None:
            st_cost_html = f'<b>{_mb(st_cost)}</b><div class="muted small">ทุน ฿{float(uc):,.0f}/ชิ้น</div>'
        else:
            st_cost_html = '<span class="sp-missing">ยังไม่มีข้อมูล</span>'

        if cogs_m_v is not None:
            cogs_html = f'<b>{_mb(cogs_m_v)}/ด.</b><div class="muted small">ขาย {r["qty_m"]:,.1f} ชิ้น/ด.</div>'
        else:
            cogs_html = f'<span class="sp-missing">ยังไม่มีข้อมูล</span><div class="muted small">ขาย {r["qty_m"]:,.1f} ชิ้น/ด.</div>'

        if st_v is None:
            avail_html = '<span class="sp-missing">ยังไม่มีข้อมูล</span>'
        else:
            avail = int(st_v) - int(res_v or 0)
            avail_cls = "sp-neg" if avail < 0 else ""
            res_sub = f'จอง {int(res_v):,}' if res_v is not None else 'จอง: ไม่มีข้อมูล'
            avail_html = f'<span class="{avail_cls}"><b>{avail:,}</b></span><div class="muted small">คลัง {int(st_v):,} · {res_sub}</div>'

        if rep_v is None:
            eta_html = '<span class="sp-missing">ยังไม่มีข้อมูล</span>'
        elif int(rep_v) > 0:
            eta_d = (f'เข้า {_e(str(r["next_eta"])[:10])}' if r.get("next_eta")
                     else '<span class="sp-missing">ยังไม่ระบุวันเข้า</span>')
            eta_html = f'<b>{int(rep_v):,} ชิ้น</b><div class="muted small">{eta_d}</div>'
        else:
            eta_html = '<span class="muted small">ไม่มีรายการสั่ง</span>'

        side = r.get("side", "normal")
        if side == "swollen":
            side_html = f'<span class="sp-side-tag swollen">ฝั่งบวม · เกรด {g_code}</span><div class="muted small">อายุ {age_m:,} ด.{_e(p_st_txt)}</div>'
        elif side == "short":
            side_html = f'<span class="sp-side-tag short">ฝั่งขาด · ของต่ำ</span><div class="muted small">อายุ {age_m:,} ด.{_e(p_st_txt)}</div>'
        else:
            side_html = f'<span class="sp-side-tag normal">ปกติ</span><div class="muted small">อายุ {age_m:,} ด.</div>'

        snap_trs.append(
            f'<tr><td><button type="button" class="sp-data-prod" {bus_fn("p:" + pid)}>'
            f'{pic}<span><b>{_e(pname)}</b><small>{_e(pid)} · {_e(r["cat"])}</small></span></button></td>'
            f'<td>{side_html}</td>'
            f'<td class="r">{st_cost_html}</td>'
            f'<td class="r">{cogs_html}</td>'
            f'<td class="r">{avail_html}</td>'
            f'<td>{eta_html}</td></tr>'
        )
    data_table_card = (
        f'<div class="sp-cat-card" data-code="ov-pulse">'
        f'<h3>ตัวอย่างรายรุ่นชัดๆ: ฝั่งบวม (ทุนจมสูงสุด) เทียบฝั่งขาด (ขายดีของต่ำ)</h3>'
        f'<div class="sub">กดชื่อสินค้าเพื่อดูรายละเอียดเต็ม — เทียบทุนคงคลังกับทุนที่ขายออกต่อเดือน พร้อมเกรดอายุ สถานะ สต็อกพร้อมขาย และ Repeat/ETA</div>'
        f'<table class="t"><thead><tr><th>สินค้า</th><th>สถานะ / เกรด</th>'
        f'<th class="r">ทุนคงคลัง{mock_tag}</th><th class="r">ทุนขายออก/ด.{mock_tag}</th>'
        f'<th class="r">เหลือพร้อมขาย</th><th>Repeat รอเข้า &amp; ETA</th></tr></thead>'
        f'<tbody>{"".join(snap_trs)}</tbody></table>'
        f'<div class="sp-sec-foot">'
        f'<button type="button" class="sp-hero-subbtn" {bus_fn("goto:prod")}>ค้นหาดูสินค้ารายรุ่นทั้งหมด →</button>'
        f'<button type="button" class="sp-hero-cta" {bus_fn("goto:ins:clear")}>ขั้นถัดไป: วิเคราะห์สาเหตุ →</button>'
        f'<button type="button" class="sp-hero-subbtn" {bus_fn("goto:plan")}>ไปหน้าจัดการสั่งซื้อ →</button>'
        f'</div></div>'
    )

    cat_rows_html = ""
    for r in cats:
        cov_s = f' · หมุน {r["cost_cover_m"]:.1f} ด.' if r.get("cost_cover_m") is not None else ""
        st_s = _mb(r["stock_val"]) if r.get("stock_val") is not None else "-"
        cogs_s = f'{_mb(r["cogs_m"])}/ด.' if r.get("cogs_m", 0) > 0 else "-"
        cat_rows_html += (
            f'<tr><td><b>{_e(r["cat"])}</b></td>'
            f'<td class="r"><b>{st_s}</b></td>'
            f'<td class="r">{cogs_s}<div class="muted small">{cov_s.lstrip(" · ")}</div></td>'
            f'<td class="r">{_mb(r["b3"])} <span class="muted small">({_pct(r["yoy_baht"])})</span></td>'
            f'<td class="r">{int(r["low_n"] or 0):,} รุ่น</td>'
            f'<td class="r"><b>{int(r["clear_n"] or 0):,} รุ่น</b>'
            + (f' <span class="muted small">({_mb(r["clear_val"])})</span>' if r.get("clear_val") is not None else "")
            + (f' <span class="muted small">ขาดต้นทุน {int(r["missing_action_cost_n"]):,} รุ่น</span>'
               if (not is_mock and r.get("missing_action_cost_n")) else "")
            + '</td></tr>'
        )
    cat_card = (
        f'<div class="sp-cat-card" data-code="ov-catdiag">'
        f'<h3>6 หมวดหลักเทียบทุนคงคลัง · ทุนขายออก/เดือน · ฝั่งขาด · ฝั่งบวม{mock_tag}</h3>'
        f'<div class="sub">เรียงตามทุนคงคลังสูงสุด เพื่อดูว่าหมวดไหนทุนจมนานกี่เดือน และมีของขาดซ้อนอยู่กี่รุ่น</div>'
        f'<table class="t"><thead><tr><th>หมวดสินค้า</th><th class="r">ทุนคงคลัง{mock_tag}</th>'
        f'<th class="r">ทุนขายออก/ด. (หมุนกี่ด.)</th><th class="r">ยอดขาย 3 ด. (เทียบปีก่อน)</th>'
        f'<th class="r">ฝั่งขาด</th><th class="r">ฝั่งบวม (รุ่น · ทุนเสนอระบาย)</th></tr></thead>'
        f'<tbody>{cat_rows_html}</tbody></table></div>'
    )

    action_insights = _action_insights(db, m, scope, bus_fn, thumb, is_mock_cost=is_mock)
    detail = (
        f'<details class="sp-more"><summary>ดูรายละเอียดรายหมวด (6 หมวดหลักเทียบทุนคงคลัง · ทุนขายออก/เดือน · หมุนทุนกี่เดือน)</summary>'
        f'{cat_card}</details>'
    )
    return f'{PULSE_CSS}<div class="sp-wrap">{hero}{mock_banner}{kpis}{portfolio_row}{data_table_card}{action_insights}{detail}</div>'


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
