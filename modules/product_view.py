"""
product_view.py : หน้าต่างรายละเอียดสินค้า ทำตามหน้าสินค้าในระบบ LIFESTYLE MKT (Firebase)
ทุกการ์ด = 1 คำถาม · คำตอบภาษาธรรมดา · ภาพ 1 ภาพ · เหตุผล 1 บรรทัด
ตัวเลขทุกตัวมาจาก MySQL (ตาราง product_health ที่ SQL ใน sql/14_health.sql คำนวณไว้ + ตารางยอดขาย/สต็อก)
ไม่ใช้ต้นทุนหรือกำไร เพราะโจทย์ห้ามใส่ในงานส่ง

ส่วนท้ายไฟล์ = CRUD ของระบบเรา: "ดาวไม่ตรงกับที่รู้สึก? แจ้งทีมการตลาด" (ตาราง team_feedback)
"""
import html
import math

TEAMS = ["การตลาด", "จัดซื้อ", "VM", "สาขา"]
TEAM_LABELS = {"VM": "หน้าร้าน"}
DECISIONS4 = ["ดัน", "จับตา", "หยุด", "เคลียร์"]


def _e(x):
    return html.escape("" if x is None else str(x))


def _n(v, d=0):
    if v is None:
        return "–"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return _e(v)
    return f"{v:,.{d}f}"


def _f(v):
    return None if v is None else float(v)


def headline_text(t):
    """หัวข้อสินค้าจาก SQL → คำบนจอ ให้ตัวเลขตรงกับกล่องหลักฐาน (เดือนไม่มีทศนิยม · ไม่ใช้ตัวย่อ ด.)"""
    import re
    t = str(t or "")
    t = re.sub(r"พอขายอีก ([\d.]+) เดือน",
               lambda m: f"ถ้าขายเท่าเดิม ต้องใช้ {float(m.group(1)):,.0f} เดือนกว่าจะขายหมด", t)
    return t.replace(" ด. ", " เดือน ").replace(" ด.", " เดือน")


def _stars(n):
    n = int(n or 0)
    return '<span class="stars">' + "★" * n + '<span class="off">' + "☆" * (5 - n) + "</span></span>"


def _star_of(score):
    if score is None:
        return 0
    s = float(score)
    return 5 if s >= 80 else 4 if s >= 60 else 3 if s >= 40 else 2 if s >= 20 else 1


TH_MON = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def _mon(no, year=True):
    no = int(no)
    return TH_MON[no % 12] + (f" {(no // 12 + 543) % 100:02d}" if year else "")


# ---------------- ดึงข้อมูลสินค้า 1 ตัว ----------------
def load(db, pid):
    m = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    # Class ที่ใช้ = ค่าที่ระบบคำนวณเอง (calc_class) · blf_class_sheet = ค่าเดิมจากชีตไว้เทียบ
    has_cc = db.table_exists("calc_class")
    cls_col = "COALESCE(cc.class_calc, p.blf_class)" if has_cc else "p.blf_class"
    h = db.one("SELECT h.*, p.product_name, p.price, p.status, " + cls_col + " AS blf_class, "
               "p.blf_class AS blf_class_sheet, p.lead_time_month, p.first_in_month_no, "
               "c.mch_name, c.mch1_name, c.mch2_name, COALESCE(bc.buffer_month, 0) AS buffer_month, "
               "cb.own_price, cb.qty_disc, cb.qty_nodisc "
               "FROM product_health h JOIN product p ON p.product_id = h.product_id "
               "LEFT JOIN calc_price_now cb ON cb.product_id = h.product_id "
               + ("LEFT JOIN calc_class cc ON cc.product_id = h.product_id " if has_cc else "")
               + "JOIN category c ON c.mch_code = p.mch_code LEFT JOIN blf_class bc ON bc.blf_class = " + cls_col + " "
               "WHERE h.as_of_month_no = ? AND h.product_id = ?", (m, pid))
    if not h:
        return None
    h = dict(h)
    h["m"] = m
    sm = {r["month_no"]: r for r in db.query(
        "SELECT month_no, qty, sales_baht, project_qty FROM sales_month WHERE product_id = ? AND month_no <= ? "
        "ORDER BY month_no", (pid, m))}
    st = {r["month_no"]: r["stock_begin"] for r in db.query(
        "SELECT month_no, stock_begin FROM stock_month WHERE product_id = ? AND month_no <= ?", (pid, m))}
    h["sales"], h["stock"] = sm, st
    h["now"] = db.one("SELECT stock_qty, display_qty, repeat_qty, updated_at FROM stock_now WHERE product_id = ?", (pid,)) or {}
    h["acts"] = db.query("SELECT priority_no, team, action_text, action_qty FROM product_action "
                         "WHERE as_of_month_no = ? AND product_id = ? ORDER BY priority_no", (m, pid))
    h["branches"] = db.query(
        "SELECT b.branch_code, b.branch_name, COALESCE(s.q, 0) AS q, COALESCE(d.display_qty, 0) AS disp "
        "FROM branch b LEFT JOIN (SELECT branch_code, SUM(qty) AS q FROM sales_branch_month WHERE product_id = ? "
        "GROUP BY branch_code) s ON s.branch_code = b.branch_code "
        "LEFT JOIN display_branch d ON d.branch_code = b.branch_code AND d.product_id = ? "
        "WHERE COALESCE(s.q, 0) > 0 OR COALESCE(d.display_qty, 0) > 0 ORDER BY q DESC, disp DESC", (pid, pid))
    return h


def _normal_qty_month(r):
    return max(float(r["qty"] or 0) - float(r["project_qty"] or 0), 0)


def _total_qty_month(r):
    """ยอดขายของเดือน ไม่นับงานโครงการ = ฐานเดียวกับยอดเฉลี่ย/ยอด 3 เดือนใน SQL (11_calc_base.sql)"""
    return _normal_qty_month(r) if r else 0.0


# ---------------- การ์ดคำถาม (แท็บภาพรวม) ----------------
def card_compare(h):
    sq = _f(h["score_qty"]) or 0
    ans = "ติดกลุ่มบน" if sq >= 60 else "กลางกลุ่ม" if sq >= 40 else "กลุ่มล่าง"
    tone = "ok" if sq >= 60 else "" if sq >= 40 else "bad"
    sm = _f(h["score_money"]) or 0
    sub = ("ขายได้มากกว่ารุ่นส่วนใหญ่ที่คล้ายกัน" if sq >= 60 else
           "ขายได้ระดับกลางๆ เมื่อเทียบกับรุ่นที่คล้ายกัน" if sq >= 40 else "ขายได้น้อยกว่ารุ่นส่วนใหญ่ที่คล้ายกัน")
    if sq < 60 and sm >= 60:
        sub, tone = "ขายชิ้นน้อย แต่ทำเงินได้ดี (ดาวคิดจากยอดเงินเป็นหลัก)", ""
    elif sq < 40 and int(h["stars"] or 0) >= 4:
        sub, tone = "ขายชิ้นน้อยกว่ากลุ่ม แต่ขายออกเร็วและขายได้ทุกเดือน ดาวจึงสูง", ""
    n = int(h["peer_n"] or 0) + 1

    def row(lb, rk):
        if not rk or n <= 1:
            return f'<div class="rk"><span>{lb}</span><i class="bar"></i><b>–</b></div>'
        pos = 100 * (1 - (int(rk) - 1) / (n - 1))
        return (f'<div class="rk"><span>{lb}</span><i class="bar"><i class="mid"></i><i class="dot" style="left:{pos:.0f}%"></i></i>'
                f'<b>{int(rk)} / {n}</b></div>')
    vis = row("จำนวนที่ขาย", h["rank_qty"]) + row("ทำเงิน", h["rank_money"]) + row("จำนวนสาขา", h["rank_branch"])
    why = (f"กลุ่ม {_e(h['peer_name'])} {n} รุ่น รวมรุ่นนี้ · ขวา = ดี · ตัวเลข = อันดับ / จำนวนรุ่น "
           "(อันดับ 1 = ดีที่สุด) · เส้นกลาง = รุ่นที่อยู่ตรงกลาง")
    return ("เทียบกับสินค้ากลุ่มเดียวกัน", ans, tone, sub, vis, why)


def card_yoy(h):
    t, g, basis = _f(h["trend_pct"]), _f(h["group_trend_pct"]), h["trend_basis"]
    bt = "6 เดือนล่าสุด เทียบช่วงเดียวกันปีก่อน" if basis == "YOY6" else "3 เดือนล่าสุด เทียบ 3 เดือนก่อนหน้า (วางขายยังไม่ถึงปี)"
    if t is None:
        return ("ปีนี้เทียบปีก่อน", "ยังเทียบไม่ได้", "", "ต้องมียอดช่วงเดียวกันของปีก่อน", "", "ไม่นับยอด Project")
    if (_f(h["normal_qty"]) or 0) < 2:
        return ("ปีนี้เทียบปีก่อน", h["lifecycle"] or "–", "", "ขายน้อยกว่าเดือนละ 2 ชิ้น ดูเป็นจำนวนชิ้นแทน %",
                "", "ขายเพิ่มหรือลดชิ้นเดียว % ก็แกว่งมาก จึงไม่ใช้ % · " + bt)
    gg = g if g is not None else 0
    d = t - gg
    if basis == "YOY6" and d <= -40:
        ans, tone, sub = f"ลดลง {abs(t):.0f}%", "bad", "ลดลงมากกว่ารุ่นที่คล้ายกัน ต้องหาสาเหตุที่ตัวสินค้า"
    elif d >= 25:
        ans, tone, sub = (f"โต {t:.0f}%" if t > 0 else f"ลดลง {abs(t):.0f}%"), "ok", "ดีกว่ารุ่นที่คล้ายกัน"
    elif t < -5 and gg < -5:
        ans, tone, sub = f"ลดลง {abs(t):.0f}%", "", "ลดลงพอๆ กับรุ่นที่คล้ายกัน เป็นเรื่องของตลาด ไม่ใช่ตัวสินค้า"
    elif t > 5:
        ans, tone, sub = f"โต {t:.0f}%", "ok", "โตพอๆ กับรุ่นที่คล้ายกัน"
    else:
        ans, tone, sub = f"{t:+.0f}%", "", "ทรงตัวเหมือนรุ่นที่คล้ายกัน"
    top = max(abs(t), abs(gg), 10)

    def bar(lb, v):
        w = 50 * abs(v) / top
        left = 50 if v >= 0 else 50 - w
        return (f'<div class="rk"><span>{lb}</span><i class="bar zero"><i class="fill {"neg" if v < 0 else ""}" '
                f'style="left:{left:.0f}%;width:{w:.0f}%"></i></i><b>{v:+.0f}%</b></div>')
    return ("ปีนี้เทียบปีก่อน", ans, tone, sub, bar("ตัวนี้", t) + bar("รุ่นที่คล้ายกัน", gg), bt + " · ไม่นับยอด Project")


def _potential(h):
    """ค่าเฉลี่ย 3 เดือนติดกันที่สูงที่สุด ในช่วงที่มีของ (12 เดือนล่าสุด)"""
    m = h["m"]
    months = list(range(m - 11, m + 1))
    best = None
    for i in range(len(months) - 2):
        win = months[i:i + 3]
        if all((h["stock"].get(x) or 0) > 0 for x in win):
            avg = sum(_total_qty_month(h["sales"].get(x)) for x in win) / 3
            best = avg if best is None or avg > best else best
    return best


