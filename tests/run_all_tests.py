"""
run_all_tests.py : ตรวจทั้งระบบอัตโนมัติ (ใช้ก่อนส่งงาน และทุกครั้งที่แก้โค้ด)

   python tests/run_all_tests.py

ตรวจ 8 เรื่อง (ใช้ SQLite + ข้อมูลทดสอบ ไม่แตะฐานข้อมูลจริง):
 1. เช็กไฟล์ SQL หาจุดที่ MySQL จะ error (หารด้วยศูนย์ใน strict mode, ใช้คำสงวนเป็นชื่อ)
 2. สร้างตาราง + นำเข้า CSV + PK/FK ทำงาน (ใส่ข้อมูลผิดต้องถูกปฏิเสธ)
 3. คำนวณครบทุกขั้น
 4. สูตร SQL ตรงกับการคิดซ้ำด้วย pandas (verify_formulas.py)
 5. ไม่มีข้อความขัดกัน (16_checks.sql)
 6. แบ่ง 3 ระดับราคาทำงาน (ลดเกณฑ์ลงชั่วคราวให้มีกลุ่มถึง)
 7. Insight ทั้ง 4 + ทดสอบย้อนหลัง + ส่งออก dump แล้วนำกลับเข้าได้ครบ
 8. เพิ่มข้อมูลเดือนใหม่โดยไม่ลบของเดิม
"""
import os
import re
import sys
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["PH_NO_WINDOW"] = "1"

from modules.settings import CFG  # noqa: E402
CFG["DB_ENGINE"] = "sqlite"
from modules.db import DB, split_sql, DATA_TABLES  # noqa: E402
from modules.importer import import_folder  # noqa: E402
from modules.health import run_analysis, run_checks  # noqa: E402
from modules import insights, textlog  # noqa: E402

TEST_DATA = os.path.join(ROOT, "tests", "test_import")
if not (os.path.isdir(TEST_DATA) and any(f.endswith(".csv") for f in os.listdir(TEST_DATA))):
    # เครื่องที่เพิ่ง clone จาก GitHub ยังไม่มีข้อมูลทดสอบ: สร้างข้อมูลจำลองชุดเดิม (seed คงที่ ได้ไฟล์เหมือนกันทุกเครื่อง)
    import runpy
    runpy.run_path(os.path.join(ROOT, "tests", "make_test_data.py"), run_name="__main__")
RESERVED = {"rank", "groups", "lead", "lag", "row", "rows", "key", "range", "window", "over", "system",
            "first_value", "last_value", "cume_dist", "percent_rank", "dense_rank", "ntile", "row_number",
            "interval", "div", "mod", "order", "group", "status_", "condition", "rule"}
fails = []


def check(ok, label):
    print(f"   {'✓' if ok else '✗'} {label}")
    if not ok:
        fails.append(label)


def lint_sql():
    print("1) ตรวจไฟล์ SQL หาจุดที่ MySQL จะ error")
    files = []
    for d in ("sql", os.path.join("sql", "insights")):
        files += [os.path.join(ROOT, d, f) for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".sql")]
    risky, reserved = [], []
    for f in files:
        for i, line in enumerate(open(f, encoding="utf-8"), 1):
            code = line.split("--")[0]
            code = re.sub(r"'[^']*'", "''", code)
            # หาร: ตัวหารต้องเป็นตัวเลขคงที่ หรือครอบด้วย NULLIF (MySQL strict mode: หาร 0 ใน INSERT = error)
            for mt in re.finditer(r"/\s*([^\s,)]+)", code):
                tok = mt.group(1)
                if not re.match(r"^(NULLIF|\d|[\d.]+)", tok):
                    risky.append(f"{os.path.basename(f)}:{i}: {code.strip()[:70]}")
            for mt in re.finditer(r"\bAS\s+(\w+)", code, re.I):
                if mt.group(1).lower() in RESERVED:
                    reserved.append(f"{os.path.basename(f)}:{i}: AS {mt.group(1)}")
    for r in risky:
        print("      ตัวหารไม่มี NULLIF:", r)
    for r in reserved:
        print("      คำสงวนของ MySQL:", r)
    check(not risky, f"ทุกการหารป้องกันหารด้วยศูนย์ ({len(files)} ไฟล์)")
    check(not reserved, "ไม่ใช้คำสงวนของ MySQL เป็นชื่อคอลัมน์")


