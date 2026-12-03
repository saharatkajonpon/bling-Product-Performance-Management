"""
present.py : โหมดพรีเซนต์ ไล่ตามลำดับที่อาจารย์กำหนด พร้อมจับเวลา
  1) ER diagram  2) คำนวณ (โชว์ SQL ทีละขั้น)  3) Insight ทีละคน  4) CRUD สั้น ๆ  5) AI coding lesson learnt
"""
import os
import time

from modules import insights, crud, charts, sqlview
from modules.settings import CFG, path
from modules.ui import title, section, ask

T0 = [0.0]


def _clock():
    s = int(time.time() - T0[0])
    return f"⏱ {s // 60}:{s % 60:02d}"


def _next(label):
    return ask(f"\n  ▶ {label} (Enter = ไปต่อ, s = ข้าม, q = จบ)", "").lower()


def show_er():
    p = path("output", "ER_diagram.png")
    if not os.path.exists(p):
        from modules.er_diagram import draw
        p = draw()
    charts.show_image(p, "ER Diagram · Product Performance Management (MySQL)")
    print("  🗂️ 18 ตาราง · ตารางหลัก product เชื่อมกับยอดขาย สต็อก ตัวโชว์ รอบสั่ง โปร ความเห็น และแผนงาน ด้วย Foreign Key")
    print("  📅 calendar เก็บเดือนเป็นเลข month_no เพื่อบวกลบเดือนใน SQL ได้ง่าย")
    print("  🧮 product_health / product_action = ผลลัพธ์ที่ SQL คิดให้ 1 แถวต่อสินค้าต่อรอบ")


def run(db):
    T0[0] = time.time()
    title(f"โหมดพรีเซนต์ · กลุ่ม {CFG.get('GROUP_NAME', '')} · {CFG.get('PROJECT_NAME', '')}")
    print("  คำถามของกลุ่ม: สินค้าไหนควร ดัน / หยุด / เคลียร์ · สินค้าไหนจมโดยไม่รู้ตัว")
    steps = [
        ("1) ER diagram", show_er),
        ("2) คำนวณสุขภาพสินค้า: โชว์ SQL ทีละขั้น", lambda: sqlview.run_step_by_step(db)),
        (f"3) Insight 1 · สินค้าจมโดยไม่รู้ตัว → เคลียร์ตัวไหนก่อน  — {CFG['MEMBER_1']}",
         lambda: insights.insight1(db, show_sql=True)),
        (f"4) Insight 2 · เคลียร์ด้วยส่วนลดเท่าไหร่ถึงได้ผล  — {CFG['MEMBER_2']}",
         lambda: insights.insight2(db, show_sql=True)),
        (f"5) Insight 3 · ดันที่สาขาไหน: ย้ายตัวโชว์  — {CFG['MEMBER_3']}",
         lambda: insights.insight3(db, show_sql=True)),
        (f"6) Insight 4 · คำแนะนำ ดัน/หยุด ทายถูกจริงไหม  — {CFG['MEMBER_3']}",
         lambda: insights.insight4(db, show_sql=True)),
        ("เสริม (ถ้ามีเวลา) Insight 5 · ยอดที่เสียเพราะของขาด", lambda: insights.insight5(db, show_sql=True)),
        ("เสริม (ถ้ามีเวลา) Insight 6 · สินค้าที่หลุดจาก 'ดัน'", lambda: insights.insight6(db, show_sql=True)),
        ("เสริม (ถ้ามีเวลา) Insight 7 · สินค้าใหม่ดาวรุ่ง", lambda: insights.insight7(db, show_sql=True)),
        ("7) สรุปคำตอบ 3 คำถามของกลุ่ม (ทุก insight บนหน้าเดียว)", lambda: summary(db)),
        ("8) CRUD ตัวอย่างสั้น ๆ", lambda: crud.menu(db)),
        ("9) AI coding: lesson learnt", ai_lessons),
    ]
    for label, fn in steps:
        c = _next(label)
        if c == "q":
            break
        if c == "s":
            continue
        section(f"{label}   {_clock()}")
        fn()
    print(f"\n  จบการนำเสนอ {_clock()}")


def ai_lessons():
    print("  🤖 เครื่องมือ: Claude, ChatGPT, Gemini (Agentic AI coding) + Git (version control)")
    print("  ✅ กลไกให้ AI ตรวจงานตัวเอง: python tests/run_all_tests.py (7 เรื่อง) ·"
          " คิดสูตรซ้ำด้วย pandas เทียบ SQL · ตรวจข้อความขัดกันทุกสินค้า")
    print("  ⚠️ สิ่งที่ AI พลาดแล้วตัวตรวจจับได้: หารเลขจำนวนเต็มต่างกันระหว่างฐานข้อมูล ·"
          " หารด้วยศูนย์ใน MySQL strict mode · คำบนจอไม่ตรงกับที่เช็กจริง")
    print("  💡 บทเรียน: 'รันได้' ไม่เท่ากับ 'ถูก' ต้องมีวิธีตรวจที่ไม่ใช้โค้ดชุดเดิม ·"
          " คนต้องเป็นคนตัดสินว่า insight ไหนนำไปทำได้จริง")