def card_real_sales(h):
    normal = _f(h["normal_qty"]) or 0
    recent = _f(h.get("qty3")) or 0          # ตัวเลขเดียวกับที่ SQL ใช้ตัดสินกลุ่ม
    pot = _potential(h)
    stock_low = (_f(h["stock_qty"]) or 0) <= max(normal, 1) * 1
    if normal == 0:
        sub = "ยังไม่มียอดขาย"
    elif recent < normal * 0.7 and stock_low:
        sub = "ช่วงนี้ขายได้น้อยลงเพราะของเหลือน้อย ไม่ใช่ลูกค้าไม่ซื้อ"
    elif recent < normal * 0.7:
        sub = f"3 เดือนหลังนี้ขายได้เดือนละ {_q(recent)} ชิ้น จากเดิมเฉลี่ย {_q(normal)} ชิ้น ทั้งที่มีของ"
    elif recent > normal * 1.3:
        sub = "3 เดือนหลังนี้ขายได้ดีกว่าค่าเฉลี่ย"
    else:
        sub = "3 เดือนหลังนี้ขายได้ใกล้เคียงค่าเฉลี่ย"
    if pot and pot > normal * 1.2:
        sub += " · ช่วงที่มีของครบ เคยขายได้มากกว่านี้"
    vals = [("ช่วงขายดีสุด", pot), ("เฉลี่ย 12 เดือน", normal), ("3 เดือนหลังนี้", recent)]
    top = max([v or 0 for _, v in vals] + [1])
    vis = "".join(f'<div class="rk"><span>{lb}</span><i class="bar"><i class="fill {"dark" if lb == "เฉลี่ย 12 เดือน" else ""}" '
                  f'style="width:{100 * (v or 0) / top:.0f}%"></i></i><b>{"–" if v is None else _q(v)}</b></div>' for lb, v in vals)
    why = ("หน่วย = ชิ้นต่อเดือน · เฉลี่ย 12 เดือน = ไม่นับเดือนที่ขายได้มากสุดและน้อยสุดอย่างละ 1 เดือน "
           "· ช่วงขายดีสุด = 3 เดือนติดกันที่ขายได้มากที่สุดตอนที่มีของในคลัง · ไม่นับยอดงานโครงการ (สั่งก้อนใหญ่ครั้งเดียว)")
    return ("ขายได้จริงเดือนละเท่าไหร่", f"เฉลี่ย {_q(normal)} ชิ้น/เดือน", "", sub, vis, why)


def card_stuck(h):
    stock, rep = _f(h["stock_qty"]) or 0, _f(h["repeat_qty"]) or 0
    normal, cover, should = _f(h["normal_qty"]) or 0, _f(h["cover_month"]), _f(h["should_have_month"]) or 0
    lead, buf = _f(h["lead_time_month"]) or 0, _f(h["buffer_month"]) or 0
    ended = h["label"] == "เลิกขายแล้ว"
    if h["status"] == "ORDER" and stock <= 0:
        ans, tone, sub = "ไม่ค้าง", "ok", "สินค้าสั่งผลิตตามออเดอร์ ไม่ต้องเก็บของ"
    elif stock <= 0:
        ans, tone, sub = "ไม่ค้าง · ของหมด", "", ("มีของที่สั่งไว้ยังไม่เข้า " + _n(rep) + " ชิ้น") if rep > 0 else "ไม่มีของที่สั่งไว้"
    elif ended:
        ans, tone, sub = "ค้าง", "bad", f"เลิกขายแล้วแต่ยังเหลือ {_n(stock)} ชิ้น ต้องระบาย"
    elif cover is None or normal == 0:
        ans, tone, sub = "ค้างจริง", "bad", f"มีของ {_n(stock)} ชิ้น แต่ 12 เดือนนี้ขายไม่ได้เลย"
    elif (h["lifecycle"] == "หยุดขาย" or str(h["headline"]).startswith("หยุดขาย")) and stock > 0:
        ans, tone, sub = "ค้างจริง", "bad", f"ไม่มียอดขาย 6 เดือน ทั้งที่มีของ {_n(stock)} ชิ้น"
    elif cover > 12:
        stock_only = stock / normal
        if rep > 0 and stock_only <= 12:
            ans, tone, sub = "ค้างเพราะของที่สั่งไว้", "wait", f"ของในคลังพอดี แต่ยังมีของที่สั่งไว้ยังไม่เข้าอีก {_n(rep)} ชิ้น"
        else:
            ans, tone, sub = "ค้างจริง", "bad", (f"ถ้าขายเท่าเดิม ต้องใช้ {_q(cover)} เดือนกว่าจะขายหมด (เกิน 12 เดือน) "
                                                 f"มากกว่าที่ควรมี {_q(cover / should)} เท่า" if should else
                                                 f"ถ้าขายเท่าเดิม ต้องใช้ {_q(cover)} เดือนกว่าจะขายหมด")
    elif should and cover > should * 1.5:
        ans, tone, sub = "ของเยอะ แต่ยังไม่ค้าง", "wait", f"มีของมากกว่าที่ควรมี {_q(cover / should)} เท่า (แต่ขายหมดได้ภายใน 12 เดือน)"
    elif cover < lead:
        ans, tone, sub = "ไม่ค้าง · ของน้อย", "wait", "ของที่มีขายหมดก่อนของล็อตใหม่จะผลิตเสร็จ อาจขาด"
    elif should and cover < should:
        ans, tone, sub = "ไม่ค้าง · ของใกล้หมด", "wait", f"ของที่มีขายได้อีก {_q(cover)} เดือน น้อยกว่าที่ควรมี ({_q(should)} เดือน)"
    else:
        ans, tone, sub = "ไม่ค้าง", "ok", "มีของพอดีกับเวลาที่ใช้สั่งของ"
    top = max(cover or 0, should, 1) * 1.15
    vis = ""
    if cover is not None and normal > 0:
        vis = (f'<div class="rk"><span>ขายได้อีก</span><i class="bar"><i class="fill {tone}" style="width:{100 * cover / top:.0f}%"></i>'
               f'<i class="mark" style="left:{100 * should / top:.0f}%" title="ควรมี"></i></i><b>{_q(cover)} เดือน</b></div>'
               f'<div class="muted small">ขีดดำ = ควรมีพอขาย {_q(should)} เดือน</div>')
    why = (f"ของในคลัง {_n(stock)} ชิ้น ÷ ขายได้เฉลี่ย {_q(normal)} ชิ้น/เดือน = ขายได้อีก {_q(cover or 0)} เดือน "
           f"(ยังไม่รวมของที่สั่งไว้ยังไม่เข้า {_n(rep)} ชิ้น) · ควรมีพอขาย {_q(should)} เดือน "
           f"= เวลาสั่งผลิต {_q(lead)} เดือน + เผื่อตามเกรดสินค้า {_q(buf)} เดือน · ถือว่าค้างเมื่อต้องใช้เกิน 12 เดือนกว่าจะขายหมด")
    return ("ของค้างจริงไหม", ans, tone, sub, vis, why)


def _price_answer(h):
    # คำตอบใช้กติกาเดียวกับคำแนะนำการระบาย (15_actions.sql): เดือนลดหนัก = ขายจริงต่ำกว่าราคาปกติของตัวเองเกิน 20%
    own, qd, qn = _f(h.get("own_price")), _f(h.get("qty_disc")), _f(h.get("qty_nodisc"))
    if own is None:
        return "ข้อมูลยังน้อย", "", "ขายได้ไม่ถึง 4 เดือน ยังหาราคาปกติไม่ได้"
    if qd is None or qn is None:
        return ("ยังบอกไม่ได้", "",
                          f"ยังไม่เคยขายต่ำกว่าราคาปกติ ฿{own:,.0f} เกิน 20% · ถ้าต้องระบาย ให้ลองลดแล้ววัดผล")
    if qd >= 1.2 * qn:
        return "มีผล", "ok", f"เดือนที่ลดราคาเกิน 20% ขายได้ {_q(qd)} ชิ้น/เดือน · เดือนที่ไม่ลด {_q(qn)} ชิ้น/เดือน"
    return "ไม่ค่อยมีผล", "wait", f"เดือนที่ลดราคาเกิน 20% ขายได้ {_q(qd)} ชิ้น/เดือน · เดือนที่ไม่ลด {_q(qn)} ชิ้น/เดือน ไม่ต่างกันมาก"


def card_price(h):
    rows = []
    for mo in range(h["m"] - 23, h["m"] + 1):
        r = h["sales"].get(mo)
        if not r:
            continue
        q = _normal_qty_month(r)
        if q > 0 and (r["sales_baht"] or 0) > 0:
            rows.append((mo, float(r["sales_baht"]) / float(r["qty"]), q))
    if len(rows) < 3 and h.get("own_price") is None:
        return ("ราคามีผลกับยอดไหม", "ข้อมูลยังน้อย", "", f"มียอดขาย {len(rows)} เดือน",
                "", "ต้องมียอดขายอย่างน้อย 4 เดือนถึงจะหาราคาปกติได้")
    if len(rows) < 3:   # มีราคาปกติแล้ว แต่เดือนที่ขายได้น้อยเกินกว่าจะวาดกราฟ
        ans, tone, sub = _price_answer(h)
        return ("ราคามีผลกับยอดไหม", ans, tone, sub, "",
                "ราคาปกติ = ค่ากลางของราคาขายจริงต่อชิ้นใน 24 เดือน · เดือนลดหนัก = ขายจริงต่ำกว่าราคาปกติเกิน 20%")
    ps, qs = [r[1] for r in rows], [r[2] for r in rows]
    mp, mq = sum(ps) / len(ps), sum(qs) / len(qs)
    sp = math.sqrt(sum((p - mp) ** 2 for p in ps))
    sq = math.sqrt(sum((q - mq) ** 2 for q in qs))
    corr = sum((p - mp) * (q - mq) for p, q in rows_pq(rows)) / (sp * sq) if sp and sq else 0
    best = sorted(rows, key=lambda r: -r[2])[:3]
    rest = [r for r in rows if r not in best]
    pb = sum(r[1] for r in best) / len(best)
    pr = sum(r[1] for r in rest) / len(rest) if rest else pb
    diff = (pb - pr) / pr * 100 if pr else 0
    ans, tone, sub = _price_answer(h)
    sub2 = (f"เดือนที่ขายดี ราคาต่ำกว่าเดือนอื่น {abs(diff):.0f}%" if diff <= -3 else
            "เดือนที่ขายดี ราคาไม่ได้ต่ำกว่าเดือนอื่น" if diff >= 3 else "ราคาใกล้เคียงกันทุกเดือน")
    # ภาพ: จุด = 1 เดือน (แกนนอน = ราคาต่อชิ้น · แกนตั้ง = ชิ้นที่ขาย)
    W, H = 260, 90
    p0, p1, q1 = min(ps), max(ps), max(qs)
    pts = "".join(
        f'<circle cx="{10 + (W - 20) * ((p - p0) / (p1 - p0) if p1 > p0 else .5):.1f}" cy="{H - 10 - (H - 20) * q / q1:.1f}" r="4" '
        f'fill="{"#111" if (mo, p, q) in best else "#C9C5BF"}"><title>{_mon(mo)} : ขาย {q:.0f} ชิ้น · ราคาเฉลี่ย ฿{p:,.0f}</title></circle>'
        for mo, p, q in rows)
    vis = (f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:{W}px"><line x1="10" y1="{H - 10}" x2="{W - 10}" y2="{H - 10}" '
           f'stroke="#E7E5E2"/>{pts}<text x="{W - 10}" y="{H - 1}" font-size="9" text-anchor="end" fill="#8A8785">ราคาต่อชิ้น →</text>'
           f'<text x="10" y="9" font-size="9" fill="#8A8785">↑ ชิ้นที่ขาย</text></svg>'
           f'<div class="muted small">{sub2} · จุดดำ = 3 เดือนที่ขายดีที่สุด · ชี้จุดเพื่อดูเดือน</div>')
    why = ("ราคาปกติ = ค่ากลางของราคาขายจริงต่อชิ้นใน 24 เดือน · เดือนลดหนัก = ขายจริงต่ำกว่าราคาปกติเกิน 20% · "
           "มีผล = เดือนลดหนักขายได้มากกว่าเดือนปกติ 20% ขึ้นไป (ไม่นับเดือนที่ของหมด)")
    return ("ราคามีผลกับยอดไหม", ans, tone, sub, vis, why)


def rows_pq(rows):
    return [(r[1], r[2]) for r in rows]