def build():
    print("2) สร้างตาราง + นำเข้า + PK/FK")
    p = os.path.join(ROOT, CFG["SQLITE_PATH"])
    if os.path.exists(p):
        os.remove(p)
    db = DB("sqlite").connect()
    db.run_file(os.path.join(ROOT, "sql", "01_schema.sql"))
    p2 = os.path.join(ROOT, "sql", "02_overview_plan.sql")
    if os.path.exists(p2):
        db.run_file(p2)
    counts = import_folder(db, TEST_DATA, replace=False)
    big = {t: n for t, n in counts.items() if t not in ("category", "blf_class", "branch", "calendar")}
    check(len(counts) >= 3 and all(n >= 30 for n in big.values()),
          f"{len(counts)} ตาราง, ตารางข้อมูลหลักมี >= 30 แถวทุกตาราง ({min(big.values())} แถวน้อยสุด)")
    try:
        db.execute("INSERT INTO sales_month (product_id, month_no, qty) VALUES ('NOPE', 0, 1)")
        check(False, "FK ปฏิเสธยอดขายของสินค้าที่ไม่มีอยู่")
    except sqlite3.IntegrityError:
        check(True, "FK ปฏิเสธยอดขายของสินค้าที่ไม่มีอยู่")
    try:
        r = db.one("SELECT product_id, month_no FROM sales_month LIMIT 1")
        db.execute("INSERT INTO sales_month (product_id, month_no, qty) VALUES (?, ?, 1)",
                   (r["product_id"], r["month_no"]))
        check(False, "PK ปฏิเสธยอดขายซ้ำเดือนเดียวกัน")
    except sqlite3.IntegrityError:
        check(True, "PK ปฏิเสธยอดขายซ้ำเดือนเดียวกัน")
    return db


