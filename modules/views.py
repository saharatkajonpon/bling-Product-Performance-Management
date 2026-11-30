"""
views.py : หน้าจอดูผล (ภาพรวม + การ์ดสินค้า 1 ตัว)
อ่านจาก product_health / product_action เท่านั้น จึงได้ตัวเลขเดียวกันทุกหน้าจอ
"""
from modules.importer import no_to_ym
from modules.settings import CFG
from modules.ui import table, title, section, ask, baht, num, pct, stars_text

GOOD, MID = 60, 40      # เส้นแบ่งชุดเดียวทั้งระบบ: >= 60 ดี · 40-59 กลาง · < 40 น้อย
DECISION_ICON = {"ดัน": "🚀", "จับตา": "👀", "หยุด": "⛔", "เคลียร์": "🧹", "เลิกขายแล้ว": "🏁"}


def _m(db):
    r = db.one("SELECT m FROM calc_param")
    return r["m"] if r else None


def overview(db):
    m = _m(db)
    if m is None:
        print("  ยังไม่ได้คำนวณ (เมนู 5)")
        return
    title(f"ภาพรวมสุขภาพสินค้า · ข้อมูลถึง {no_to_ym(m)}")
    q = "FROM product_health WHERE as_of_month_no = ?"
    section("คำแนะนำ: ดัน / จับตา / หยุด / เคลียร์ (ยอดขายปกติ บาท/เดือน · 12 ด.)")
    rows = db.query("SELECT decision, COUNT(*) AS n, SUM(normal_baht) AS baht, "
                    "SUM(CASE WHEN decision = 'เคลียร์' THEN stock_qty ELSE 0 END) AS stock_clear "
                    f"{q} GROUP BY decision", (m,))
    order = ["ดัน", "จับตา", "หยุด", "เคลียร์", "เลิกขายแล้ว"]
    rows.sort(key=lambda r: order.index(r["decision"]) if r["decision"] in order else 9)
    table([dict(r, icon=DECISION_ICON.get(r["decision"], "")) for r in rows],
          [("icon", ""), ("decision", "คำแนะนำ"), ("n", "สินค้า"), ("baht", "ยอดขายปกติรวม (บาท/ด.)")],
          {"baht": baht})
    print("  🚀 ดัน = 4-5 ดาว ยอดไม่ลด · 👀 จับตา = 3 ดาว / ยอดตกแรง / 4-5 ดาวแต่ยอดลดมากกว่ากลุ่ม · ⛔ หยุด = 1-2 ดาว"
          " · 🧹 เคลียร์ = มีของจมต้องระบาย")
    section("ดาว (ดาวฉบับไม่มีกำไร: ทำเงิน 57% · ขายออกเร็ว 29% · ขายทุกเดือน 14%)")
    rows = db.query(f"SELECT stars, COUNT(*) AS n {q} GROUP BY stars ORDER BY stars DESC", (m,))
    total = sum(r["n"] for r in rows) or 1
    for r in rows:
        bar = "█" * round(40 * r["n"] / total)
        print(f"  {stars_text(r['stars'])}  {r['n']:>4} ตัว  {bar}")
    section("ควรขายต่อไหม")
    rows = db.query(f"SELECT keep_selling, COUNT(*) AS n {q} GROUP BY keep_selling ORDER BY n DESC", (m,))
    table(rows, [("keep_selling", "คำแนะนำ"), ("n", "จำนวน")])
    section("เรื่องที่ต้องดู (หัวข้อสินค้า)")
    rows = db.query(
        "SELECT CASE WHEN headline LIKE 'ของค้าง%' THEN 'ของค้าง (พอขายอีก > 12 ด.)' "
        "            WHEN headline LIKE 'เลิกขายแล้ว · กำลังระบาย%' THEN 'เลิกขายแล้ว · กำลังระบาย' "
        "            ELSE headline END AS topic, COUNT(*) AS n "
        f"{q} GROUP BY CASE WHEN headline LIKE 'ของค้าง%' THEN 'ของค้าง (พอขายอีก > 12 ด.)' "
        "            WHEN headline LIKE 'เลิกขายแล้ว · กำลังระบาย%' THEN 'เลิกขายแล้ว · กำลังระบาย' "
        "            ELSE headline END ORDER BY n DESC", (m,))
    table(rows, [("topic", "หัวข้อ"), ("n", "จำนวน")])
    section("งานของแต่ละทีม")
    rows = db.query("SELECT team, COUNT(*) AS n, COUNT(DISTINCT product_id) AS items FROM product_action "
                    "WHERE as_of_month_no = ? GROUP BY team ORDER BY n DESC", (m,))
    table(rows, [("team", "ทีม"), ("n", "งาน"), ("items", "สินค้า")])