def card_reorder(h):
    normal = _f(h["normal_qty"]) or 0
    stock, rep = _f(h["stock_qty"]) or 0, _f(h["repeat_qty"]) or 0
    rp, should = _f(h["reorder_point"]) or 0, _f(h["should_have_month"]) or 0
    lead = _f(h["lead_time_month"]) or 0
    if h["label"] == "เลิกขายแล้ว":
        return ("ต้องสั่งเพิ่มเมื่อไหร่", "ไม่สั่งเพิ่ม", "", "เลิกขายแล้ว ให้ดูที่การระบายของ", "",
                "ไม่ต้องเตรียมรุ่นมาแทนตัวนี้")
    if h["status"] == "ORDER":
        return ("ต้องสั่งเพิ่มเมื่อไหร่", "สั่งผลิตตามออเดอร์", "", "ไม่ต้องเก็บของล่วงหน้า", "", "")
    if normal == 0:
        return ("ต้องสั่งเพิ่มเมื่อไหร่", "ยังไม่ต้องสั่ง", "", "12 เดือนนี้ยังขายไม่ได้", "", "")
    if h["decision"] == "เคลียร์":
        return ("ต้องสั่งเพิ่มเมื่อไหร่", "ยังไม่สั่ง", "wait", "ระบายของที่ค้างก่อน แล้วค่อยดูใหม่", "",
                f"อยู่กลุ่มของค้าง · ของที่มีขายได้อีก {_q(h['cover_month'] or 0)} เดือน")
    if h["decision"] == "หยุด" or h["keep_selling"] == "พิจารณาเลิก":
        return ("ต้องสั่งเพิ่มเมื่อไหร่", "ไม่แนะนำให้สั่งเพิ่ม", "bad", "ขายได้น้อยกว่ารุ่นที่คล้ายกัน (อยู่กลุ่มขายน้อย)", "",
                "ถ้าทีมเห็นว่ายังควรขาย แจ้งในช่องความเห็นด้านล่าง")
    left = (stock + rep - rp) / normal
    if left <= 0:
        ans, tone, sub = "ถึงเวลาสั่งแล้ว", "bad", f"ของที่มี + ของที่สั่งไว้ยังไม่เข้า รวม {_n(stock + rep)} ชิ้น ต่ำกว่าจุดที่ต้องสั่ง"
    else:
        ans, tone, sub = f"อีก {_q(left)} เดือน", "ok" if left > 1 else "wait", f"สั่งเมื่อของเหลือ {_n(rp)} ชิ้น (รวมของที่สั่งไว้ยังไม่เข้า)"
    total = max(stock + rep, rp, 1) * 1.1
    vis = (f'<div class="rk"><span>มีทั้งหมด</span><i class="bar"><i class="fill" style="width:{100 * (stock + rep) / total:.0f}%"></i>'
           f'<i class="mark" style="left:{100 * rp / total:.0f}%"></i></i><b>{_n(stock + rep)}</b></div>'
           f'<div class="muted small">ขีดดำ = ถึงตรงนี้ต้องสั่ง ({_n(rp)} ชิ้น)</div>')
    why = (f"จุดที่ต้องสั่ง = ขายได้เฉลี่ย {_q(normal)} ชิ้น/เดือน × ควรมีพอขาย {_q(should)} เดือน (สั่งผลิตใช้เวลา {_q(lead)} เดือน + เผื่อ) "
           f"· มีทั้งหมด = ของในคลัง {_n(stock)} + ของที่สั่งไว้ยังไม่เข้า {_n(rep)}")
    return ("ต้องสั่งเพิ่มเมื่อไหร่", ans, tone, sub, vis, why)


def card_keep(h):
    ks = h["keep_selling"] or "–"
    tone = {"ไปต่อ": "ok", "ไปต่อแบบระวัง": "wait", "ไปต่อ · ระบายก่อนสั่ง": "wait", "พิจารณาเลิก": "bad",
            "ต้องจับตา": "wait"}.get(ks, "")
    stars = int(h["stars"] or 0)
    cover = _f(h["cover_month"])
    falling = h["lifecycle"] in ("ลดลง",) or ks == "ไปต่อแบบระวัง" and stars >= 4
    crash = h["lifecycle"] == "ยอดตกแรง" or str(h["headline"]).startswith("3 ด. ล่าสุด ยอดตกแรง")
    checks = [(h["label"] != "เลิกขายแล้ว", "ยังไม่เลิกขาย"),
              (not crash, "3 เดือนหลังนี้ ยอดไม่ตกแรง (ตอนที่มีของขาย)"),
              (stars >= 4, f"ขายได้ดีในกลุ่ม (ได้ {stars} ดาว · ต้อง 4 ดาวขึ้นไป)"),
              (not falling, "6 เดือนหลังนี้ ยอดไม่ได้ลดลงหนักกว่ารุ่นที่คล้ายกัน"),
              (cover is None or cover <= 12, "ของที่มีขายหมดได้ภายใน 12 เดือน" + (f" (ใช้ {_q(cover)} เดือน)" if cover is not None else ""))]
    vis = "".join(f'<div class="ck {"y" if ok else "n"}">{"✓" if ok else "✕"} {_e(t)}</div>' for ok, t in checks)
    sub = "ระบบช่วยชี้ ทีมเป็นคนตัดสิน"
    why = ("ตรวจตามลำดับ: ไม่ผ่านข้อ 1 = เลิกขายแล้ว · ข้อ 2 = ต้องจับตา · ข้อ 3 ได้ 3 ดาว = ไปต่อแบบระวัง, 2 ดาวลงมา = พิจารณาเลิก "
           "· ข้อ 4 = ไปต่อแบบระวัง · ข้อ 5 = ไปต่อ · ระบายก่อนสั่ง · ผ่านทุกข้อ = ไปต่อ")
    return ("ควรขายต่อไหม", ks, tone, sub, vis, why)


def card_dcf(h, d):
    """Class / Demand / สถานะสต็อก คำนวณเองตามกติกา DC Forecast (เทียบกับค่าในชีต)"""
    from modules.dcf_calc import DEM_TH, INV_TH
    cls = d["class_calc"].replace("BLF Class ", "Class ").replace("BLF ", "")
    if h.get("blf_class") == "X":                    # JYSK / สั่งผลิตตามออเดอร์ ไม่มีคลาส
        cls = "Class X"
    star =" ★ ดาวรุ่ง" if d["rising_star"] else ""
    ans = (cls if cls == d["demand_calc"] else f"{cls} · {d['demand_calc']}") + star
    inv = d["inv_calc"]
    tone = {"Stock Out": "bad", "Balanced": "ok", "Over Stock": "wait"}.get(inv, "")
    cv = d["cover_calc"]
    stopped = h["label"] == "เลิกขายแล้ว" or str(h["status"]).upper() in ("DISCONTINUED", "CLEARANCE")
    inv_t = INV_TH.get(inv, inv)
    if stopped and inv == "Stock Out":
        inv_t, tone = "ของใกล้หมด (เลิกขาย ไม่ต้องสั่ง)", ""
    elif str(h["status"]).upper() == "ORDER" and inv == "Stock Out":
        inv_t, tone = "ไม่มีของ (สั่งผลิตตามออเดอร์)", ""
    elif inv == "Stock Out" and d["trim_qty"] == 0:
        inv_t, tone = "ไม่มีของ และยังไม่มียอดขาย", ""
    elif inv == "Stock Out" and (h["decision"] in ("หยุด", "เคลียร์") or h["keep_selling"] == "พิจารณาเลิก"):
        inv_t, tone = f"ของต่ำกว่าที่ควรมี แต่คำแนะนำคือ {h['decision']} จึงยังไม่แนะนำให้สั่ง", "wait"
    # ไม่โชว์ตัวเลข "ควรมีกี่เดือน" ซ้ำ เพราะกติกา DC Forecast คิดของเผื่อต่างจากการ์ด "ของค้างจริงไหม"
    sub = f"{DEM_TH.get(d['demand_calc'], '')} · {inv_t} (ตามกติกา DC Forecast)"
    sheet = str(h.get("blf_class_sheet") or h.get("blf_class") or "-")
    same = sheet[:1] == cls.replace("Class ", "")[:1] or (sheet == "N" and cls == "New") or (sheet == "D" and cls == "Dead")
    vis = (f'<div class="ck {"y" if same else "n"}">{"✓ ตรงกับชีตบริษัท" if same else "≠ ชีตบริษัทยังเป็น " + _e(sheet) + " · ควรทบทวนของเผื่อ"}'
           f'</div><div class="muted small">ระบบใช้ Class ที่คำนวณได้นี้คิดของเผื่อและจำนวนที่ต้องสั่ง</div>'
           f'<div class="muted small">ขายได้ {d["sold_months"]} จาก 12 เดือน · หมวด {_e(d["fs"])} moving'
           f'</div><div class="muted small">ยอดเฉลี่ยที่ใช้จัด Class (รวม Project · ไม่ตัดเดือนสูง/ต่ำ ตามกติกาบริษัท) '
           f'{d["avg_qty"]:.1f} ชิ้น/เดือน</div>')
    why = ("คิดแบบหน้า DC Forecast: Demand นับเดือนที่ขายได้ใน 12 เดือน (ของใหม่ไม่เกิน 360 วัน = New) · "
           "Class เทียบยอดเฉลี่ยกับรุ่นในหมวดและช่วงราคาเดียวกัน ตัวที่รวมกันทำยอด 51% แรก = A, ถึง 21% = B, ที่เหลือ = C · "
           "เส้นประในกราฟ = ขายได้เฉลี่ยต่อเดือน (ไม่นับเดือนที่ขายได้มากสุดและน้อยสุด) · "
           "สถานะของ = (ของในคลัง + ของที่สั่งไว้ยังไม่เข้า) ÷ ยอดขายเฉลี่ย เทียบกับเวลาสั่งผลิต + ของเผื่อ · คำนวณใหม่ทุกครั้งที่โหลดข้อมูล")
    return ("Class · Demand · สต็อก", ans, tone, sub, vis, why)


def _card(c):
    q, ans, tone, sub, vis, why = c
    # วิธีคิดซ่อนไว้ใต้ "? วิธีคิด" ให้การ์ดสั้นลง (เนื้อหาเต็มอยู่หน้าวิธีคำนวณ)
    help_ = f'<details class="qw qhelp"><summary>? วิธีคิด</summary>{why}</details>' if why else ""
    return (f'<div class="qc"><div class="qq">{_e(q)}</div><div class="qa {tone}">{_e(ans)}</div>'
            f'<div class="qs">{_e(sub)}</div><div class="qv">{vis}</div>{help_}</div>')


NO_DATA = ("ยังเทียบไม่ได้", "ข้อมูลยังน้อย", "ยังบอกไม่ได้")


def merge_cards(title, main, extras):
    """รวมการ์ดหลายใบเป็นใบเดียว: คำตอบหลักจากใบแรก · ใบอื่นเป็นหัวข้อย่อย (ไม่มีข้อมูลแสดงแค่บรรทัดเดียว)"""
    _, ans, tone, sub, vis, why = main
    parts, whys = [vis], [f"<b>{_e(main[0])}</b>: {why}"] if why else []
    for c in extras:
        q2, a2, t2, s2, v2, w2 = c
        nodata = a2 in NO_DATA
        parts.append(f'<div class="qx"><div class="qxh">{_e(q2)} <b class="{t2}">{_e(a2)}</b></div>'
                     + ("" if nodata else f'<div class="qxs">{_e(s2)}</div>{v2}') + "</div>")
        if w2:
            whys.append(f"<b>{_e(q2)}</b>: {w2}")
    return (title, ans, tone, sub, "".join(parts), "<br>".join(whys))