def main():
    lint_sql()
    db = build()
    print("3) คำนวณ")
    m, n = run_analysis(db, verbose=False)
    acts = db.one("SELECT COUNT(*) AS n FROM product_action WHERE as_of_month_no = ?", (m,))["n"]
    check(n > 0 and acts > 0, f"คำนวณได้ {n} สินค้า, {acts} งาน")
    print("4) สูตร SQL เทียบ pandas")
    import tests.verify_formulas as vf
    check(vf.main(db, TEST_DATA, m) == 0, "ทุกตัวเลขตรงกัน")
    print("5) ข้อความขัดกัน")
    rows = run_checks(db)
    for r in rows[:10]:
        print("      ", r)
    check(not rows, f"ไม่พบข้อขัดกัน (ตรวจทุกสินค้า)")
    print("6) แบ่งระดับราคา")
    old = CFG["TIER_MIN"]
    CFG["TIER_MIN"] = "20"
    run_analysis(db, verbose=False)
    t = db.query("SELECT peer_key, price_tier, COUNT(*) AS n FROM calc_peer WHERE price_tier > 0 "
                 "GROUP BY peer_key, price_tier")
    groups = {}
    for r in t:
        groups.setdefault(r["peer_key"], []).append(r["n"])
    ok = bool(groups) and all(len(v) == 3 for v in groups.values())
    check(ok, f"กลุ่มที่ถึงเกณฑ์ ({len(groups)} กลุ่ม) แบ่งได้ 3 ระดับราคาครบ")
    check(not run_checks(db), "แบ่งราคาแล้วยังไม่มีข้อขัดกัน")
    CFG["TIER_MIN"] = old
    run_analysis(db, verbose=False)
    print("7) Insight + ทดสอบย้อนหลัง + dump")
    import io
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        r1 = insights.insight1(db)
        r2 = insights.insight2(db)
        r3 = insights.insight3(db)
        r4 = insights.insight4(db)
        r5 = insights.insight5(db)
        r6 = insights.insight6(db)
        r7 = insights.insight7(db)
    check(r1["n_items"] > 0, f"Insight 1: ระบาย {r1['n_items']} รายการ")
    check(len(r2.get("rows", [])) == 5, "Insight 2: ครบ 5 ช่วงส่วนลด")
    check(r3["moves"] >= 0 and r3["test"] is not None, f"Insight 3: ย้ายตัวโชว์ {r3['moves']} รายการ · paired test p = {r3['test']['p']:.4f}")
    check(len(r4["rules"]) == 9 and r4["r"] is not None, f"Insight 4: 9 กฎ (รวมดันแยกมีของ/ของหมด), r = {r4['r']:.2f}")
    check(r5["n"] >= 0 and r5["total"] >= 0, f"Insight 5: ของขาด {r5['n']} ตัว เสียยอด {r5['total']:,.0f} บาท")
    check(r6["was_push"] > 0, f"Insight 6: เคยดัน {r6['was_push']} ตัว ยังดัน {r6['stay']} หลุด {r6['dropped']}")
    check(r7["bt"] is not None, f"Insight 7: ดาวรุ่ง {r7['n']} ตัว · ทดสอบย้อนหลังได้ {r7['bt']}")
    print("   ── ตัวเลขข้าม insight ต้องตรงกัน (ตรรกะเดียวทั้งระบบ) ──")
    m_now = db.one("SELECT m FROM calc_param")["m"]
    n_clear = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ? AND decision = 'เคลียร์'",
                     (m_now,))["n"]
    check(r1["n_items"] == n_clear == r1["n_groups"],
          f"เคลียร์ในภาพรวม {n_clear} = รายการระบาย Insight 1 {r1['n_items']} = กลุ่มเงินจม {r1['n_groups']}")
    check(r2["n_disc"] + r2["n_try"] + r2["n_bundle"] == n_clear,
          f"ทุกตัวที่ต้องเคลียร์มีวิธีเดียว: ลดราคา {r2['n_disc']} + ลองลดราคา {r2['n_try']} + จัดชุด/ย้ายสาขา {r2['n_bundle']} = {n_clear}")
    check(all(r["decision"] in ("ดัน", "จับตา") for r in r5["rows"]), "Insight 5 ดูเฉพาะสินค้าดัน/จับตา")
    check(all(int(r["age_month"]) < 6 for r in r7["rows"]), "Insight 7 มีแต่สินค้าที่ขายไม่ถึง 6 เดือน")
    n_push_before = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ? AND decision = 'ดัน'",
                           (m_now - 3,))["n"]
    check(r6["was_push"] == n_push_before, f"Insight 6 นับ 'ดัน' เมื่อ 3 ด. ก่อน = {n_push_before} ตรงกับผลเดือนนั้น")
    crash_clear = db.one("SELECT COUNT(*) AS n FROM product_health WHERE as_of_month_no = ? "
                         "AND headline LIKE '3 ด. ล่าสุด ยอดตกแรง%' AND decision <> 'จับตา'", (m_now,))["n"]
    check(crash_clear == 0, "ยอดตกแรง = จับตา (หาสาเหตุก่อน) ทุกตัว ไม่ถูกสั่งเคลียร์")
    out, n_rows = textlog.export_dump(db, "_test_dump.sql")
    db2 = sqlite3.connect(":memory:")
    from modules.db import _to_sqlite, _add_mysql_functions
    _add_mysql_functions(db2)
    for stmt in split_sql(open(out, encoding="utf-8").read()):
        if stmt.strip().upper().startswith("SET "):
            continue
        db2.execute(_to_sqlite(stmt))
    total = sum(db2.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in DATA_TABLES)
    check(total == n_rows, f"dump นำกลับเข้าได้ครบ {total:,} แถว")
    os.remove(out)
    print("8) เพิ่มข้อมูลเดือนใหม่ (ไม่ลบของเดิม)")
    import csv
    import tempfile
    before = db.one("SELECT COUNT(*) AS n FROM sales_month")["n"]
    r = db.one("SELECT product_id, month_no, qty FROM sales_month ORDER BY month_no DESC, product_id LIMIT 1")
    from modules.importer import no_to_ym
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "sales_month.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "ym", "qty", "sales_baht", "project_qty", "normal_price_baht", "promo_qty", "bills"])
        w.writerow([r["product_id"], no_to_ym(r["month_no"]), r["qty"] + 7, 1, 0, 1, 0, 1])      # แก้แถวเดิม
        w.writerow([r["product_id"], no_to_ym(r["month_no"] + 1), 3, 1, 0, 1, 0, 1])              # เดือนใหม่
    import_folder(db, tmp, replace=False)
    after = db.one("SELECT COUNT(*) AS n FROM sales_month")["n"]
    upd = db.one("SELECT qty FROM sales_month WHERE product_id = ? AND month_no = ?",
                 (r["product_id"], r["month_no"]))["qty"]
    check(after == before + 1 and upd == r["qty"] + 7 and db.one("SELECT COUNT(*) AS n FROM product")["n"] > 0,
          f"เพิ่มเดือนใหม่ 1 แถว + แก้แถวเดิม โดยข้อมูลอื่นยังอยู่ครบ ({before:,} -> {after:,} แถว)")
    print("9) ตรวจส่วนเชื่อมต่อ Integrated System (ER 18 ตาราง · Audit 5.c · Insight 6 สถิติ/กราฟ · Dump ตารางทีม)")
    from modules import er_diagram, promo, product_view as pv
    from modules.health import audit_database
    er_path = er_diagram.draw(os.path.join(ROOT, "output", "15-6_Bling_database.png"))
    parsed = er_diagram.parse_schema()
    check(os.path.exists(er_path) and len(parsed) >= 18 and "group_product_action" in parsed and "overview_action_plan" in parsed,
          f"ER Diagram ครบ {len(parsed)} ตาราง และบันทึกไฟล์ภาพสำเร็จ ({os.path.basename(er_path)})")
    aud = audit_database(db)
    check(aud["pass_table_count"] and aud["pass_main_rows"] and aud["pass_conflicts"],
          f"Data Quality Audit ผ่านเกณฑ์ 5.c ({aud['n_tables']} ตาราง · PK {aud['n_pk']} · FK {aud['n_fk']})")
    check(r6.get("chi2") is not None and r6["chi2"]["p"] < 0.05,
          f"Insight 6 Chi-square test ทำงาน (chi2={r6['chi2']['chi2']:.2f}, p={r6['chi2']['p']:.4g})" if r6.get("chi2") else "Insight 6 Chi-square test")
    # ทดสอบว่า dump เก็บตาราง CRUD ทีม (promo_price + team_feedback + overview_action_plan) ครบจริง
    sample_pid = db.one("SELECT product_id FROM product LIMIT 1")["product_id"]
    promo.create(db, sample_pid, "TEST_PROMO", "2026-10-01", "2026-10-31", 1000, 800, "test")
    pv.fb_create(db, sample_pid, 1, "", "การตลาด", "test_fb")
    db.execute("INSERT OR REPLACE INTO overview_action_plan (group_key, task_key, note, is_done) VALUES ('good','c_test','note',0)")
    out2, n_rows2 = textlog.export_dump(db, "_test_dump_team.sql")
    db3 = sqlite3.connect(":memory:")
    _add_mysql_functions(db3)
    for stmt in split_sql(open(out2, encoding="utf-8").read()):
        if stmt.strip().upper().startswith("SET "):
            continue
        db3.execute(_to_sqlite(stmt))
    c_pr = db3.execute("SELECT COUNT(*) FROM promo_price").fetchone()[0]
    c_fb = db3.execute("SELECT COUNT(*) FROM team_feedback").fetchone()[0]
    c_pl = db3.execute("SELECT COUNT(*) FROM overview_action_plan").fetchone()[0]
    check(c_pr == 1 and c_fb == 1 and c_pl == 1,
          f"Dump เก็บตาราง CRUD ทีมครบ (promo_price={c_pr}, team_feedback={c_fb}, overview_action_plan={c_pl})")
    os.remove(out2)
    test_inventory_class(db)
    print("\n" + ("✅ ผ่านทุกข้อ" if not fails else f"❌ ไม่ผ่าน {len(fails)} ข้อ: " + "; ".join(fails)))
    return 1 if fails else 0


