"""
purchase_planner.py : หน้าวางแผนสั่งซื้อรายโรงงาน & จัดสรรงบประมาณ (รายเดือน / รายปี)
ออกแบบให้คนใช้งานทั่วไปอ่านจบใน 10 วินาที และคุมความถูกต้องของงบรวมทั้งร้าน:
  1. จัดลำดับความสำคัญและตัดยอดงบร่วม "ครั้งเดียวทั้งร้าน" ก่อนแยกดูรายโรงงาน/ผู้ดูแล
     -> ผลรวมงบที่อนุมัติของทุกโรงงานไม่มีทางเกินงบรวมที่ตั้งไว้
  2. รุ่นที่ไม่มีราคาซื้อ (ต้นทุน/ราคา = 0) จะขึ้นสถานะ "รอยืนยันราคาซื้อ" ไม่นับว่าอยู่ในงบฟรี
  3. คำนวณส่วนขาดจริงจาก (เป้าหมาย - (คลัง + ของรอเข้า - ยอดจองลูกค้า))
     -> รุ่นที่ของรอเข้าพอแล้วอยู่เฉพาะกอง "ตามของเข้า" ไม่ซ้อนในกอง "สั่งเพิ่ม"
     -> รุ่นที่ยอดจองมากกว่าของในคลัง+ของรอเข้า จะเข้าคิวสั่งเติมทันที
  4. บันทึกงบแยกตามรอบ (เช่น รายเดือน 2026-11 / รายปี 2026) ไม่ทับประวัติรอบก่อน
"""
import csv
import datetime
import math
import os
from html import escape as _e

from modules import group_page as GP
from modules.importer import no_to_ym
from modules.settings import path
from modules.textlog import log as _log

LOW_STOCK_SQL = "(h.stock_qty <= 0 OR (h.cover_month IS NOT NULL AND h.cover_month < h.should_have_month))"


def ensure_budget_table(db):
    """สร้างตาราง purchase_budget สำหรับบันทึกงบจัดซื้อรายเดือน/รายปี (CRUD)"""
    if db.engine == "sqlite":
        db.execute(
            "CREATE TABLE IF NOT EXISTS purchase_budget ("
            "plan_key VARCHAR(40) PRIMARY KEY, "
            "period_type VARCHAR(16) NOT NULL, "
            "period_label VARCHAR(80) NOT NULL, "
            "budget_baht REAL NOT NULL, "
            "note VARCHAR(300) DEFAULT '', "
            "updated_at VARCHAR(30))"
        )
    else:
        db.execute(
            "CREATE TABLE IF NOT EXISTS purchase_budget ("
            "plan_key VARCHAR(40) PRIMARY KEY, "
            "period_type VARCHAR(16) NOT NULL, "
            "period_label VARCHAR(80) NOT NULL, "
            "budget_baht DOUBLE NOT NULL, "
            "note VARCHAR(300) DEFAULT '', "
            "updated_at VARCHAR(30))"
        )
    db.conn.commit()


def default_round_label(period_type="monthly"):
    today = datetime.date.today()
    return f"{today.year}" if period_type == "yearly" else f"{today.year}-{today.month:02d}"


def get_budget(db, period_type="monthly", round_label=None):
    """อ่านงบของรอบที่ระบุ (หรือรอบล่าสุดของประเภทนั้น ถ้ายังไม่เคยบันทึกคืนค่าเริ่มต้น)"""
    ensure_budget_table(db)
    pt = "yearly" if period_type == "yearly" else "monthly"
    rl = (round_label or "").strip() or default_round_label(pt)
    key = f"{pt}:{rl}"
    row = db.one("SELECT * FROM purchase_budget WHERE plan_key = ?", (key,))
    if not row:
        row = db.one(
            "SELECT * FROM purchase_budget WHERE period_type = ? ORDER BY updated_at DESC, plan_key DESC LIMIT 1",
            (pt,),
        )
    if row:
        return float(row["budget_baht"] or 0), str(row.get("note") or ""), str(row.get("updated_at") or "")
    return (60_000_000.0 if pt == "yearly" else 5_000_000.0), "", ""


def save_budget(db, period_type, budget_baht, note="", round_label=None):
    """บันทึกงบจัดซื้อแยกตามรอบเดือน/ปี ลงฐานข้อมูล (ไม่ทับประวัติรอบก่อน) พร้อมเขียน Activity Log"""
    ensure_budget_table(db)
    pt = "yearly" if period_type == "yearly" else "monthly"
    rl = (round_label or "").strip() or default_round_label(pt)
    key = f"{pt}:{rl}"
    lbl = f"งบรายปี {rl} (12 เดือน)" if pt == "yearly" else f"งบรายเดือน {rl}"
    val = max(0.0, float(budget_baht or 0))
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.upsert(
        "purchase_budget",
        ["plan_key", "period_type", "period_label", "budget_baht", "note", "updated_at"],
        [(key, pt, lbl, val, (note or "").strip()[:300], now)],
        ["plan_key"],
    )
    db.conn.commit()
    _log("บันทึกงบจัดซื้อ", f"{lbl} = {val:,.0f} บาท" + (f" | {note.strip()}" if note and note.strip() else ""))
    return val, now, key