# ---------------- แท็บอื่น ----------------
def peer_rankings(db, h):
    """ใช้ชุดเทียบเดียวกับสูตร SQL และนับตัวที่เปิดอยู่รวมในอันดับ."""
    return db.query(
        """WITH members AS (
            SELECT p.product_id, p.product_name, b.normal_baht, c.margin_pct,
                   CASE WHEN p.product_id = target.product_id OR
                       (b.is_member = 1 AND (target.seasoned_only = 0 OR b.age_month >= 6))
                       THEN 1 ELSE 0 END AS in_sales
            FROM calc_peer target
            JOIN calc_param current_month ON current_month.m = ?
            JOIN calc_peer peer ON peer.peer_level = target.peer_level
                 AND peer.peer_key = target.peer_key AND peer.price_tier = target.price_tier
            JOIN calc_base b ON b.product_id = peer.product_id
            JOIN product p ON p.product_id = b.product_id
            LEFT JOIN calc_margin c ON c.product_id = b.product_id
            WHERE target.product_id = ?
        ), ranked AS (
            SELECT product_id, product_name, normal_baht, margin_pct,
                   CASE WHEN in_sales = 1 THEN RANK() OVER
                        (PARTITION BY in_sales ORDER BY normal_baht DESC) END AS sales_rank,
                   CASE WHEN margin_pct IS NOT NULL THEN RANK() OVER
                        (ORDER BY CASE WHEN margin_pct IS NULL THEN 1 ELSE 0 END, margin_pct DESC) END AS margin_rank
            FROM members
        )
        SELECT product_id, product_name, normal_baht, margin_pct, sales_rank, margin_rank
        FROM ranked WHERE sales_rank IS NOT NULL OR (? = 1 AND margin_rank IS NOT NULL)
        ORDER BY CASE WHEN sales_rank IS NULL THEN 1 ELSE 0 END, sales_rank, product_id""",
        (h["m"], h["product_id"], int(h.get("score_margin") is not None)),
    )


def _peer_dialog(h, peers):
    show_margin = h.get("score_margin") is not None
    margin_columns = "<th>อันดับกำไร</th><th>กำไร (%)</th>" if show_margin else ""
    rows = []
    for peer in peers:
        current = peer["product_id"] == h["product_id"]
        margin = (f'<td>{_n(peer["margin_rank"])}</td><td>{_n(peer["margin_pct"], 1)}</td>') if show_margin else ""
        rows.append(
            f'<tr{" class=peer-current" if current else ""} data-sales="{peer["sales_rank"] or ""}" '
            f'data-margin="{peer["margin_rank"] or ""}"><td>{_e(peer["product_id"])}</td>'
            f'<td>{_e(peer["product_name"])}{" · รุ่นนี้" if current else ""}</td>'
            f'<td>{_n(peer["sales_rank"])}</td><td>{_n(peer["normal_baht"])}</td>{margin}</tr>'
        )
    help_text = "อันดับ 1 คือค่าสูงสุด ตัวที่ค่าเท่ากันใช้อันดับเดียวกัน"
    if show_margin:
        help_text += " · อันดับกำไรเทียบเฉพาะรุ่นที่มีข้อมูลคำนวณกำไร"
    return (
        '<dialog class="peer-dialog" aria-label="อันดับสินค้าในกลุ่ม">'
        '<form method="dialog" class="peer-title"><h3>อันดับสินค้าในกลุ่ม</h3><button autofocus>ปิด</button></form>'
        f'<p>{_e(h["peer_name"])} · {len(peers):,} รุ่นในรายการ</p><p class="muted">{_e(help_text)}</p>'
        '<div class="peer-scroll"><table class="t"><thead><tr><th>รหัส</th><th>สินค้า</th>'
        f'<th>อันดับทำเงิน</th><th>ขายได้เฉลี่ย/เดือน (บาท)</th>{margin_columns}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div></dialog>'
    )


def tab_stars(h, peers=()):
    has_mg = h.get("score_margin") is not None
    subject = next((r for r in peers if r["product_id"] == h["product_id"]), None)
    sales_n = sum(r["sales_rank"] is not None for r in peers)
    margin_n = sum(r["margin_rank"] is not None for r in peers)
    sales_rank = f"อันดับ {_n(subject['sales_rank'])} จาก {sales_n:,}" if subject else f"อันดับ {_n(h['rank_money'])}"
    margin_rank = (f"อันดับ {_n(subject['margin_rank'])} จาก {margin_n:,}"
                   if subject and subject["margin_rank"] is not None else f"อันดับ {_n(h.get('rank_margin'))}")
    parts = [("ทำเงิน", 40, h["score_money"], f"{sales_rank} · ยอดขายเป็นบาท")]
    if has_mg:
        parts.append(("กำไร", 30, h["score_margin"],
                      f"{margin_rank} · % กำไร {_n(h.get('margin_pct'), 1)}% (หลังหักส่วนลดจริง)"))
    parts += [("ขายออกเร็ว", 20, h["score_speed"],
               "ของหมด วัดไม่ได้ ไม่นับเรื่องนี้" if h["score_speed"] is None else
               f"ของที่มีพอขายอีก {_n(h['cover_month'])} เดือน"),
              ("ขายทุกเดือน", 10, h["score_steady"], "นับเดือนที่ขายได้อย่างน้อยครึ่งหนึ่งของค่าเฉลี่ย · ไม่นับเดือนที่ของหมด")]
    good = [n for n, _, s_, _ in parts if s_ is not None and float(s_) >= 60]
    bad = [n for n, _, s_, _ in parts if s_ is not None and float(s_) < 40]
    words = {"ทำเงิน": ("ทำเงินได้มาก", "ทำเงินได้น้อย"), "กำไร": ("กำไรดี", "กำไรน้อย"),
             "ขายออกเร็ว": ("ขายออกเร็ว", "ขายออกช้า"), "ขายทุกเดือน": ("ขายได้ทุกเดือน", "ขายไม่สม่ำเสมอ")}
    story = (" ".join(words[x][0] for x in good) + ((" แต่ " + " ".join(words[x][1] for x in bad)) if bad else "")) \
        or "ทุกเรื่องอยู่ระดับกลางเมื่อเทียบกับรุ่นที่คล้ายกัน"
    rows = []
    for n, w, score, text in parts:
        caption = _e(text)
        metric = {"ทำเงิน": "sales", "กำไร": "margin"}.get(n)
        if peers and metric:
            open_dialog = (
                "var d=this.closest('.ppm-card').querySelector('.peer-dialog'),b=d.querySelector('tbody'),k=this.dataset.metric;"
                "var rank=r=>Number(r.dataset[k]||Infinity);"
                "Array.from(b.rows).sort((a,c)=>rank(a)-rank(c)).forEach(r=>b.appendChild(r));d.showModal();"
            )
            caption = (f'<button type="button" class="peer-link" data-metric="{metric}" '
                       f'aria-label="ดูอันดับในกลุ่ม: {_e(n)}" onclick="{open_dialog}">{caption}</button>')
        rows.append(
            f'<div class="sp"><div><b>{_e(n)}</b> {_stars(_star_of(score))} <span class="muted">{"–" if score is None else _n(score)}</span>'
            f'<div class="muted small">{caption}</div></div><div class="w">{w}%</div></div>'
        )
    note = ('ℹ️ น้ำหนักเหมือนระบบ MKT: ทำเงิน 40 · กำไร 30 · ขายออกเร็ว 20 · ขายทุกเดือน 10 · เรื่องไหนไม่มีข้อมูลจะไม่นับ' if has_mg else
            'ℹ️ ยังไม่มีข้อมูลกำไร · ไม่นับเรื่องนี้ ข้อมูลต้นทุนเปิดเฉพาะคนที่มีสิทธิ์ (เหมือนระบบ MKT) '
            'งานนี้จึงคิดดาวจาก ทำเงิน 40 · ขายออกเร็ว 20 · ขายทุกเดือน 10')
    return (f'<div class="tabgrid"><div class="ppm-card"><h3>☆ ที่มาของดาว</h3>'
            f'<div class="bigstar">{_stars(h["stars"])} <b>{_n(h["stars"])}</b>/5</div><p>{_e(story)}</p>'
            f'<div class="muted small">ดาวคิดยังไง: คะแนนรวม {_n(h["score_total"])} / 100 · 80+ = 5 ดาว · 60+ = 4 · 40+ = 3 · 20+ = 2'
            f'</div></div><div class="ppm-card"><div class="muted small" style="text-align:right">เรียงตามน้ำหนักที่ใช้คิดดาว · น้ำหนัก</div>'
            + "".join(rows)
            + (_peer_dialog(h, peers) if peers else "")
            + '</div></div>')   # ตัดหมายเหตุน้ำหนัก (ระบบ MKT) ออกตามที่ Boss ขอ


def card_margin(h, margin_n=0):
    """การ์ดกำไร (แสดงเฉพาะเมื่อมีข้อมูลต้นทุน)"""
    mg, rk, n = h.get("margin_pct"), h.get("rank_margin"), margin_n
    sm = _f(h.get("score_margin"))
    ans = f"กำไร {float(mg):.0f}%" if mg is not None else "–"
    tone = "ok" if (sm or 0) >= 60 else "bad" if sm is not None and sm < 40 else ""
    sub = ("กำไรดีกว่ารุ่นส่วนใหญ่ที่คล้ายกัน" if (sm or 0) >= 60 else
           "กำไรน้อยกว่ารุ่นส่วนใหญ่ที่คล้ายกัน" if sm is not None and sm < 40 else "กำไรระดับกลางของกลุ่ม")
    vis = ""
    if rk and n > 1:
        pos = 100 * (1 - (int(rk) - 1) / (n - 1))
        vis = (f'<div class="rk"><span>อันดับกำไร</span><i class="bar"><i class="mid"></i><i class="dot" style="left:{pos:.0f}%"></i></i>'
               f'<b>{int(rk)} / {n}</b></div>')
    why = "% กำไร 12 เดือน = (ยอดขายไม่รวม VAT − ต้นทุน × จำนวนชิ้น) ÷ ยอดขายไม่รวม VAT · ข้อมูลต้นทุนเห็นเฉพาะในเครื่องที่มีสิทธิ์"
    return ("กำไรเป็นยังไง", ans, tone, sub, vis, why)


def tab_branch(h):
    br = h["branches"]
    tot = sum(float(r["q"] or 0) for r in br)
    if tot <= 0:
        return '<div class="ppm-card"><h3>เหมาะกับสาขาไหน</h3><p class="muted">ยังไม่มียอดขายแยกสาขา</p></div>'
    run, core = 0, set()
    for r in br:
        if run < tot * 0.6:
            core.add(r["branch_code"])
        run += float(r["q"] or 0)
    sold = [r for r in br if (r["q"] or 0) > 0]
    idle = [r for r in br if (r["q"] or 0) == 0 and (r["disp"] or 0) > 0]
    top = max(float(r["q"] or 0) for r in br)
    rows = "".join(
        f'<div class="rk"><span>{"🏬 " if (r["disp"] or 0) > 0 else ""}{_e(r["branch_name"] or r["branch_code"])}</span>'
        f'<i class="bar"><i class="fill {"dark" if r["branch_code"] in core else ""}" style="width:{100 * float(r["q"] or 0) / top:.0f}%"></i></i>'
        f'<b>{_n(r["q"])} ({100 * float(r["q"] or 0) / tot:.0f}%)</b></div>' for r in sold)
    ans = f"ขายได้ {len(sold)} สาขา · {len(core)} สาขาแรกทำยอด 60%"
    idle_t = ("มีตัวโชว์แต่ยังขายไม่ได้: " + ", ".join(_e(r["branch_name"] or r["branch_code"]) for r in idle)) if idle else ""
    return (f'<div class="ppm-card"><h3>🏬 เหมาะกับสาขาไหน</h3><div class="qa">{_e(ans)}</div>'
            f'<div class="qs">{idle_t}</div>{rows}<div class="qw">ยอดขายแยกสาขาตั้งแต่วางขาย · 🏬 = สาขาที่มีตัวโชว์ · '
            f'แถบเข้ม = สาขาหลักที่รวมกันได้ 60% ของยอด</div></div>')