def _sentence(h):
    good, bad = [], []
    sm, sp, st = h["score_money"], h["score_speed"], h["score_steady"]
    if sm is not None:
        (good if sm >= GOOD else bad if sm < MID else []).append(
            "ทำเงินได้มาก" if sm >= GOOD else "ทำเงินได้น้อยกว่ารุ่นที่คล้ายกัน")
    if sp is not None:
        if sp >= GOOD:
            good.append("ขายออกเร็ว")
        elif sp < MID:
            bad.append("ไม่มียอดขาย" if h["cover_month"] is None
                       else f"ของเหลือเยอะ พอขายอีก {num(h['cover_month'])} เดือน")
    if st is not None:
        (good if st >= GOOD else bad if st < MID else []).append(
            "ขายได้ทุกเดือน" if st >= GOOD else "ขายได้ไม่ทุกเดือน")
    return good, bad


def product_card(db, pid=None):
    m = _m(db)
    if m is None:
        print("  ยังไม่ได้คำนวณ (เมนู 5)")
        return
    pid = (pid or ask("รหัสสินค้า")).upper()
    h = db.one("SELECT h.*, p.product_name, p.status FROM product_health h "
               "JOIN product p ON p.product_id = h.product_id "
               "WHERE h.as_of_month_no = ? AND h.product_id = ?", (m, pid))
    if not h:
        print("  ❌ ไม่พบสินค้านี้ในผลคำนวณ")
        return
    ym = no_to_ym(m)
    title(f"{h['product_id']} · {h['product_name']} · ข้อมูลถึง {ym}")
    print(f"  {DECISION_ICON.get(h['decision'], '')} คำแนะนำ: {h['decision']}")
    print(f"  {stars_text(h['stars'])}  {h['label']}  ·  ควรขายต่อไหม: {h['keep_selling']}")
    print(f"  📌 {h['headline']}")
    good, bad = _sentence(h)
    print(f"  ได้ {h['stars']} ดาว · ดี: {', '.join(good) or '-'} · ยังไม่ดี: {', '.join(bad) or '-'}")
    if h["stars"] >= 3 and h["label"] == "ต้องจับตา":
        print("  * ดาวยังสูงเพราะดูยอด 12 ด. แต่ 3 ด. ล่าสุดตกแรง")

    section("เทียบกับรุ่นที่คล้ายกัน")
    tier = {0: "", 1: " · ระดับราคาต่ำ", 2: " · ระดับราคากลาง", 3: " · ระดับราคาสูง"}.get(h["price_tier"], "")
    print(f"  เทียบกับ {h['peer_name']}{tier} {h['peer_n']} รุ่นที่ขายอยู่ (ไม่นับตัวเอง)")
    n1 = (h["peer_n"] or 0) + 1
    rank = lambda r: "-" if r is None else f"อันดับ {r} จาก {n1}"
    print(f"  💰 ทำเงิน     {rank(h['rank_money'])}   (ยอดขายปกติ บาท/เดือน · 12 ด.)")
    print(f"  📦 จำนวนชิ้น  {rank(h['rank_qty'])}   (ยอดขายปกติ ชิ้น/เดือน · 12 ด.)")
    print(f"  🏬 จำนวนสาขา  {rank(h['rank_branch'])}   (สาขาที่ขายได้ · 12 ด.)")
    w = [float(CFG["W_MONEY"]), float(CFG["W_SPEED"]), float(CFG["W_STEADY"])]
    s = sum(w)
    print(f"  ความสำคัญในดาว: ทำเงิน {100 * w[0] / s:.0f}% · ขายออกเร็ว {100 * w[1] / s:.0f}% · "
          f"ขายทุกเดือน {100 * w[2] / s:.0f}%")
    to_star = lambda v: "-" if v is None else f"{min(5, 1 + float(v) / 20):.1f} ดาว"
    print(f"  ดาวรายเรื่อง: ทำเงิน {to_star(h['score_money'])} · ขายออกเร็ว {to_star(h['score_speed']) if h['score_speed'] is not None else 'วัดไม่ได้ (ไม่มีของ)'} · "
          f"ขายทุกเดือน {to_star(h['score_steady'])}")

    section("ตัวเลขหลัก")
    basis = {"YOY6": "6 ด. ล่าสุด เทียบช่วงเดียวกันปีก่อน", "M3": "3 ด. ล่าสุด เทียบ 3 ด. ก่อนหน้า"}
    rows = [
        ("ยอดขายปกติ", f"{num(h['normal_qty'], 1)} ชิ้น/เดือน · {baht(h['normal_baht'])} บาท/เดือน",
         "12 ด. (ตัดเดือนสูงสุด-ต่ำสุด)" if h["n_months"] == 12
         else f"เฉลี่ย {h['n_months']} ด. (ขายมาไม่ถึง 12 ด.)"),
        ("ยอด 3 ด. ล่าสุด", f"{num(h['qty3'], 1)} ชิ้น/เดือน", "3 ด. ล่าสุด"),
        ("สต็อกในคลัง", f"{num(h['stock_qty'], 0)} ชิ้น · รอเข้า {num(h['repeat_qty'], 0)} ชิ้น", f"ณ {ym}"),
        ("พอขายอีก", "ไม่มียอดขาย" if h["cover_month"] is None else f"{num(h['cover_month'])} เดือน",
         "สต็อก ÷ ยอดขายปกติ"),
        ("ควรมี", "- (เลิกขายแล้ว ไม่สั่งซ้ำ)" if h["keep_selling"] == "เลิกขายแล้ว" else
         f"{num(h['should_have_month'])} เดือน · จุดสั่งซื้อ {num(h['reorder_point'], 0)} ชิ้น",
         "" if h["keep_selling"] == "เลิกขายแล้ว" else "Lead Time + ของเผื่อ"),
        ("แนวโน้ม", "-" if h["trend_pct"] is None else
         f"ของเรา {pct(h['trend_pct'])} · กลุ่ม {pct(h['group_trend_pct'])}", basis.get(h["trend_basis"], "-")),
        ("ยอดขายไปทางไหน", h["lifecycle"], ""),
    ]
    for a, b, c in rows:
        print(f"  {a:<16} {b:<45} {c}")
    acts = db.query("SELECT priority_no, team, action_text, action_qty FROM product_action "
                    "WHERE as_of_month_no = ? AND product_id = ? ORDER BY priority_no", (m, pid))
    section("สิ่งที่แต่ละทีมต้องทำ")
    if not acts:
        print("  ไม่มี")
    for a in acts:
        q = "" if a["action_qty"] is None else f" {num(a['action_qty'], 0)}"
        txt = a["action_text"].replace(" (ชิ้น)", "").replace(" (ตัว)", "")
        unit = " ชิ้น" if "(ชิ้น)" in a["action_text"] else " ตัว" if "(ตัว)" in a["action_text"] else ""
        print(f"  {a['priority_no']}. [{a['team']}] {txt}{q if unit else ''}{unit}")