def list_budgets(db, limit=12):
    """อ่านประวัติงบที่บันทึกไว้ล่าสุด"""
    ensure_budget_table(db)
    return db.query(
        "SELECT plan_key, period_type, period_label, budget_baht, note, updated_at "
        "FROM purchase_budget ORDER BY updated_at DESC, plan_key DESC LIMIT ?",
        (int(limit),),
    )


def _mb(v):
    if v is None:
        return "-"
    v = float(v)
    return f"฿{v / 1e6:,.2f} ล้าน" if abs(v) >= 1e6 else f"฿{v:,.0f}"


def _int(v):
    try:
        return f"{int(round(float(v or 0))):,}"
    except Exception:
        return "0"


def load_factory_map(db):
    """
    โหลดข้อมูลโรงงาน + คนจัดซื้อ + ยอดลูกค้าจอง:
    - ถ้ามีไฟล์ส่วนตัว data/raw_private/factory_private.csv และรหัสสินค้าตรงกับฐานข้อมูล -> ใช้ข้อมูลจริง
    - ถ้าเป็นชุดเดโมปิดชื่อ (P0001..) -> สร้างกลุ่มโรงงานจำลอง (F01..F08) สำหรับสาธิตหน้าจอโดยไม่เปิดชื่อจริง
    """
    sample = db.query("SELECT product_id FROM product LIMIT 30")
    sample_ids = {str(r["product_id"]).upper() for r in sample}
    csv_path = path("data", "raw_private", "factory_private.csv")
    fmap = {}
    using_real = False

    if os.path.exists(csv_path) and sample_ids:
        with open(csv_path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                pid = (r.get("product_id") or "").strip().upper()
                if pid:
                    fmap[pid] = {
                        "factory": (r.get("factory") or "").strip() or "ยังไม่ระบุโรงงาน",
                        "factory_status": (r.get("factory_status") or "").strip() or "Active",
                        "leadtime_fac": (r.get("leadtime_fac") or "").strip(),
                        "purchaser": (r.get("purchaser") or "").strip() or "ยังไม่ระบุผู้ดูแล",
                        "open_reserve_qty": int(float(r.get("open_reserve_qty") or 0)),
                        "open_reserve_cnt": int(float(r.get("open_reserve_cnt") or 0)),
                    }
        if any(pid in fmap for pid in sample_ids):
            using_real = True

    if not using_real:
        fmap = {}
        rows = db.query(
            "SELECT p.product_id, COALESCE(c.mch1_name, 'ทั่วไป') AS mch1 "
            "FROM product p LEFT JOIN category c ON c.mch_code = p.mch_code"
        )
        cats = sorted({r["mch1"] for r in rows})
        cat_idx = {c: i for i, c in enumerate(cats)}
        purchasers = ["ทีมจัดซื้อ A (สมมติ)", "ทีมจัดซื้อ B (สมมติ)", "ทีมจัดซื้อ C (สมมติ)", "ทีมจัดซื้อ D (สมมติ)"]
        for r in rows:
            idx = cat_idx.get(r["mch1"], 0) % 8
            fmap[str(r["product_id"]).upper()] = {
                "factory": f"โรงงาน F{idx + 1:02d} (สมมติ)",
                "factory_status": "Active",
                "leadtime_fac": "3",
                "purchaser": purchasers[idx % len(purchasers)],
                "open_reserve_qty": 0,
                "open_reserve_cnt": 0,
            }
    return fmap, using_real


def compute_plan(db, m, scope, budget_baht, period_type="monthly", factory="", purchaser="", fmap=None, using_real=None):
    """
    คำนวณคิว 3 กอง + จัดสรรงบรวมทั้งร้านก่อนแล้วค่อยกรองดูรายโรงงาน/ผู้ดูแล
    รับประกันว่าผลรวมงบที่อนุมัติของทุกโรงงาน <= งบรวมต่อรอบเสมอ และไม่อนุมัติรุ่นที่ราคา/ต้นทุน = 0
    """
    if fmap is None or using_real is None:
        fmap, using_real = load_factory_map(db)

    val_expr, cost_join, has_cost = GP.valuation(db)
    rows = db.query(
        "SELECT h.product_id, p.product_name, p.status, c.mch1_name, "
        "       h.decision, h.stars, h.normal_qty, h.normal_baht, "
        "       h.stock_qty, COALESCE(sn.repeat_qty, h.repeat_qty, 0) AS repeat_qty, "
        "       COALESCE(sn.reserved_qty, 0) AS db_reserved, "
        "       h.cover_month, h.should_have_month, h.age_month, h.score_launch, "
        "       h.margin_pct, COALESCE((" + val_expr + "), 0) AS unit_val, "
        "       COALESCE(pc2.coi, 0) AS coi, "
        "       COALESCE(a_clr.action_qty, 0) AS rec_clear_qty, "
        "       COALESCE(a_clr.action_text, '') AS clear_method "
        "FROM product_health h "
        "JOIN product p ON p.product_id = h.product_id "
        "LEFT JOIN category c ON c.mch_code = p.mch_code "
        "LEFT JOIN stock_now sn ON sn.product_id = h.product_id "
        + cost_join +
        "LEFT JOIN product_cost pc2 ON pc2.product_id = h.product_id "
        "LEFT JOIN ("
        "  SELECT product_id, MAX(action_qty) AS action_qty, MAX(action_text) AS action_text FROM product_action "
        "  WHERE as_of_month_no = ? AND action_text LIKE 'ระบาย%' GROUP BY product_id"
        ") a_clr ON a_clr.product_id = h.product_id "
        "WHERE h.as_of_month_no = ? AND " + scope,
        (m, m),
    )

    all_factories = set()
    all_purchasers = set()
    all_follow = []
    all_reorder = []
    all_hold = []

    # ขั้น 1: จัดกองทั้งร้านก่อน (Global Queue)
    for r in rows:
        pid = str(r["product_id"]).upper()
        meta = fmap.get(pid) or {
            "factory": "ยังไม่ระบุโรงงาน",
            "factory_status": "",
            "leadtime_fac": "",
            "purchaser": "ยังไม่ระบุผู้ดูแล",
            "open_reserve_qty": 0,
            "open_reserve_cnt": 0,
        }
        r = dict(r)
        r.update(meta)
        r["reserve_qty"] = max(int(r.get("open_reserve_qty") or 0), int(r.get("db_reserved") or 0))
        all_factories.add(r["factory"])
        all_purchasers.add(r["purchaser"])

        dec = r.get("decision") or ""
        stock = float(r.get("stock_qty") or 0)
        rep = float(r.get("repeat_qty") or 0)
        res = float(r.get("reserve_qty") or 0)
        norm_q = float(r.get("normal_qty") or 0)
        cover = r.get("cover_month")
        should = float(r.get("should_have_month") or 0)
        is_star = (int(r.get("age_month") or 99) < 6 and float(r.get("score_launch") or 0) >= 60)
        reserve_exceeds_stock = (res > stock)
        is_low = (stock <= 0) or reserve_exceeds_stock or (cover is not None and should > 0 and float(cover) < should)

        # กอง 3: ของค้าง (กันออกจากคิวสั่งเติมเสมอ)
        if dec == "เคลียร์" and stock > 0:
            uval = float(r.get("unit_val") or 0)
            r["stuck_val"] = stock * uval
            r["clear_qty"] = int(r.get("rec_clear_qty") or stock)
            if r.get("factory_status") == "Discon":
                r["advice"] = "โรงงานเลิกสั่งแล้ว · เร่งระบายของเก่า"
            elif "ลดราคา" in str(r.get("clear_method") or ""):
                r["advice"] = "ห้ามสั่งซ้ำ · พิจารณาลดราคา"
            else:
                r["advice"] = "ห้ามสั่งซ้ำ · จัดชุดหรือย้ายสาขา"
            all_hold.append(r)
            continue

        if dec == "เลิกขายแล้ว":
            continue

        # คำนวณส่วนขาดจริงหลังหักยอดจองและนับของรอเข้าแล้ว:
        # net_after_repeat = (ของในคลัง + ของรอเข้า) - ยอดจองลูกค้า
        target_qty = math.ceil(should * norm_q) if (should > 0 and norm_q > 0) else 0
        net_after_repeat = (stock + rep) - res
        shortage_vs_target = max(0, target_qty - int(round(net_after_repeat))) if target_qty > 0 else 0
        shortage_vs_reserve = max(0, int(math.ceil(res - (stock + rep))))
        true_shortage = max(shortage_vs_target, shortage_vs_reserve)

        # กอง 1: รุ่นที่มีของสั่งรอเข้าอยู่แล้ว (เช็กวันเข้าก่อน)
        if rep > 0 and (is_low or res > 0):
            rf = dict(r)
            rf["true_shortage"] = true_shortage
            if true_shortage <= 0:
                if res > 0:
                    rf["advice"] = f"ของกำลังเข้าพอส่งจอง {int(res):,} ชิ้น · ยืนยันวันเข้า ไม่ต้องสั่งซ้ำ"
                else:
                    rf["advice"] = "ของกำลังเข้าพอตามเป้าแล้ว · ห้ามสั่งซ้ำ"
            else:
                if res > 0:
                    rf["advice"] = f"มีจอง {int(res):,} ชิ้น · ของรอเข้ายังไม่พอ (ขาดอีก {true_shortage:,} ชิ้น)"
                else:
                    rf["advice"] = f"เช็กวันของเข้า · ส่วนที่ยังขาด {true_shortage:,} ชิ้นถูกส่งเข้าคิวสั่งเติมแล้ว"
            all_follow.append(rf)

        # กอง 2: รุ่นจำเป็นที่ต้องสั่งเติมจริง (เฉพาะเมื่อ true_shortage > 0 จริง ๆ เท่านั้น!)
        eligible_reorder = (dec in ("ดัน", "จับตา")) or is_star or (shortage_vs_reserve > 0)
        if eligible_reorder and is_low and true_shortage > 0 and r.get("factory_status") != "Discon":
            uval = float(r.get("unit_val") or 0)
            missing_price = (uval <= 0)
            est_cost = (true_shortage * uval) if not missing_price else 0.0
            if shortage_vs_reserve > 0 or (res > 0 and stock <= 0):
                pri_tier, pri_label = 1, "ด่วนสุด (ลูกค้าจองเกินสต็อก)"
            elif dec == "ดัน" and stock <= 0:
                pri_tier, pri_label = 1, "ด่วนมาก (ขายดีแต่ของหมด)"
            elif dec == "ดัน" or is_star:
                pri_tier, pri_label = 2, "สำคัญ (ขายดี/ดาวรุ่งใกล้หมด)"
            else:
                pri_tier, pri_label = 3, "รอบเติม (กลุ่มจับตา)"
            ro = dict(r)
            ro["order_qty"] = true_shortage
            ro["est_cost"] = est_cost
            ro["missing_price"] = missing_price
            ro["pri_tier"] = pri_tier
            ro["pri_label"] = pri_label
            ro["has_real_cost"] = float(r.get("coi") or 0) > 0
            all_reorder.append(ro)

    # ขั้น 2: จัดลำดับและตัดยอด "งบรวมทั้งร้านครั้งเดียว" (Global Shared Budget Allocation)
    all_follow.sort(key=lambda x: (-int(x.get("reserve_qty") or 0), -float(x.get("normal_baht") or 0)))
    all_reorder.sort(key=lambda x: (x["pri_tier"], -float(x.get("normal_baht") or 0), x["product_id"]))
    all_hold.sort(key=lambda x: (-float(x.get("stuck_val") or 0), x["product_id"]))

    total_budget = max(0.0, float(budget_baht or 0))
    round_budget = (total_budget / 12.0) if period_type == "yearly" else total_budget

    global_used = 0.0
    for idx, r in enumerate(all_reorder, 1):
        r["global_rank"] = idx
        c = float(r["est_cost"])
        if r["missing_price"]:
            r["in_budget"] = False
            r["budget_status"] = "missing_price"
        elif round_budget > 0 and (global_used + c <= round_budget):
            r["in_budget"] = True
            r["budget_status"] = "approved"
            global_used += c
        else:
            r["in_budget"] = False
            r["budget_status"] = "over_budget"

    # ขั้น 3: กรองมุมมองตามคนจัดซื้อ / โรงงาน (คงสถานะอนุมัติจากงบรวมเดิม ไม่จัดงบซ้ำ!)
    def _match(r):
        return (not purchaser or r["purchaser"] == purchaser) and (not factory or r["factory"] == factory)

    follow_up = [r for r in all_follow if _match(r)]
    reorder = [r for r in all_reorder if _match(r)]
    hold_clear = [r for r in all_hold if _match(r)]

    for i, r in enumerate(reorder, 1):
        r["rank"] = i

    scope_used = sum(float(r["est_cost"]) for r in reorder if r["in_budget"])
    in_cnt = sum(1 for r in reorder if r["in_budget"])
    missing_price_cnt = sum(1 for r in reorder if r["missing_price"])
    over_cnt = sum(1 for r in reorder if r["budget_status"] == "over_budget")
    need_total_baht = sum(float(r["est_cost"]) for r in reorder if not r["missing_price"])

    # สรุปรายโรงงาน (ภายใต้ขอบเขตที่เลือก)
    fac_alloc = {}
    for r in reorder:
        fa = fac_alloc.setdefault(r["factory"], {
            "factory": r["factory"], "purchaser": r["purchaser"],
            "approved_n": 0, "approved_baht": 0.0, "wait_n": 0, "missing_n": 0, "hold_n": 0,
        })
        if r["in_budget"]:
            fa["approved_n"] += 1
            fa["approved_baht"] += float(r["est_cost"])
        elif r["missing_price"]:
            fa["missing_n"] += 1
        else:
            fa["wait_n"] += 1
    for r in hold_clear:
        fa = fac_alloc.setdefault(r["factory"], {
            "factory": r["factory"], "purchaser": r["purchaser"],
            "approved_n": 0, "approved_baht": 0.0, "wait_n": 0, "missing_n": 0, "hold_n": 0,
        })
        fa["hold_n"] += 1

    factory_summary = sorted(
        fac_alloc.values(),
        key=lambda x: (-x["approved_baht"], -x["approved_n"], -x["hold_n"], x["factory"]),
    )

    return dict(
        ym=no_to_ym(m),
        has_cost=has_cost,
        using_real_factory=using_real,
        is_filtered=bool(factory or purchaser),
        filter_label=" · ".join(x for x in (purchaser, factory) if x) or "ทุกโรงงาน (งบรวมทั้งร้าน)",
        period_type=period_type,
        total_budget=total_budget,
        round_budget=round_budget,
        global_used_budget=global_used,
        global_remain_budget=max(0.0, round_budget - global_used),
        used_budget=scope_used,
        remain_budget=max(0.0, round_budget - global_used),
        need_total_baht=need_total_baht,
        in_cnt=in_cnt,
        over_cnt=over_cnt,
        missing_price_cnt=missing_price_cnt,
        follow_up=follow_up,
        reorder=reorder,
        hold_clear=hold_clear,
        factory_summary=factory_summary,
        all_factories=sorted(f for f in all_factories if f),
        all_purchasers=sorted(p for p in all_purchasers if p),
    )


def send_budget_plan_to_task(db, plan, limit=15):
    """ส่งรายการที่อยู่ในงบ (พร้อมชื่อโรงงานและผู้ดูแล) เข้าตาราง Task พร้อมกำหนดทบทวน 30 วัน"""
    GP.ensure_tables(db)
    approved = [r for r in plan["reorder"] if r.get("in_budget")][:int(limit)]
    if not approved:
        return 0, ""
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    due_str = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    rows = []
    for r in approved:
        gkey = GP.GROUP_KEY.get(r.get("decision"), "good")
        rows.append((
            gkey,
            r["product_id"],
            f"[{r['purchaser']} · {r['factory']}] สั่งเติม {int(r['order_qty']):,} ชิ้น (≈ {_mb(r['est_cost'])})",
            f"คิวจัดสรรงบ #{r['global_rank']} ({r['pri_label']}) · ทบทวน {due_str}: เช็กของเข้าและยอดขาดสต็อก",
            now_str,
        ))
    db.upsert(
        "group_product_action",
        ["group_key", "product_id", "action_text", "note", "updated_at"],
        rows,
        ["group_key", "product_id"],
    )
    db.conn.commit()
    _log("ส่งคิวจัดสรรงบเข้า Task", f"{len(rows)} รุ่น | งบที่ใช้ {_mb(sum(r['est_cost'] for r in approved))}")
    return len(rows), due_str


PLANNER_CSS = """
<style>
.bp-wrap{display:flex;flex-direction:column;gap:16px;margin:4px 0 18px}
.bp-hero{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 22px}
.bp-hero-top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:14px}
.bp-hero-title{font-size:18px;font-weight:700;color:var(--pearl-ink);margin:0 0 4px}
.bp-hero-sub{font-size:13px;color:var(--pearl-muted);margin:0}
.bp-pill-note{font-size:12px;padding:4px 12px;border-radius:999px;background:var(--pearl-inset);border:1px solid var(--pearl-line);color:var(--pearl-muted)}
.bp-bar-track{height:10px;border-radius:999px;background:var(--pearl-inset);overflow:hidden;margin:10px 0 14px}
.bp-bar-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#10B981,#34D399);transition:width .35s ease}
.bp-bar-fill.warn{background:linear-gradient(90deg,#F59E0B,#FBBF24)}
.bp-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}
.bp-kpi{background:var(--pearl-inset);border:1px solid var(--pearl-line);border-radius:14px;padding:12px 15px}
.bp-kpi .lb{font-size:12px;color:var(--pearl-muted)}
.bp-kpi .v{font-size:22px;font-weight:700;color:var(--pearl-ink);margin:2px 0;line-height:1.2}
.bp-kpi .sub{font-size:12px;color:var(--pearl-muted)}
.bp-kpi.ok .v{color:#15803D} .bp-kpi.warn .v{color:#B45309} .bp-kpi.bad .v{color:#B91C1C}
.bp-card{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:18px;padding:18px 22px}
.bp-card h3{font-size:16px;font-weight:700;margin:0 0 4px;color:var(--pearl-ink)}
.bp-card .desc{font-size:13px;color:var(--pearl-muted);margin:0 0 12px}
.bp-tag{display:inline-flex;align-items:center;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.bp-tag.ok{background:rgba(22,163,74,.14);color:#15803D}
.bp-tag.warn{background:rgba(217,119,6,.15);color:#B45309}
.bp-tag.bad{background:rgba(220,38,38,.14);color:#B91C1C}
.bp-prod-btn{border:0;padding:0;background:transparent;font:inherit;font-weight:600;color:var(--pearl-ink);text-align:left;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.bp-step-bar{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
@media (max-width:860px){.bp-step-bar{grid-template-columns:1fr}}
.bp-step{background:var(--pearl-card);border:1px solid var(--pearl-line);border-radius:14px;padding:12px 14px;display:flex;gap:10px;align-items:flex-start}
.bp-step-n{width:26px;height:26px;border-radius:999px;background:var(--pearl-inset);border:1px solid var(--pearl-line);display:grid;place-items:center;font-weight:700;font-size:12.5px;color:var(--pearl-ink);flex:none}
.bp-step b{display:block;font-size:13.5px;color:var(--pearl-ink);margin-bottom:2px}
.bp-step span{font-size:12px;color:var(--pearl-muted);line-height:1.4}
.ppm-shell.theme-dark .bp-kpi.ok .v,.ppm-shell.theme-dark .bp-tag.ok{color:#4ADE80}
.ppm-shell.theme-dark .bp-kpi.warn .v,.ppm-shell.theme-dark .bp-tag.warn{color:#FBBF24}
.ppm-shell.theme-dark .bp-kpi.bad .v,.ppm-shell.theme-dark .bp-tag.bad{color:#F87171}
.ppm-shell.theme-dark .bp-tag.ok{background:rgba(74,222,128,.16)}
.ppm-shell.theme-dark .bp-tag.warn{background:rgba(251,191,36,.16)}
.ppm-shell.theme-dark .bp-tag.bad{background:rgba(248,113,113,.16)}
</style>
"""


def render_plan_html(plan, queue_tab, bus_fn):
    """สร้าง HTML ที่สะอาด โล่ง อ่านง่ายสำหรับหน้า สั่งซื้อ & งบ"""
    pct_used = min(100.0, (100.0 * plan["global_used_budget"] / plan["round_budget"])) if plan["round_budget"] > 0 else 0.0
    cost_badge = "คำนวณจากต้นทุนจริงต่อชิ้น" if plan["has_cost"] else "คำนวณจากราคาอ้างอิง (ชุดเดโมปิดต้นทุน)"
    fac_badge = "ข้อมูลโรงงานและผู้ดูแลจริง" if plan["using_real_factory"] else "โรงงานสมมติ F01–F08 (ใช้สาธิตหน้าจอ · ปิดชื่อจริง)"
    period_sub = (
        f"งบทั้งปี {_mb(plan['total_budget'])} · เฉลี่ยรอบละ {_mb(plan['round_budget'])}/เดือน"
        if plan["period_type"] == "yearly" else
        f"งบรวมทั้งร้านรอบเดือนนี้ ({_mb(plan['round_budget'])})"
    )
    if plan["is_filtered"]:
        scope_note = f"กำลังดูเฉพาะ: {plan['filter_label']} (ได้รับส่วนแบ่ง {_mb(plan['used_budget'])} จากงบรวมทั้งร้าน · ไม่นับงบซ้ำ)"
    else:
        scope_note = "จัดลำดับร่วมกันทั้งร้านภายใต้งบเดียวก่อน แล้วค่อยแยกงานตามโรงงาน"

    hero = (
        f'<div class="bp-hero">'
        f'<div class="bp-hero-top">'
        f'<div><div class="bp-hero-title">สรุปงบประมาณและคิวจัดซื้อรอบนี้</div>'
        f'<p class="bp-hero-sub">{_e(period_sub)} · {_e(scope_note)}</p></div>'
        f'<div style="display:flex;gap:8px;flex-wrap:wrap">'
        f'<span class="bp-pill-note">{_e(fac_badge)}</span>'
        f'<span class="bp-pill-note">{_e(cost_badge)}</span></div>'
        f'</div>'
        f'<div class="bp-bar-track"><div class="bp-bar-fill{" warn" if pct_used >= 92 else ""}" style="width:{pct_used:.1f}%"></div></div>'
        f'<div class="bp-kpis">'
        f'<div class="bp-kpi"><div class="lb">งบรวมต่อรอบที่ตั้งไว้</div><div class="v">{_mb(plan["round_budget"])}</div>'
        f'<div class="sub">ใช้รวมทั้งร้าน {pct_used:.0f}% ({_mb(plan["global_used_budget"])})</div></div>'
        f'<div class="bp-kpi ok"><div class="lb">{"ส่วนแบ่งในขอบเขตนี้" if plan["is_filtered"] else "อยู่ในงบ · แนะนำสั่งรอบนี้"}</div>'
        f'<div class="v">{plan["in_cnt"]:,} รุ่น</div>'
        f'<div class="sub">ใช้เงินประมาณ {_mb(plan["used_budget"])}</div></div>'
        f'<div class="bp-kpi {"warn" if (plan["over_cnt"] or plan["missing_price_cnt"]) else "ok"}"><div class="lb">งบรวมคงเหลือ / รอไปรอบหน้า</div>'
        f'<div class="v">{_mb(plan["global_remain_budget"])}</div>'
        f'<div class="sub">เกินงบ {plan["over_cnt"]:,} รุ่น'
        + (f' · รอยืนยันราคา {plan["missing_price_cnt"]:,} รุ่น' if plan["missing_price_cnt"] else '') + '</div></div>'
        f'<div class="bp-kpi bad"><div class="lb">ของค้างในขอบเขตนี้ (ห้ามสั่งซ้ำ)</div><div class="v">{len(plan["hold_clear"]):,} รุ่น</div>'
        f'<div class="sub">และมีของสั่งรอเข้าที่ต้องตาม {len(plan["follow_up"]):,} รุ่น</div></div>'
        f'</div></div>'
    )

    def _pbtn(r):
        return (
            f'<button type="button" class="bp-prod-btn" {bus_fn("p:" + str(r["product_id"]))}>'
            f'{_e(r["product_name"])}</button>'
            f'<div class="muted small">{_e(r["product_id"])} · {_e(r["mch1_name"] or "-")}</div>'
        )

    if queue_tab == "follow":
        rows = plan["follow_up"][:30]
        if rows:
            trs = "".join(
                f'<tr><td>{_pbtn(r)}</td>'
                f'<td><b>{_e(r["factory"])}</b><div class="muted small">{_e(r["purchaser"])}</div></td>'
                f'<td class="r">{_int(r["stock_qty"])}</td>'
                f'<td class="r"><b>{_int(r["repeat_qty"])}</b></td>'
                f'<td class="r">{"<b>" + _int(r["reserve_qty"]) + "</b>" if r["reserve_qty"] > 0 else "-"}</td>'
                f'<td><span class="bp-tag {"warn" if (r["reserve_qty"] > 0 or r.get("true_shortage", 0) > 0) else "ok"}">{_e(r["advice"])}</span></td></tr>'
                for r in rows
            )
            body = (
                f'<div class="bp-card"><h3>กองที่ 1 · ตามของที่สั่งไว้แล้ว ({len(plan["follow_up"]):,} รุ่น)</h3>'
                f'<p class="desc">รุ่นที่มีใบสั่งซื้อรอเข้าอยู่แล้ว — ถ้ายอดรอเข้าครอบคลุมเป้าแล้วระบบจะไม่ให้สั่งซ้ำ</p>'
                f'<table class="t"><thead><tr><th>สินค้า (คลิกดูรายละเอียด)</th><th>โรงงาน / ผู้ดูแล</th>'
                f'<th class="r">ในคลัง (ชิ้น)</th><th class="r">สั่งรอเข้า (ชิ้น)</th><th class="r">ลูกค้าจอง (ชิ้น)</th>'
                f'<th>สิ่งที่ควรทำ</th></tr></thead><tbody>{trs}</tbody></table></div>'
            )
        else:
            body = '<div class="bp-card"><h3>กองที่ 1 · ตามของที่สั่งไว้แล้ว</h3><p class="desc">ไม่พบรายการที่ต้องตามของรอเข้าในเงื่อนไขที่เลือก</p></div>'

    elif queue_tab == "hold":
        rows = plan["hold_clear"][:30]
        if rows:
            trs = "".join(
                f'<tr><td>{_pbtn(r)}</td>'
                f'<td><b>{_e(r["factory"])}</b><div class="muted small">{_e(r["purchaser"])}</div></td>'
                f'<td class="r">{_int(r["stock_qty"])}</td>'
                f'<td class="r"><b>{_mb(r["stuck_val"])}</b></td>'
                f'<td><span class="bp-tag bad">{_e(r["advice"])}</span></td></tr>'
                for r in rows
            )
            body = (
                f'<div class="bp-card"><h3>กองที่ 3 · หยุดสั่ง / พิจารณาระบาย ({len(plan["hold_clear"]):,} รุ่น)</h3>'
                f'<p class="desc">รุ่นเหล่านี้มีของค้างในคลังเกินจำเป็น — กันออกจากงบสั่งซื้อรอบนี้แล้ว และควรส่งให้ทีมการตลาดช่วยระบาย</p>'
                f'<table class="t"><thead><tr><th>สินค้า (คลิกดูรายละเอียด)</th><th>โรงงาน / ผู้ดูแล</th>'
                f'<th class="r">ของในคลัง (ชิ้น)</th><th class="r">มูลค่าค้าง</th>'
                f'<th>คำแนะนำ</th></tr></thead><tbody>{trs}</tbody></table></div>'
            )
        else:
            body = '<div class="bp-card"><h3>กองที่ 3 · หยุดสั่ง / พิจารณาระบาย</h3><p class="desc">ไม่พบสินค้าค้างในเงื่อนไขที่เลือก</p></div>'

    else:
        rows = plan["reorder"][:35]
        if rows:
            def _status_cell(r):
                if r["budget_status"] == "approved":
                    tag = '<span class="bp-tag ok">อยู่ในงบ · สั่งรอบนี้</span>'
                elif r["budget_status"] == "missing_price":
                    tag = '<span class="bp-tag warn">รอยืนยันราคาซื้อ</span>'
                else:
                    tag = '<span class="bp-tag bad">เกินงบ · รอไปรอบหน้า</span>'
                extra = ""
                if plan["has_cost"] and not r["has_real_cost"] and not r["missing_price"]:
                    extra = " · ใช้ราคาขายอ้างอิง"
                return f'{tag}<div class="muted small">{_e(r["pri_label"])}{extra}</div>'

            trs = "".join(
                f'<tr><td class="r">#{r["global_rank"]}</td>'
                f'<td>{_pbtn(r)}</td>'
                f'<td><b>{_e(r["factory"])}</b><div class="muted small">{_e(r["purchaser"])}</div></td>'
                f'<td class="r">{float(r["normal_qty"] or 0):,.1f}</td>'
                f'<td class="r">{_int(r["stock_qty"])} / {_int(r["repeat_qty"])}'
                + (f'<div class="muted small">จอง {_int(r["reserve_qty"])}</div>' if r["reserve_qty"] > 0 else '')
                + f'</td>'
                f'<td class="r"><b>{_int(r["order_qty"])} ชิ้น</b><div class="muted small">'
                + ('รอยืนยันราคา' if r["missing_price"] else _mb(r["est_cost"]))
                + f'</div></td>'
                f'<td>{_status_cell(r)}</td></tr>'
                for r in rows
            )
            body = (
                f'<div class="bp-card"><h3>กองที่ 2 · คิวสั่งเติมตามลำดับความสำคัญ ({len(plan["reorder"]):,} รุ่น)</h3>'
                f'<p class="desc">คำนวณส่วนขาดจริงหลังหักยอดจองและนับของรอเข้าแล้ว · เลขลำดับ (#) คือคิวร่วมทั้งร้านภายใต้งบเดียว</p>'
                f'<table class="t"><thead><tr><th class="r">คิวรวม</th><th>สินค้า (คลิกดูรูปและกำไร)</th><th>โรงงาน / ผู้ดูแล</th>'
                f'<th class="r">ขาย/เดือน</th><th class="r">คลัง / รอเข้า</th>'
                f'<th class="r">แนะนำเติม</th><th>สถานะงบ</th></tr></thead><tbody>{trs}</tbody></table></div>'
            )
        else:
            body = '<div class="bp-card"><h3>กองที่ 2 · คิวสั่งเติมตามลำดับความสำคัญ</h3><p class="desc">ไม่พบสินค้าที่ต้องสั่งเติมเพิ่มในเงื่อนไขที่เลือก</p></div>'

    fac_box = ""
    if len(plan["factory_summary"]) > 1:
        ftrs = "".join(
            f'<tr><td><b>{_e(f["factory"])}</b></td><td>{_e(f["purchaser"])}</td>'
            f'<td class="r"><b>{f["approved_n"]:,} รุ่น</b></td>'
            f'<td class="r">{_mb(f["approved_baht"])}</td>'
            f'<td class="r">{f["wait_n"]:,}</td>'
            f'<td class="r">{f["hold_n"]:,}</td></tr>'
            for f in plan["factory_summary"][:12]
        )
        fac_box = (
            f'<div class="bp-card"><h3>สรุปส่วนแบ่งงบรวมแยกตามโรงงานและผู้ดูแล (Top 12)</h3>'
            f'<p class="desc">ผลรวมทุกโรงงานไม่เกินงบรวมที่ตั้งไว้ ใช้ดูภาพรวมก่อนแยกงานให้คนจัดซื้อแต่ละโรงงาน</p>'
            f'<table class="t"><thead><tr><th>โรงงาน</th><th>คนจัดซื้อที่ดูแล</th>'
            f'<th class="r">อนุมัติสั่งรอบนี้</th><th class="r">งบที่ได้รับ</th>'
            f'<th class="r">รอไปรอบหน้า</th><th class="r">ของค้าง (ห้ามสั่ง)</th></tr></thead>'
            f'<tbody>{ftrs}</tbody></table></div>'
        )

    steps_guide = (
        '<div class="bp-step-bar">'
        '<div class="bp-step"><span class="bp-step-n">1</span><div><b>เลือกคนจัดซื้อ หรือ โรงงาน</b><span>ดูแยกตามโรงงานที่ถึงรอบ โดยยังคงคิวจัดสรรจากงบรวมทั้งร้าน</span></div></div>'
        '<div class="bp-step"><span class="bp-step-n">2</span><div><b>กรอกงบ (รายเดือน หรือ รายปี)</b><span>พิมพ์งบแล้วกดบันทึก ระบบจะคำนวณคิวใหม่และเก็บประวัติแยกรอบให้</span></div></div>'
        '<div class="bp-step"><span class="bp-step-n">3</span><div><b>ส่งคิวที่อนุมัติเข้า Task</b><span>ปุ่มจะเปิดให้ส่งเฉพาะเมื่องบตรงกับคิวล่าสุดแล้วเท่านั้น</span></div></div>'
        '</div>'
    )

    return f'{PLANNER_CSS}<div class="bp-wrap">{steps_guide}{hero}{body}{fac_box}</div>'