def tab_life(h):
    first = min(h["sales"]) if h["sales"] else None
    lc = h["lifecycle"] or "–"
    if first is None:
        return '<div class="ppm-card"><h3>สินค้าอยู่ช่วงไหน</h3><p class="muted">ยังไม่มียอดขาย</p></div>'
    first_quarter = first // 3
    last = int(h["m"])
    last_quarter = last // 3
    sales_by_quarter = {}
    for mo, r in h["sales"].items():
        quarter = mo // 3
        sales_by_quarter[quarter] = sales_by_quarter.get(quarter, 0) + _normal_qty_month(r)
    periods = []
    for quarter in range(first_quarter, last_quarter + 1):
        start, end = max(first, quarter * 3), min(last, quarter * 3 + 2)
        months = end - start + 1
        value = sales_by_quarter.get(quarter, 0) / months
        periods.append((f'Q{quarter % 4 + 1}/{quarter // 4 + 543}', start, end, months, value))
    top = max([p[4] for p in periods] + [1])
    width, height = max(640, 88 * len(periods)), 154
    baseline = height - 29
    step = (width - 20) / len(periods)
    columns = []
    for i, (label, start, end, months, value) in enumerate(periods):
        center = 10 + (i + .5) * step
        bar_height = (baseline - 24) * value / top
        color = "currentColor" if i == len(periods) - 1 else "#A89C8C"
        label += "*" if months < 3 else ""
        tooltip = f'{label} · {_mon(start)} ถึง {_mon(end)} · เฉลี่ย {_n(value, 1)} ชิ้น/เดือน'
        columns.append(
            f'<g><title>{_e(tooltip)}</title>'
            f'<rect x="{center - step * .32:.1f}" y="{baseline - bar_height:.1f}" width="{step * .64:.1f}" '
            f'height="{bar_height:.1f}" rx="3" fill="{color}"/>'
            f'<text x="{center:.1f}" y="{baseline - bar_height - 5:.1f}" text-anchor="middle">{_n(value, 1)}</text>'
            f'<text x="{center:.1f}" y="{baseline + 17}" text-anchor="middle">{_e(label)}</text></g>')
    svg = (f'<div class="pz-life-chart"><svg viewBox="0 0 {width} {height}" width="100%" style="min-width:{width}px" '
           f'role="img" aria-label="ยอดขายเฉลี่ยต่อเดือน แยกตามไตรมาสปฏิทิน">'
           f'<line x1="10" x2="{width - 10}" y1="{baseline}" y2="{baseline}" stroke="currentColor" opacity=".18"/>'
           + "".join(columns) + '</svg></div>')
    age = h["age_month"]
    return (f'<div class="ppm-card"><h3>〽️ สินค้าอยู่ช่วงไหน</h3><div class="qa">{_e(lc)}</div>'
            f'<div class="qs">วางขายมา {_n(age)} เดือน (เริ่มขาย {_mon(first)})</div>'
            f'<div class="muted small">ยอดขายเฉลี่ย (ชิ้น/เดือน) ตามไตรมาสปฏิทิน พ.ศ. · * มีข้อมูลไม่ครบ 3 เดือน</div>{svg}'
            f'<div class="qw">ดูจากอายุหลังวางขาย และยอด 6 เดือนล่าสุด เทียบช่วงเดียวกันปีก่อน (ถ้ายังไม่ถึงปี ใช้ 3 เดือนล่าสุด '
            f'เทียบ 3 เดือนก่อน) · ไม่นับว่าขาลงถ้ายอดตกเพราะของหมด · ไม่นับยอด Project · ชี้แท่งเพื่อดูตัวเลข</div></div>')


def chart12(h):
    m = h["m"]
    months = list(range(m - 11, m + 1))
    # แท่ง = ยอดขายไม่นับงานโครงการ (ฐานเดียวกับเส้นค่าเฉลี่ยและการจัดกลุ่มใน SQL)
    qty = [_total_qty_month(h["sales"].get(x)) for x in months]
    proj = [float((h["sales"].get(x) or {}).get("project_qty") or 0) for x in months]
    stock = [h["stock"].get(x) for x in months]
    normal = _f(h["normal_qty"]) or 0
    W, H, L, T, B = 860, 230, 46, 30, 52
    top = max(qty + [normal, 1]) * 1.2
    sy = lambda v: H - B - (H - T - B) * v / top  # noqa: E731
    step = (W - L - 10) / 12
    bw = step * .52
    o = [f'<svg class="pc" viewBox="0 0 {W} {H}" width="100%"><style>.pc text{{font-family:inherit}}'
         '.pc .b:hover rect.v{opacity:.7}.pc .tip{opacity:0;pointer-events:none}.pc .b:hover .tip{opacity:1}</style>'
         f'<text x="0" y="14" font-size="14" font-weight="600" fill="#1A1A1A">ยอดขาย 12 เดือน (ชิ้น)</text>'
         f'<text x="{W}" y="14" font-size="11.5" text-anchor="end" fill="#4A4848">แท่งดำ = 3 เดือนหลังนี้ · '
         f'เส้นประ = ขายได้เฉลี่ย {_q(normal)} ชิ้น/เดือน</text>']
    for i, (mo, q, s, pj) in enumerate(zip(months, qty, stock, proj)):
        x = L + step * i + (step - bw) / 2
        c = "#111" if i >= 9 else "#D6D3CE"
        tip = (f"{_mon(mo)} : ขาย {q:.0f} ชิ้น" + (f" (ไม่นับงานโครงการอีก {pj:.0f} ชิ้น)" if pj else "")
               + f" · ของในคลังต้นเดือน {'–' if s is None else f'{float(s):.0f}'}")
        tw = 12 + 6.6 * len(tip)
        tx = min(max(x + bw / 2 - tw / 2, 2), W - tw - 2)
        ty = max(sy(q) - 40, 0)
        o.append(f'<g class="b"><rect x="{L + step * i:.1f}" y="{T}" width="{step:.1f}" height="{H - T}" fill="transparent"/>'
                 f'<rect class="v" x="{x:.1f}" y="{sy(q):.1f}" width="{bw:.1f}" height="{H - B - sy(q):.1f}" rx="5" fill="{c}"/>'
                 f'<text x="{x + bw / 2:.1f}" y="{sy(q) - 5:.1f}" font-size="12" text-anchor="middle">{q:.0f}</text>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - B + 16}" font-size="11" text-anchor="middle" fill="#4A4848">{_mon(mo, i in (0, 2) or mo % 12 == 0)}</text>'
                 f'<text x="{x + bw / 2:.1f}" y="{H - 6}" font-size="12" text-anchor="middle" '
                 f'fill="{"#AE3636" if (s or 0) <= 0 else "#1A1A1A"}">{"–" if s is None else f"{float(s):.0f}"}</text>'
                 f'<g class="tip"><rect x="{tx:.0f}" y="{ty:.0f}" width="{tw:.0f}" height="24" rx="8" fill="#111"/>'
                 f'<text x="{tx + tw / 2:.0f}" y="{ty + 16:.0f}" font-size="12" fill="#fff" text-anchor="middle">{_e(tip)}</text></g></g>')
    if normal:
        o.append(f'<line x1="{L}" x2="{W - 10}" y1="{sy(normal):.1f}" y2="{sy(normal):.1f}" stroke="#8A8785" stroke-dasharray="5 4" pointer-events="none"/>')
    o.append(f'<text x="0" y="{H - 6}" font-size="10.5" fill="#8A8785">ในคลัง</text></svg>')
    return "".join(o)


def chart_stock12(h):
    """หลักฐานของค้าง: สต็อกต้นเดือน (แท่งอ่อน) เทียบยอดขาย (แท่งเข้ม) 12 เดือน + เส้นประ = ระดับที่ควรมี"""
    m = h["m"]
    months = list(range(m - 11, m + 1))
    qty = [_total_qty_month(h["sales"].get(x)) for x in months]
    stock = [h["stock"].get(x) for x in months]
    if stock[-1] is None:               # เดือนล่าสุดยังไม่มีสต็อกต้นเดือน ใช้ของในคลังวันนี้แทน
        stock[-1] = h["stock_qty"]
    stock = [None if s is None else float(s) for s in stock]
    should = (_f(h["should_have_month"]) or 0) * (_f(h["normal_qty"]) or 0)
    W, H, L, T, B = 860, 230, 40, 30, 40
    top = max([s or 0 for s in stock] + qty + [should, 1]) * 1.15
    sy = lambda v: H - B - (H - T - B) * v / top  # noqa: E731
    step = (W - L - 10) / 12
    bw = step * .34
    o = [f'<svg class="pc" viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="สต็อกเทียบยอดขาย 12 เดือน">'
         '<style>.pc text{font-family:inherit}</style>'
         '<text x="0" y="14" font-size="14" font-weight="600" fill="#1A1A1A">ของในคลัง เทียบ ยอดขาย 12 เดือน (ชิ้น)</text>'
         f'<text x="{W}" y="14" font-size="11.5" text-anchor="end" fill="#4A4848">แท่งฟ้า = ของในคลังต้นเดือน · แท่งดำ = ขายได้'
         + (f' · เส้นแดง = ควรมีแค่ {should:,.0f} ชิ้น' if should else "") + '</text>']
    for i, (mo, q, s) in enumerate(zip(months, qty, stock)):
        x = L + step * i + step * .14
        sv = s or 0
        o.append(f'<g><title>{_e(_mon(mo))} : ของในคลัง {"–" if s is None else f"{s:,.0f}"} ชิ้น · ขาย {q:,.0f} ชิ้น</title>'
                 f'<rect x="{x:.1f}" y="{sy(sv):.1f}" width="{bw:.1f}" height="{H - B - sy(sv):.1f}" rx="4" fill="#9CC3E6"/>'
                 f'<rect x="{x + bw + 3:.1f}" y="{sy(q):.1f}" width="{bw:.1f}" height="{H - B - sy(q):.1f}" rx="4" fill="#111"/>'
                 f'<text x="{x + bw:.1f}" y="{sy(sv) - 5:.1f}" font-size="11" text-anchor="middle">{"–" if s is None else f"{s:,.0f}"}</text>'
                 f'<text x="{x + bw:.1f}" y="{H - B + 16}" font-size="11" text-anchor="middle" fill="#4A4848">'
                 f'{_mon(mo, i in (0, 2) or mo % 12 == 0)}</text></g>')
    if should:
        o.append(f'<line x1="{L}" x2="{W - 10}" y1="{sy(should):.1f}" y2="{sy(should):.1f}" stroke="#AE3636" '
                 'stroke-dasharray="6 4" pointer-events="none"/>')
    o.append('</svg>')
    return "".join(o)


DEC_LABEL = {"ดัน": "ขายดี", "จับตา": "ต้องจับตา", "หยุด": "ขายน้อย", "เคลียร์": "ของค้าง"}


def _q(v):
    """ตัวเลขอ่านง่าย: 10 ขึ้นไปไม่มีทศนิยม · น้อยกว่า 10 มีทศนิยม 1 ตำแหน่ง (ตัด .0 ทิ้ง)"""
    v = float(v or 0)
    if abs(v) >= 10:
        return f"{v:,.0f}"
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


WATCH_WHY = {"crash": "ยอดขาย 3 เดือนหลังนี้ตกแรง ทั้งที่มีของขาย",
             "yoy": "ขายดีในกลุ่ม แต่ยอดลดลงจากปีก่อนมากกว่ารุ่นที่คล้ายกัน",
             "mid": "ขายได้ระดับกลาง ยังไม่ดีพอจะดัน และไม่แย่จนต้องหยุด"}


def watch_reason(h):
    """เหตุผลที่อยู่กลุ่มจับตา ตามลำดับเดียวกับ sql/14_health.sql"""
    if h.get("lifecycle") == "ยอดตกแรง" or str(h.get("headline") or "").startswith("3 ด. ล่าสุด ยอดตกแรง"):
        return "crash"
    if int(h.get("stars") or 0) >= 4:
        return "yoy"
    return "mid"