def product_list(db):
    m = _m(db)
    if m is None:
        print("  ยังไม่ได้คำนวณ (เมนู 5)")
        return
    f = ask("กรองตาม (1=ดัน 2=จับตา 3=หยุด 4=เคลียร์ 5=ขายดี ของใกล้หมด 6=ทั้งหมด)", "6")
    cond = {"1": "decision = 'ดัน'", "2": "decision = 'จับตา'", "3": "decision = 'หยุด'",
            "4": "decision = 'เคลียร์'", "5": "headline = 'ขายดี ของใกล้หมด'"}.get(f, "1 = 1")
    rows = db.query(f"SELECT product_id, peer_name, stars, decision, headline, normal_baht "
                    f"FROM product_health WHERE as_of_month_no = ? AND {cond} "
                    f"ORDER BY normal_baht DESC LIMIT 30", (m,))
    table(rows, [("product_id", "รหัส"), ("peer_name", "หมวด"), ("stars", "ดาว"), ("decision", "คำแนะนำ"),
                 ("headline", "หัวข้อ"), ("normal_baht", "ยอดปกติ บาท/ด. · 12 ด.")],
          {"normal_baht": baht})
    print(f"  แสดง {len(rows)} รายการแรก เรียงตามยอดขายปกติ (บาท)")