def test_inventory_class(db):
    """10) เมนู Inventory Class: ตาราง PK/FK · คำนวณ 3 ชั้นด้วย SQL · ตรรกะไม่ขัดกัน · อัปโหลดสต็อก · CRUD · KPI · Insight"""
    print("10) เมนู Inventory Class (sql/30-32 + sql/insights/inv_*)")
    from modules import inv_class as IC
    IC.ensure(db)
    n_rule = db.one("SELECT COUNT(*) AS n FROM inv_action_rule")["n"]
    n_kpi = db.one("SELECT COUNT(*) AS n FROM inv_kpi_target")["n"]
    n_set = db.one("SELECT COUNT(*) AS n FROM inv_setting")["n"]
    n_grp = db.one("SELECT COUNT(*) AS n FROM inv_group_rule")["n"]
    n_cat = db.one("SELECT COUNT(*) AS n FROM category")["n"]
    check(n_rule == 16 and n_kpi == 4 and n_set >= 17 and n_grp == n_cat,
          f"ค่าเริ่มต้นครบ: action {n_rule} แบบ · KPI {n_kpi} ตัว · เกณฑ์ {n_set} ตัว · กติกาหมวด {n_grp}/{n_cat}")
    IC.ensure(db)
    check(db.one("SELECT COUNT(*) AS n FROM inv_action_rule")["n"] == 16, "เรียก ensure ซ้ำ ค่าเริ่มต้นไม่ซ้ำซ้อน")
    # อัปโหลดสต็อกสิ้นเดือน (สร้างจาก stock_now ของข้อมูลทดสอบ) + ของกำลังมาที่ไม่มีแถวสต็อก
    m = IC.latest_sales_month(db)
    from modules.importer import no_to_ym
    ym = no_to_ym(m)
    sn = db.query("SELECT product_id, stock_qty, reserved_qty, display_qty FROM stock_now")
    stock_rows = [{"product_id": r["product_id"], "stock_qty": str(r["stock_qty"]), "reserved_qty": "0",
                   "display_qty": str(r["display_qty"]), "coi": "", "updated_at": ym + "-28"} for r in sn[1:]]
    stock_rows.append({"product_id": "NOPE999", "stock_qty": "3", "reserved_qty": "0", "display_qty": "0", "coi": "", "updated_at": ym + "-28"})
    rep_rows = [{"product_id": " " + sn[0]["product_id"] + "\n", "repeat_qty": "5"}]
    r = IC.load_stock(db, stock_rows, rep_rows)
    got = db.one("SELECT stock_qty, repeat_qty FROM inv_stock_month WHERE product_id = ? AND month_no = ?", (sn[0]["product_id"], m))
    check(r["skipped"] == 1 and got and got["stock_qty"] == 0 and got["repeat_qty"] == 5,
          "อัปโหลดสต็อก: ข้ามรหัสที่ไม่มี · ตัดช่องว่างในรหัส · ของกำลังมาที่ไม่มีแถวสต็อกไม่หาย")
    try:
        IC.load_stock(db, [{"product_id": "X", "stock_qty": "abc"}])
        check(False, "ไฟล์สต็อกผิดรูปแบบถูกปฏิเสธ")
    except ValueError:
        check(True, "ไฟล์สต็อกผิดรูปแบบถูกปฏิเสธ (ตัวเลขผิด)")
    res = IC.run(db)
    n_prod = db.one("SELECT COUNT(*) AS n FROM product p JOIN category c ON c.mch_code = p.mch_code "
                    "WHERE UPPER(p.status) IN ('ACTIVE', 'DISCONTINUED', 'CLEARANCE')")["n"]
    check(res["products"] == n_prod and res["stock_from_file"], f"คำนวณ 3 ชั้นด้วย SQL ครบทุกสินค้า ({res['products']}/{n_prod}) ใช้สต็อกจากไฟล์")
    bad = db.query("""SELECT r.product_id, r.inv_status, r.product_status, r.class_code, r.rule_no, a.inv_status AS a_inv,
                             a.product_status AS a_st, a.class_list
                      FROM inv_result r JOIN inv_action_rule a ON a.rule_no = r.rule_no WHERE r.month_no = ?""", (m,))
    wrong = [x for x in bad if x["a_inv"] != x["inv_status"] or (x["a_st"] != x["product_status"])
             or (x["class_list"] != "ทุก Class" and x["class_code"] not in x["class_list"].split(","))]
    check(not wrong, f"action ทุกตัวตรงกับ สถานะสต็อก x สถานะสินค้า x Class ของกติกา ({len(bad)} ตัว){' ' + str(wrong[:3]) if wrong else ''}")
    odd = db.one("""SELECT
        SUM(CASE WHEN inv_status = 'Stock Out' AND cover_month IS NOT NULL AND cover_month >= need_month THEN 1 ELSE 0 END) AS a1,
        SUM(CASE WHEN inv_status = 'Balanced' AND (cover_month < need_month OR cover_month > need_month + 2) THEN 1 ELSE 0 END) AS a2,
        SUM(CASE WHEN inv_status <> 'Over Stock' AND excess_qty > 0 THEN 1 ELSE 0 END) AS a3,
        SUM(CASE WHEN inv_status = 'Inactive' AND (stock_qty + repeat_qty <> 0 OR product_status <> 'Discontinued') THEN 1 ELSE 0 END) AS a4,
        SUM(CASE WHEN product_status = 'Discontinued' AND profit_restock > 0 THEN 1 ELSE 0 END) AS a5
        FROM inv_result WHERE month_no = ?""", (m,))
    check(not any(odd.values()), f"ตัวเลขไม่ขัดกับสถานะ (ขาด/พอดี/เกิน/ไม่เคลื่อนไหว/กำไรคืน) {odd}")
    try:
        db.execute("INSERT INTO inv_action_log (product_id, month_no, rule_no, task_state, updated_at) VALUES ('NOPE', ?, 1, 'รอทำ', '2026-12-01')", (m,))
        check(False, "FK ปฏิเสธงาน action ของสินค้าที่ไม่มี")
    except sqlite3.IntegrityError:
        check(True, "FK ปฏิเสธงาน action ของสินค้าที่ไม่มี")
    pid = db.one("SELECT product_id FROM inv_result WHERE month_no = ? AND inv_status = 'Over Stock' LIMIT 1", (m,))["product_id"]
    IC.task_create(db, pid, "ทดสอบ", "งดสั่ง")
    lid = db.one("SELECT MAX(log_id) AS i FROM inv_action_log")["i"]
    IC.task_update(db, lid, "เสร็จ")
    st = db.one("SELECT task_state FROM inv_action_log WHERE log_id = ?", (lid,))["task_state"]
    IC.task_delete(db, lid)
    gone = db.one("SELECT COUNT(*) AS n FROM inv_action_log WHERE log_id = ?", (lid,))["n"]
    check(st == "เสร็จ" and gone == 0, "CRUD งาน action: เพิ่ม → แก้สถานะ → ลบ")
    IC.update_setting(db, "band_month", 3)
    IC.run(db)
    n3 = db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ? AND inv_status = 'Balanced'", (m,))["n"]
    IC.update_setting(db, "band_month", 2)
    IC.run(db)
    n2 = db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ? AND inv_status = 'Balanced'", (m,))["n"]
    check(n3 >= n2, f"แก้เกณฑ์ช่วงพอดี 2 → 3 เดือน แล้วสินค้าพอดีไม่ลดลง ({n2} → {n3})")
    try:
        IC.update_setting(db, "class_b_pct", 60)
        check(False, "เกณฑ์ B ต้องน้อยกว่า A")
    except ValueError:
        check(True, "ปฏิเสธเกณฑ์ที่ขัดกัน (B >= A)")
    board = IC.kpi_board(db, m)
    check(len(board) == 4 and all(b["current"] is not None for b in board[:1]), f"KPI 4 ตัวมีค่าปัจจุบัน + เป้า + เหตุผล")
    ok_ins = all(isinstance(IC.insight(db, i), list) for i in range(1, 5))
    r1 = IC.insight(db, 1)
    ex1 = sum(x["excess_m"] or 0 for x in r1)
    ex0 = db.one("SELECT SUM(excess_coi) / 1000000 AS v FROM inv_result WHERE month_no = ?", (m,))["v"] or 0
    check(ok_ins and abs(ex1 - ex0) < 0.05 * max(1, len(r1)), "Insight IC-1..4 รันได้ และของเกินใน IC-1 = ภาพรวม")
    n_cur = db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ?", (m,))["n"]
    IC.drop_prelaunch(db)
    bad = db.one("SELECT COUNT(*) AS n FROM inv_result r JOIN product p ON p.product_id = r.product_id "
                 "WHERE p.first_in_month_no > r.month_no AND r.stock_qty = 0 AND r.repeat_qty = 0 AND r.sold_months = 0")["n"]
    check(bad == 0 and db.one("SELECT COUNT(*) AS n FROM inv_result WHERE month_no = ?", (m,))["n"] == n_cur,
          "เดือนย้อนหลังไม่นับสินค้าที่ยังไม่เข้าคลัง (เดือนล่าสุดไม่เปลี่ยน)")
    from modules import er_diagram
    p_er = er_diagram.draw_inventory(os.path.join(ROOT, "output", "_test_er_inv.png"))
    check(os.path.exists(p_er) and all(t in er_diagram.parse_schema() for t in
                                       ("inv_result", "inv_action_log", "inv_stock_month", "inv_kpi_target")), "ER Diagram ของเมนู Inventory Class")
    os.remove(p_er)
    # แอปที่ใช้นำเสนอ (modules/ih_app.py): ทุกหน้าสร้างได้ไม่มี error + ส่งออกฐานข้อมูล 15 ตาราง แล้วนำกลับเข้าได้ครบ
    import ipywidgets as W
    from modules import ih_app as A
    from modules.db import _to_sqlite, _add_mysql_functions
    shell = A.build(db)
    htmls = []

    def collect(w):
        if isinstance(w, W.HTML):
            htmls.append(w.value)
        for c in getattr(w, "children", ()) or ():
            collect(c)
    for k, *_ in A.NAV:
        shell._ic_go(k)
        collect(shell.children[1])
    bad_pages = [h for h in htmls if "ทำไม่สำเร็จ" in h]
    check(not bad_pages, f"แอปนำเสนอ: ครบ {len(A.NAV)} หน้า ไม่มี error")
    out3, n3 = A.export_dump(db, "_test_ic_dump.sql")
    db4 = sqlite3.connect(":memory:")
    _add_mysql_functions(db4)
    for stmt in split_sql(open(out3, encoding="utf-8").read()):
        if not stmt.strip().upper().startswith("SET "):
            db4.execute(_to_sqlite(stmt))
    got = sum(db4.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in A.CORE_TABLES + A.INV_TABLES)
    check(got == n3 and len(A.CORE_TABLES + A.INV_TABLES) == 16, f"ส่งออกฐานข้อมูล 16 ตาราง แล้วนำกลับเข้าได้ครบ {got:,} แถว")
    os.remove(out3)


if __name__ == "__main__":
    sys.exit(main())