def evidence(h):
    """Boss: บอกว่าอยู่กลุ่มไหน ต้องเห็นหลักฐานของกลุ่มนั้นก่อนอย่างอื่น
    ขายดี/ยอดตก/ขายน้อย = กราฟยอดขาย 12 เดือน · ของค้าง = กราฟของในคลังเทียบยอดขาย
    คืน (html, ใช้กราฟยอดขายไปแล้วหรือไม่)"""
    d = h.get("decision")
    if d not in DEC_LABEL:
        return "", False
    # ใช้ตัวเลขชุดเดียวกับที่ SQL ใช้ตัดสินกลุ่ม (product_health) เพื่อให้การ์ด = หน้ากลุ่ม = เหตุผลที่จัดกลุ่ม
    normal, cover, should = _f(h["normal_qty"]) or 0, _f(h["cover_month"]), _f(h["should_have_month"]) or 0
    stock, rep = _f(h["stock_qty"]) or 0, _f(h["repeat_qty"]) or 0
    recent = _f(h.get("qty3")) or 0
    lead = _f(h.get("lead_time_month")) or 0
    n = int(h["peer_n"] or 0) + 1
    peer = h.get("peer_name") or "หมวดเดียวกัน"
    rank = f'ที่ {int(h["rank_qty"])} จาก {n:,} รุ่น' if h.get("rank_qty") else "–"
    rank_s = f"เทียบกับรุ่นที่คล้ายกัน ({peer}) · ที่ 1 = ขายได้มากที่สุด"
    avg_k, avg_s = "ขายได้เฉลี่ยต่อเดือน", "เฉลี่ย 12 เดือน ไม่นับเดือนที่ขายได้มากหรือน้อยผิดปกติ"
    should_s = f"ควรมีพอขายอย่างน้อย {_q(should)} เดือน" + (f" (สั่งผลิตใช้เวลา {_q(lead)} เดือน + เผื่อ)" if lead else "")
    left = "ของหมดแล้ว" if stock <= 0 else ("–" if cover is None else f"{_q(cover)} เดือน")
    if d == "ดัน":
        short = stock <= 0 or (cover is not None and cover < should)
        tiles = [(avg_k, f"{_q(normal)} ชิ้น", avg_s),
                 ("อันดับยอดขาย", rank, rank_s),
                 ("ของที่มี ขายได้อีก", left, should_s + (" → ของไม่พอ ต้องสั่งเพิ่ม" if short else ""))]
        chart, used = chart12(h), True
    elif d == "จับตา":
        # กลุ่มนี้มี 3 เหตุผล (sql/14_health.sql): ยอดตกแรง · ดาวดีแต่ยอดลดจากปีก่อน · ขายได้ระดับกลาง (3 ดาว)
        why_k = watch_reason(h)
        drop = _f(h.get("drop3_pct")) or 0
        onhand = ("ของที่มี + ของที่สั่งไว้ยังไม่เข้า", f"{stock:,.0f} + {rep:,.0f} ชิ้น", "ถ้ายอดไม่กลับมา ของชุดนี้จะค้าง")
        if why_k == "crash":
            tiles = [("3 เดือนหลังนี้ ขายได้เฉลี่ย", f"{_q(recent)} ชิ้น/เดือน", f"จากเดิมขายได้เฉลี่ย {_q(normal)} ชิ้น/เดือน"),
                     ("ยอดขายลดลง", f"{drop:,.0f}%", "เทียบกับที่สินค้านี้เคยขายได้เอง ทั้งที่มีของขาย"), onhand]
        elif why_k == "yoy":
            t, g = _f(h.get("trend_pct")) or 0, _f(h.get("group_trend_pct"))
            tiles = [("6 เดือนหลังนี้ เทียบช่วงเดียวกันปีก่อน", f"ลดลง {abs(t):,.0f}%" if t < 0 else f"{t:+,.0f}%",
                      "รุ่นที่คล้ายกัน " + ("–" if g is None else f"{g:+,.0f}%") + " → ลดลงมากกว่าตลาด"),
                     (avg_k, f"{_q(normal)} ชิ้น", f"3 เดือนหลังนี้ เฉลี่ย {_q(recent)} ชิ้น/เดือน"), onhand]
        else:
            tiles = [("อันดับยอดขาย", rank, f"อยู่กลางกลุ่มรุ่นที่คล้ายกัน ({peer}) ได้ {int(h.get('stars') or 0)} ดาว"),
                     (avg_k, f"{_q(normal)} ชิ้น", f"3 เดือนหลังนี้ เฉลี่ย {_q(recent)} ชิ้น/เดือน"),
                     ("ของที่มีอยู่ในคลัง", f"{stock:,.0f} ชิ้น", "ขายได้อีก " + left if stock > 0 else left)]
        chart, used = chart12(h), True
    elif d == "หยุด":
        tiles = [("อันดับยอดขาย", rank, rank_s.replace("ที่ 1 = ขายได้มากที่สุด", "อยู่ท้ายกลุ่ม")),
                 (avg_k, f"{_q(normal)} ชิ้น", f"3 เดือนหลังนี้ เฉลี่ย {_q(recent)} ชิ้น/เดือน"),
                 ("ของที่มีอยู่ในคลัง", f"{stock:,.0f} ชิ้น", "ขายหมดใน " + left if stock > 0 and cover is not None else "")]
        chart, used = chart12(h), True
    else:
        val = stock * (_f(h["price"]) or 0)
        times = f" → มีเกินมา {cover / should:,.1f} เท่า" if cover is not None and should else ""
        tiles = [("ของที่มีอยู่ในคลัง", f"{stock:,.0f} ชิ้น", f"คิดเป็นเงินราว ฿{val:,.0f} (ตามราคาป้าย)"),
                 ("ถ้าขายเท่าเดิม ต้องใช้เวลาขายหมด", left, f"ปกติควรมีของแค่ {_q(should)} เดือน{times}"),
                 (avg_k, f"{_q(normal)} ชิ้น", f"3 เดือนหลังนี้ เฉลี่ย {_q(recent)} ชิ้น/เดือน")]
        chart, used = chart_stock12(h), False
    tl = "".join(f'<div class="ev-t"><div class="ev-k">{_e(k)}</div><div class="ev-v">{_e(v)}</div>'
                 f'<div class="ev-s">{_e(s)}</div></div>' for k, v, s in tiles)
    reason = f'<p class="ev-why">{_e(WATCH_WHY[watch_reason(h)])}</p>' if d == "จับตา" else ""
    return (f'<section class="pz-ev ev-{_e(d)}" data-code="card-evidence"><h3>ทำไมสินค้านี้อยู่กลุ่ม “{_e(DEC_LABEL[d])}”</h3>{reason}'
            f'<div class="ev-tiles">{tl}</div><div class="ev-chart">{chart}</div></section>'), used


# ---------------- หน้าต่างทั้งหมด ----------------
def _status_editor(current_status, status_action):
    status_editor = ""
    if status_action:
        from modules.crud import APP_STATUSES
        options = "".join(f'<option value="{_e(s)}">{_e(s.upper())}</option>'
                          for s in APP_STATUSES if s != current_status)
        status_editor = (
            '<details><summary>เปลี่ยนสถานะสินค้า</summary>'
            f'<form {status_action(current_status)}>'
            f'<label>สถานะใหม่ <select name="status" required>'
            f'<option value="" selected disabled>เลือกสถานะ</option>{options}</select></label>'
            '<p class="muted small">คำแนะนำและดาวจะอัปเดตเมื่อคำนวณรอบถัดไป</p>'
            '<button class="peer-open" type="submit">ยืนยันเปลี่ยนสถานะ</button></form></details>'
        )
    return status_editor


def _delete_editor(db, pid, delete_attr):
    """ปุ่มลบสินค้า (Delete) มี 2 ขั้น: กางดูว่าจะลบข้อมูลอะไรบ้าง แล้วกดยืนยัน"""
    if not delete_attr:
        return ""
    from modules.crud import child_counts
    counts = child_counts(db, pid)
    names = {"sales_month": "ยอดขายรายเดือน", "sales_branch_month": "ยอดขายรายสาขา", "stock_month": "สต็อกย้อนหลัง",
             "stock_now": "สต็อกวันนี้", "display_branch": "ตัวโชว์", "repeat_order": "ของที่สั่งไว้ (Repeat)", "promo_price": "ราคาโปร",
             "team_feedback": "ความเห็น", "product_cost": "ต้นทุน", "product_health": "ผลวิเคราะห์",
             "product_action": "งานที่แนะนำ"}
    shown = [f"{names[t]} {n:,} แถว" for t, n in counts.items() if t in names]
    return ('<details class="pz-del"><summary>ลบสินค้านี้</summary>'
            '<p class="small">จะลบสินค้าและข้อมูลที่เกี่ยวข้องทั้งหมด'
            + (f": {_e(' · '.join(shown))}" if shown else " (ยังไม่มีข้อมูลอื่นผูกอยู่)")
            + ' · ระบบสำรองทุกแถวไว้ในไฟล์ก่อนลบ</p>'
            f'<button type="button" class="pz-del-ok" {delete_attr}>ยืนยันลบสินค้า</button></details>')


def _detail_shell(chips, left, right, close_attr):
    action_js = ("var p=this.closest('.pz'),k=this.dataset.editor,open=p.dataset.editor!==k;"
                 "p.dataset.editor=open?k:'';"
                 "p.querySelectorAll('.pz-tool').forEach(b=>b.setAttribute('aria-expanded',String(open&&b.dataset.editor===k)));"
                 "if(open){var panel=p.closest('.ppm-modal-inner')?.querySelector('.pz-editor-'+k);"
                 "if(panel){var input=panel.querySelector('.widget-text input, .widget-combobox input, .widget-toggle-buttons button');if(input){input.focus()}}}")
    actions = (
        f'<button type="button" class="pz-tool" data-editor="promo" aria-expanded="false" '
        f'onclick="{action_js}" aria-label="ราคาโปรโมชัน">'
        '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3h6l8 8-6 6-8-8z"/><circle cx="6.5" cy="6.5" r=".7"/></svg>'
        '<span>ราคาโปรโมชัน</span></button>'
        f'<button type="button" class="pz-tool" data-editor="feedback" aria-expanded="false" '
        f'onclick="{action_js}" aria-label="ความคิดเห็น">'
        '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 4h14v10H9l-4 3v-3H3zM6 7.5h8M6 10.5h6"/></svg>'
        '<span>ความคิดเห็น</span></button>'
    )
    return (f'<div class="pz"><div class="dtop"><div class="dchips">{chips}</div><div class="pz-tools">{actions}'
            f'<button type="button" class="dclose" {close_attr} title="ปิดรายละเอียดสินค้า" aria-label="ปิดรายละเอียดสินค้า">'
            '<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="#D92D20" stroke-width="2.4" '
            'stroke-linecap="round" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15"/></svg></button></div></div>'
            f'<div class="dbody"><div class="dleft">{left}</div><div class="dright">{right}</div></div></div>')


def _pending_details(db, pid, thumb, close_attr, status_action, notice, delete_attr=""):
    item = db.one(
        "SELECT p.product_name, p.status, p.price, c.mch2_name, c.mch1_name, c.mch_name, "
        "COALESCE(sn.stock_qty,0) AS stock, COALESCE(sn.repeat_qty,0) AS inbound "
        "FROM product p JOIN category c ON c.mch_code=p.mch_code "
        "LEFT JOIN stock_now sn ON sn.product_id=p.product_id WHERE p.product_id=?", (pid,)
    )
    if item is None:
        return _detail_shell("", "", f'<p>ไม่พบรหัสสินค้า {_e(pid)}</p>', close_attr)
    category = " › ".join(dict.fromkeys([item["mch2_name"], item["mch1_name"], item["mch_name"]]))
    left = (f'<div class="dimg">{thumb(pid, item["product_name"], 230)}</div>'
            f'<div class="muted small">{_e(pid)}</div><div class="dname">{_e(item["product_name"])}</div>'
            f'<div class="dprice">฿{_n(item["price"])}</div><p>{_e(category)}</p>'
            f'<p>ในคลัง {_n(item["stock"])} ชิ้น · สั่งไว้ยังไม่เข้า {_n(item["inbound"])} ชิ้น</p>'
            + (f'<p role="status">{_e(notice)}</p>' if notice else "")
            + _status_editor(item["status"], status_action) + _delete_editor(db, pid, delete_attr))
    right = ('<div class="ppm-card"><h3>รอคำนวณ</h3><p>บันทึกสินค้าแล้ว ผลวิเคราะห์และดาวจะขึ้นเมื่อคำนวณรอบถัดไป</p></div>'
             '<button type="button" class="pz-t" data-k="repeat" '
             """onclick="this.classList.toggle('on');this.setAttribute('aria-expanded',this.classList.contains('on'));" """
             'aria-expanded="false">ประวัติการสั่งซื้อ</button>')
    chips = f'<span class="dchip">{_e(item["status"])}</span>'
    return _detail_shell(chips, left, right, close_attr)