def summary(db):
    """หน้าเดียว: ตอบ 3 คำถามของกลุ่ม ด้วยตัวเลขจาก insight ทุกข้อ (ตรรกะและฐานราคาเดียวกันทั้งหมด)"""
    import contextlib
    import io
    from modules.importer import no_to_ym
    from modules.ui import baht, num, pct
    m = db.one("SELECT m FROM calc_param")["m"]
    ym = no_to_ym(m)
    with contextlib.redirect_stdout(io.StringIO()):
        r1 = insights.insight1(db)
        r2 = insights.insight2(db)
        r3 = insights.insight3(db)
        r4 = insights.insight4(db)
        r5 = insights.insight5(db)
        r6 = insights.insight6(db)
        r7 = insights.insight7(db)
    d = {r["decision"]: r for r in db.query(
        "SELECT decision, COUNT(*) AS n, SUM(normal_baht) AS baht FROM product_health "
        "WHERE as_of_month_no = ? GROUP BY decision", (m,))}
    rule = {r["rule_no"]: r for r in r4["rules"]}
    title(f"สรุปคำตอบ 3 คำถามของกลุ่ม · ข้อมูลถึง {ym}")
    print("  เส้นเรื่อง: ยอดขายรายเดือน → ยอดขายปกติ (12 ด.) → เทียบรุ่นที่คล้ายกัน → ดาว → คำแนะนำ"
          " → ทดสอบย้อนหลังว่าเชื่อได้ → แผนทำต่อพร้อมผลที่คาด")
    section("❶ สินค้าไหนควรดันหรือหยุด")
    for k, icon in (("ดัน", "🚀"), ("จับตา", "👀"), ("หยุด", "⛔")):
        r = d.get(k)
        if r:
            print(f"  {icon} {k} {r['n']} ตัว · ยอดขายปกติรวม {baht(r['baht'])} บาท/เดือน (12 ด.)")
    if rule.get(2) and rule[2]["hit_pct"] is not None:
        print(f"  🧪 เชื่อได้แค่ไหน (ทดสอบย้อนหลัง · Insight 4): 'ดัน' เคยทายถูก {float(rule[2]['hit_pct']) / 10:.0f} ใน 10"
              f" (เดาสุ่ม {float(rule[2]['random_pct']) / 10:.0f}) · 'หยุด' ถูก {float(rule[3]['hit_pct']) / 10:.0f} ใน 10"
              f" (เดาสุ่ม {float(rule[3]['random_pct']) / 10:.0f})")
    if rule.get(8) and rule.get(9) and rule[8]["hit_pct"] is not None and rule[9]["hit_pct"] is not None:
        print(f"  📦 'ดัน' ได้ผลเมื่อมีของ: ตอนมีของถูก {float(rule[8]['hit_pct']) / 10:.0f} ใน 10"
              f" · ตอนของหมดถูก {float(rule[9]['hit_pct']) / 10:.0f} ใน 10 → เติมของก่อนดัน")
    section("❷ สินค้าไหนจมโดยไม่รู้ตัว")
    print(f"  🫥 {r1['hidden_n']} ตัว ได้ 3-5 ดาว แต่ของค้าง · มูลค่า {baht(r1['hidden_value'])} บาท"
          f" (ราคาปกติ · {insights.stock_label(db, ym)} · Insight 1)")
    print(f"  📉 สัญญาณก่อนจม: หลุดจาก 'ดัน' {r6['dropped']} จาก {r6['was_push']} ตัว ใน 3 ด. (Insight 6)")
    section("❸ ดัน / หยุด / เคลียร์: ทำอะไรก่อน และได้อะไร")
    c = d.get("เคลียร์")
    if c:
        if rule.get(5) and rule[5]["hit_pct"] is not None:
            print(f"  🧪 ถ้าไม่เคลียร์: ย้อนหลัง {float(rule[5]['hit_pct']) / 10:.0f} ใน 10 ตัวยังค้างต่อ 6 ด. (Insight 4)")
        print(f"  🧹 เคลียร์ {c['n']} ตัว · ทำ {r1['n80']} ตัวแรกก่อน = 80% ของมูลค่า ≈ {baht(r1['value80'])} บาท"
              f" (ก่อนส่วนลด · Insight 1)")
    if r2.get("best"):
        print(f"  🏷️ วิธีเคลียร์: {r2['n_disc']} ตัวใช้ {r2['best']} · {r2.get('n_try', 0)} ตัวลองลดราคา · {r2['n_bundle']} ตัวจัดชุด/ย้ายไปโชว์สาขาอื่น (Insight 2)")
    if r3.get("gain_pcs"):
        print(f"  🏬 ดันด้วยตัวโชว์: ย้าย {r3['moves']} ตัว คาดขายเพิ่มสูงสุด {num(r3['gain_pcs'], 0)} ชิ้น/เดือน (Insight 3)")
    print(f"  📦 ดันด้วยการมีของ: ของขาดทำเสียยอด ≈ {baht(r5['total'])} บาท ใน 12 ด. (Insight 5)")
    print(f"  🌱 ดาวรุ่งที่ควรดันต่อ {r7['n']} ตัว · ของไม่พอ {r7['need']} ตัว (Insight 7)")
    print("\n  * ทุกยอดเงินใช้ราคาปกติของสินค้าตัวนั้นเอง · ทุกคำแนะนำมาจากตาราง product_health ชุดเดียว")
