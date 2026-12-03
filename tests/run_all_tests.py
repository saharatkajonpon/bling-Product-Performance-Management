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
    print("\n" + ("✅ ผ่านทุกข้อ" if not fails else f"❌ ไม่ผ่าน {len(fails)} ข้อ: " + "; ".join(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