def detail_html(db, pid, thumb, pill, act_text, close_attr="", real=False, sap="", status_action=None, notice="",
                delete_attr=""):
    h = load(db, pid)
    if not h:
        return _pending_details(db, pid, thumb, close_attr, status_action, notice, delete_attr)
    peers = peer_rankings(db, h)
    cards = [card_compare(h), card_yoy(h), card_real_sales(h), card_stuck(h), card_price(h), card_reorder(h), card_keep(h)]
    if h.get("margin_pct") is not None:
        cards.insert(1, card_margin(h, sum(r["margin_rank"] is not None for r in peers)))
    from modules import dcf_calc
    d = dcf_calc.get(db, pid)
    if d:
        cards.append(card_dcf(h, d))
    # เรื่องเล่า 3 บรรทัดบนสุด ใช้คำตอบของการ์ดชุดเดียวกัน
    cc = {c[0]: c for c in cards}
    story = (f"{cc['เทียบกับสินค้ากลุ่มเดียวกัน'][3]} · ของค้างจริงไหม: {cc['ของค้างจริงไหม'][1]} · "
             f"ลดราคาช่วยไหม: {cc['ราคามีผลกับยอดไหม'][1]}" + (f" · {cc['กำไรเป็นยังไง'][1]}" if "กำไรเป็นยังไง" in cc else ""))
    # แท็บภาพรวมเหลือ 3 การ์ดที่ตอบคำถามจริง · เช็กลิสต์ "ควรขายต่อไหม" ย้ายไปแท็บที่มาของดาว
    stock_extra = [cc["ต้องสั่งเพิ่มเมื่อไหร่"]] + ([cc["Class · Demand · สต็อก"]] if "Class · Demand · สต็อก" in cc else [])
    worth = ([cc["กำไรเป็นยังไง"], cc["ราคามีผลกับยอดไหม"]] if "กำไรเป็นยังไง" in cc else [cc["ราคามีผลกับยอดไหม"]])
    cards3 = [merge_cards("ขายดีแค่ไหน", cc["เทียบกับสินค้ากลุ่มเดียวกัน"], [cc["ขายได้จริงเดือนละเท่าไหร่"], cc["ปีนี้เทียบปีก่อน"]]),
              merge_cards("ของพอไหม", cc["ของค้างจริงไหม"], stock_extra),
              merge_cards("คุ้มไหม", worth[0], worth[1:])]
    acts = "".join(f'<div class="dact"><span class="no">{_e(a["priority_no"])}</span><div><div class="muted small">{_e(TEAM_LABELS.get(a["team"], a["team"]))}</div>'
                   f'<div>{_e(act_text(a))}</div></div></div>' for a in h["acts"]) or ""
    normal, cover = _f(h["normal_qty"]) or 0, _f(h["cover_month"])
    sumline = (f"ขายได้เฉลี่ย {_q(normal)} ชิ้น/เดือน · " +
               ("สั่งผลิตตามออเดอร์" if h["status"] == "ORDER" and (_f(h["stock_qty"]) or 0) <= 0 else
                "ไม่มียอดขาย" if cover is None else "ของหมดแล้ว" if (_f(h["stock_qty"]) or 0) <= 0 else f"ของที่มีขายได้อีก {_q(cover)} เดือน"))
    grade = h["blf_class"]                              # Class ที่ระบบคำนวณเอง
    sheet_grade = h.get("blf_class_sheet") or grade     # ค่าเดิมจากชีตบริษัท
    CLASS_TH = {"N": "N · สินค้าใหม่", "D": "D · ไม่มียอดขาย",
                "X": "X · ไม่มีคลาส (JYSK / สั่งผลิตตามออเดอร์)"}
    grade_display = CLASS_TH.get(grade, grade) + " (คำนวณจากยอดขาย)"
    sheet_note = "" if sheet_grade == grade else f"ชีตบริษัท: {sheet_grade}"
    status_editor = _status_editor(h["status"], status_action)
    info = [("รหัส", h["product_id"] + (f" · SAP {sap}" if sap else "")), ("หมวด", f'{h["mch2_name"]} · {h["mch1_name"]}'),
            ("กลุ่มที่ใช้เทียบ", h["peer_name"]), ("สถานะ", h["status"]), ("Class", grade_display)] + (
               [("Class ในชีตบริษัท", sheet_grade)] if sheet_note else []) + [
            ("เวลาสั่งผลิต", f'{_n(h["lead_time_month"])} เดือน'), ("วางขายมา", f'{_n(h["age_month"])} เดือน')]
    now = h["now"]
    left = (f'<div class="dimg">{thumb(h["product_id"], h["product_name"], 230)}</div>'
            f'<div class="muted small">{_e(h["product_id"])}{(" · SAP " + _e(sap)) if sap else ""}</div>'
            f'<div class="dname">{_e(h["product_name"])}</div><div class="dprice">฿{_n(h["price"])}</div>'
            f'<div class="muted small">ราคาป้าย รวม VAT</div><div class="dinfo" data-code="card-info"><h4>ข้อมูลสินค้า</h4>'
            + "".join(f'<div class="row"><span>{_e(k)}</span><b>{_e(v)}</b></div>' for k, v in info)
            + (f'<p role="status">{_e(notice)}</p>' if notice else "")
            + status_editor + _delete_editor(db, pid, delete_attr)
            + f'</div><div class="dinfo" data-code="card-stock"><h4>ของในคลัง ณ {_e(now.get("updated_at") or "-")}</h4>'
            f'<div class="row"><span>ในคลัง</span><b>{_n(h["stock_qty"])} ชิ้น</b></div>'
            f'<div class="row"><span>ตัวโชว์</span><b>{_n(now.get("display_qty"))} ชิ้น</b></div>'
            f'<div class="row"><span>สั่งไว้ ยังไม่เข้า</span><b>{_n(h["repeat_qty"])} ชิ้น</b></div></div>')
    tabs = [("ov", "▤ ภาพรวม"), ("star", "☆ ที่มาของดาว"), ("br", "🏬 สาขา"), ("life", "〽️ วงจรสินค้า"),
            ("repeat", "ประวัติการสั่งซื้อ")]
    tab_js = ("var d=this.closest('.pz');d.querySelectorAll('.pz-t').forEach(function(b){b.classList.remove('on')});"
              "this.classList.add('on');d.querySelectorAll('.pz-p').forEach(function(p){p.style.display='none'});"
              "d.querySelector('.pz-p-'+this.dataset.k).style.display='block';")
    tabbar = "".join(f'<button class="pz-t {"on" if k == "ov" else ""}" data-k="{k}" onclick="{tab_js}">{t}</button>' for k, t in tabs)
    ev_html, ev_used_sales = evidence(h)
    ov = (f'<div class="qgrid q3" data-code="card-cards">{"".join(_card(c) for c in cards3)}</div>'
          + ("" if ev_used_sales else f'<div class="ppm-card">{chart12(h)}</div>'))
    keep_html = f'<div class="qgrid q-keep">{_card(cc["ควรขายต่อไหม"])}</div>'
    panes = (f'<div class="pz-p pz-p-ov">{ov}</div><div class="pz-p pz-p-star" data-code="card-stars" style="display:none">{keep_html}{tab_stars(h, peers)}</div>'
             f'<div class="pz-p pz-p-br" data-code="card-branch" style="display:none">{tab_branch(h)}</div>'
             f'<div class="pz-p pz-p-life" data-code="card-life" style="display:none">{tab_life(h)}</div>'
             '<div class="pz-p pz-p-repeat" style="display:none"></div>')
    chips = (f'{pill(h["decision"])}<span class="dchip">{_e(h["status"])}</span>'
             f'<span class="dchip dark" title="Class คำนวณจากยอดขายตามกติกา DC Forecast">CLASS {_e(grade)}</span>'
             + (f'<span class="dchip" title="ค่าเดิมในชีตบริษัท ต่างจากที่คำนวณได้ ควรทบทวนของเผื่อ">{_e(sheet_note)}</span>'
                if sheet_note else "") +
             f'<span class="dchip">{_e(h["mch1_name"])}</span>'
             + ('<span class="dchip" style="color:#AE3636;border-color:#E8C4C4">⚠️ ข้อมูลจริง</span>' if real else ""))
    right = (f'<section class="pz-v" data-code="card-verdict"><div class="stars big">{_stars(h["stars"])}</div><div><div class="dverdict">{_e(headline_text(h["headline"]))}</div>'
             f'<div class="dsum">{_e(sumline)}</div><div class="muted small">{_e(story)}</div></div></section>'
             f'{ev_html}<div class="dacts" data-code="card-actions">{acts}</div><div class="pz-tabs">{tabbar}<span class="muted small" style="margin-left:auto">'
             f'ข้อมูลถึง {_mon(h["m"])}</span></div>{panes}')
    return _detail_shell(chips, left, right, close_attr)


CSS = """
<style>
.pz{font-family:'Sukhumvit Set','SukhumvitSet',Anuphan,Tahoma,sans-serif;color:#2E2622;font-size:14px;background:#FFFDF9}
.pz .small{font-size:12px}.pz .muted{color:#9A8F84}
.pz .dtop{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid #E6DDD1;position:sticky;top:0;background:#FFFDF9;z-index:3}
.pz .dchips{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.pz .dtop{gap:8px;flex-wrap:wrap}
.pz .pz-tools{margin-left:auto;display:flex;gap:6px;align-items:center}
.pz .pz-tool{display:inline-flex;gap:6px;align-items:center;padding:6px 8px;border:1px solid var(--pearl-line);
 background:var(--pearl-card);color:var(--pearl-ink);border-radius:8px;cursor:pointer;font:inherit;white-space:nowrap}
.pz .pz-tool[aria-expanded="true"]{background:var(--pearl-inset);border-color:currentColor}
.pz .pz-tool svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.pz[data-editor="promo"] .dbody,.pz[data-editor="feedback"] .dbody{display:none}
.pz .dchip{border:1px solid #E6DDD1;border-radius:999px;padding:3px 10px;font-size:12.5px}
.pz .dchip.dark{background:#3B302A;color:#FFFDF9;border-color:#3B302A}
.pz .dclose{width:36px;height:36px;display:inline-grid;place-items:center;flex:none;border-radius:10px;border:1px solid #E6DDD1;background:#FFFDF9;cursor:pointer}
.pz .dclose:hover{background:#3B302A;color:#FFFDF9}
.pz .pz-life-chart{overflow-x:auto}
.pz .pz-life-chart text{fill:currentColor;font-size:10.5px}
.pz .peer-dialog{width:min(860px,90vw);max-height:80vh;padding:20px;border:1px solid var(--pearl-line,#e6ddd1);
 border-radius:16px;color:var(--pearl-ink,#2e2622);background:color-mix(in srgb,var(--pearl-panel,#fffdf9) 94%,transparent);
 box-shadow:0 18px 64px #21150933;backdrop-filter:blur(16px)}
.pz .peer-dialog::backdrop{background:#21150959}
.pz .peer-title{display:flex;gap:12px;justify-content:space-between;align-items:center}
.pz .peer-title h3{margin:0}
.pz .peer-title button,.pz .peer-open{cursor:pointer;padding:6px 12px;border-radius:7px;border:1px solid var(--pearl-line,#e6ddd1);
 background:var(--pearl-inset,#f7f2e9);color:var(--pearl-ink,#2e2622)}
.pz .peer-link{cursor:pointer;padding:0;border:0;background:transparent;color:inherit;font:inherit;text-align:left;
 text-decoration:underline;text-underline-offset:3px}
.pz .peer-scroll{max-height:52vh;overflow:auto}
.pz .peer-scroll .peer-current td{background:var(--pearl-inset,#f7f2e9) !important;font-weight:600}
.pz .dbody{display:grid;grid-template-columns:270px 1fr;gap:16px;padding:16px;background:#F4EEE6}
.pz .dleft{display:flex;flex-direction:column;gap:0;background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:14px;align-self:start}
.pz .dimg{display:flex;justify-content:center;margin-bottom:10px}
.pz .dname{font-size:16px;font-weight:600;line-height:1.35;margin:2px 0 6px}
.pz .dprice{font-size:22px;font-weight:700}
.pz .dinfo{margin-top:12px;border-top:1px solid #E6DDD1;padding-top:8px}
.pz .dinfo h4{font-size:13.5px;margin:4px 0 6px}
.pz .dinfo .row{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px dashed #EDE5DA;font-size:13px}
.pz .dinfo .row span{color:#9A8F84}.pz .dinfo .row b{font-weight:500;text-align:right}
.pz .dinfo form{margin:8px 0 0}
.pz .dinfo form label{display:block}
.pz .dinfo form select{display:block;width:100%;margin-top:4px;padding:5px 8px;
  background:var(--pearl-card,#FFFDF9);color:var(--pearl-ink,#2E2622);
  border:1px solid var(--pearl-line,#E6DDD1);border-radius:6px;font:inherit}
.pz .dright{min-width:0}
.pz .pz-v{display:flex;gap:14px;align-items:center;background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:12px 16px;margin-bottom:10px}
.pz .stars{color:#C99A2E;letter-spacing:1px}.pz .stars .off{color:inherit}.pz .stars.big{font-size:20px}
.pz .dverdict{font-size:17px;font-weight:600}.pz .dsum{font-size:13.5px;color:#5E544C;margin:2px 0}
.pz .dacts{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:10px}
.pz .dact{display:flex;gap:10px;background:#FFFDF9;border:1px solid #E6DDD1;border-radius:14px;padding:10px 12px;font-size:13.5px}
.pz .dact .no{width:24px;height:24px;border-radius:50%;background:#3B302A;color:#FFFDF9;display:flex;align-items:center;justify-content:center;font-size:12px;flex:none}
.pz .pz-tabs{display:flex;gap:4px;align-items:center;border-bottom:1px solid #E6DDD1;margin:4px 0 12px}
.pz .pz-t{border:0;background:transparent;padding:8px 12px;font-family:inherit;font-size:14px;color:#5E544C;cursor:pointer;border-bottom:2px solid transparent}
.pz .pz-t.on{color:#3B302A;font-weight:600;border-bottom-color:#3B302A}
.pz .qgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;margin-bottom:10px}
.pz .qc{background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:12px 14px;display:flex;flex-direction:column;gap:4px}
.pz .qq{font-size:12.5px;color:#9A8F84}
.pz .qa{font-size:18px;font-weight:700}.pz .qa.ok{color:#5B6B3A}.pz .qa.bad{color:#A44A3A}.pz .qa.wait{color:#B7791F}
.pz .qs{font-size:13px;color:#2E2622}
.pz .qv{margin:6px 0 2px}
.pz .qw{font-size:11.5px;color:#9A8F84;line-height:1.45;border-top:1px dashed #EDE5DA;padding-top:6px;margin-top:auto}
.pz .qgrid.q3{grid-template-columns:repeat(3,minmax(0,1fr))}
@media (max-width:980px){.pz .qgrid.q3{grid-template-columns:1fr}}
.pz .qgrid.q-keep{grid-template-columns:minmax(0,1fr)}
.pz .qhelp summary{cursor:pointer;list-style:none;font-weight:600;color:#8A8785}
.pz .qhelp summary::-webkit-details-marker{display:none}
.pz .qhelp[open] summary{margin-bottom:4px}
.pz .qx{border-top:1px solid #EDE5DA;margin-top:10px;padding-top:8px}
.pz .qxh{font-size:12.5px;color:#9A8F84}.pz .qxh b{font-size:14px;color:#2E2622;margin-left:4px}
.pz .qxh b.ok{color:#5B6B3A}.pz .qxh b.bad{color:#A44A3A}.pz .qxh b.wait{color:#B7791F}
.pz .qxs{font-size:12.5px;color:#2E2622;margin:2px 0 4px}
.pz .rk{display:grid;grid-template-columns:104px 1fr 70px;gap:8px;align-items:center;font-size:12.5px;margin:4px 0}
.pz .rk b{text-align:right;font-weight:600}
.pz .bar{display:block;position:relative;height:8px;background:#EDE5DA;border-radius:99px}
.pz .bar .fill{position:absolute;left:0;top:0;bottom:0;background:#C9C5BF;border-radius:99px}
.pz .bar .fill.dark{background:#3B302A}.pz .bar .fill.neg{background:#A44A3A}.pz .bar .fill.ok{background:#5B6B3A}
.pz .bar .fill.bad{background:#A44A3A}.pz .bar .fill.wait{background:#B7791F}
.pz .bar .mid{position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#9A8F84}
.pz .bar.zero:after{content:'';position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#9A8F84}
.pz .bar .dot{position:absolute;top:50%;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:#3B302A;border:2px solid #FFFDF9;box-shadow:0 0 0 1px #3B302A}
.pz .bar .mark{position:absolute;top:-4px;bottom:-4px;width:2px;background:#3B302A}
.pz .ck{font-size:13px;padding:2px 0}.pz .ck.y{color:#5B6B3A}.pz .ck.n{color:#A44A3A}
.pz .ppm-card{background:#FFFDF9;border:1px solid #E6DDD1;border-radius:16px;padding:14px 16px;margin-bottom:10px}
.pz .ppm-card h3{font-size:15px;margin:0 0 8px}
.pz .tabgrid{display:grid;grid-template-columns:1fr 1.3fr;gap:10px}
.pz .bigstar{font-size:22px;margin:4px 0}.pz .bigstar .stars{font-size:22px}
.pz .sp{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px dashed #EDE5DA}
.pz .sp .w{font-weight:600;color:#5E544C}
.pz .note{margin-top:10px;background:#F4EEE6;border-radius:10px;padding:8px 10px;font-size:12.5px;color:#5E544C}
.pz-fb{background:#FFFDF9;border-top:1px solid #E6DDD1;padding:14px 16px}
/* หลักฐานของกลุ่ม (อยู่ใต้คำตัดสินทันที) */
.pz .pz-ev{background:#FFFDF9;border:1px solid #E6DDD1;border-left:4px solid var(--ev,#3B302A);border-radius:16px;padding:12px 16px;margin-bottom:10px}
.pz .pz-ev h3{font-size:15px;margin:0 0 8px}
.pz .pz-ev .ev-why{margin:-4px 0 8px;font-size:13px;font-weight:600}
.pz .ev-ดัน{--ev:#16A34A}.pz .ev-จับตา{--ev:#F59E0B}.pz .ev-หยุด{--ev:#EF4444}.pz .ev-เคลียร์{--ev:#0EA5E9}
.pz .ev-tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:8px}
.pz .ev-t{background:#F7F2EA;border-radius:12px;padding:8px 12px}
.pz .ev-k{font-size:12px;color:#9A8F84}.pz .ev-v{font-size:18px;font-weight:700}.pz .ev-s{font-size:12px;color:#5E544C}
@media (max-width:980px){.pz .ev-tiles{grid-template-columns:1fr}}
</style>
"""


# ================= CRUD : ความเห็นทีมต่อคำแนะนำ (ตาราง team_feedback) =================
def ensure_feedback_table(db):
    """สร้างตาราง team_feedback ถ้ายังไม่มี (FK ผูกกับ product)"""
    if db.engine == "sqlite":
        db.execute("""CREATE TABLE IF NOT EXISTS team_feedback (
            feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id VARCHAR(20) NOT NULL, as_of_month_no INT NOT NULL,
            decision_shown VARCHAR(20) NOT NULL, agree INT NOT NULL,
            suggest_decision VARCHAR(20), team VARCHAR(30) NOT NULL, reason VARCHAR(500),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME,
            FOREIGN KEY (product_id) REFERENCES product(product_id))""")
    else:
        db.execute("""CREATE TABLE IF NOT EXISTS team_feedback (
            feedback_id INT AUTO_INCREMENT PRIMARY KEY,
            product_id VARCHAR(20) NOT NULL, as_of_month_no INT NOT NULL,
            decision_shown VARCHAR(20) NOT NULL, agree TINYINT NOT NULL,
            suggest_decision VARCHAR(20) NULL, team VARCHAR(30) NOT NULL, reason VARCHAR(500) NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NULL,
            CONSTRAINT fk_feedback_product FOREIGN KEY (product_id) REFERENCES product(product_id))""")


def fb_create(db, pid, agree, suggest, team, reason):
    """C: บันทึกความเห็นใหม่ (เก็บคำแนะนำที่เห็นตอนนั้นไว้ด้วย)"""
    h = db.one("SELECT as_of_month_no, decision FROM product_health WHERE product_id = ? "
               "AND as_of_month_no = (SELECT MAX(as_of_month_no) FROM product_health)", (pid,))
    m, dec = (h["as_of_month_no"], h["decision"]) if h else (0, "-")
    return db.execute("INSERT INTO team_feedback (product_id, as_of_month_no, decision_shown, agree, suggest_decision, team, reason) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (pid, m, dec, 1 if agree else 0, suggest or None, team, reason or None))


def fb_list(db, pid=None, agree=None, team=None):
    """R: อ่านความเห็น กรองตามสินค้า / เห็นด้วยไหม / ทีม"""
    where, args = [], []
    if pid:
        where.append("f.product_id = ?")
        args.append(pid)
    if agree is not None:
        where.append("f.agree = ?")
        args.append(1 if agree else 0)
    if team:
        where.append("f.team = ?")
        args.append(team)
    return db.query("SELECT f.*, p.product_name FROM team_feedback f JOIN product p ON p.product_id = f.product_id"
                    + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY f.feedback_id DESC", tuple(args))


def fb_update(db, fid, agree, suggest, team, reason):
    """U: แก้ความเห็น"""
    return db.execute("UPDATE team_feedback SET agree = ?, suggest_decision = ?, team = ?, reason = ?, "
                      "updated_at = CURRENT_TIMESTAMP WHERE feedback_id = ?",
                      (1 if agree else 0, suggest or None, team, reason or None, fid))


def fb_delete(db, fid):
    """D: ลบความเห็น"""
    return db.execute("DELETE FROM team_feedback WHERE feedback_id = ?", (fid,))


FB_SQL = """-- C : ส่งความเห็น
INSERT INTO team_feedback (product_id, as_of_month_no, decision_shown, agree, suggest_decision, team, reason)
VALUES (?, ?, ?, ?, ?, ?, ?);
-- R : ดูความเห็น (JOIN กับ product เพื่อเอาชื่อสินค้า)
SELECT f.*, p.product_name FROM team_feedback f JOIN product p ON p.product_id = f.product_id
WHERE f.agree = ? AND f.team = ? ORDER BY f.feedback_id DESC;
-- U : แก้ความเห็น
UPDATE team_feedback SET agree = ?, suggest_decision = ?, team = ?, reason = ?, updated_at = CURRENT_TIMESTAMP
WHERE feedback_id = ?;
-- D : ลบความเห็น
DELETE FROM team_feedback WHERE feedback_id = ?;
-- สรุป : คำแนะนำไหนที่ทีมไม่เห็นด้วยบ่อย (ใช้ปรับเกณฑ์)
SELECT decision_shown, COUNT(*) AS n, SUM(CASE WHEN agree = 0 THEN 1 ELSE 0 END) AS disagree
FROM team_feedback GROUP BY decision_shown;"""
