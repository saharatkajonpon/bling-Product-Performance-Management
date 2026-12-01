"""ประเมินล็อตทดลองก่อนรับสินค้าใหม่ด้วยประวัติสินค้าใกล้เคียง."""
import math
import re
from statistics import median

from modules.settings import CFG


HISTORY_MONTHS = 6
MIN_OBSERVED_MONTHS = 3
MIN_PEERS = 5
PRICE_BAND = 0.30
SIZE_BAND = 0.20
_SIZE_PATTERN = re.compile(
    r'(?<![\d.])(\d{1,4}(?:\.\d+)?)\s*[x×]\s*(\d{1,4}(?:\.\d+)?)\s*[x×]\s*'
    r'(\d{1,4}(?:\.\d+)?)(?![\d.])\s*(mm|cm|มม\.?|ซม\.?)?', re.IGNORECASE,
)

PEER_SQL = """
SELECT p.product_id, p.product_name, p.price,
       COUNT(*) AS months_seen,
       AVG(CASE WHEN COALESCE(s.qty, 0) > COALESCE(s.project_qty, 0)
                THEN s.qty - s.project_qty ELSE 0 END) AS qty_month
FROM product p
JOIN stock_month st ON st.product_id = p.product_id
LEFT JOIN sales_month s ON s.product_id = st.product_id AND s.month_no = st.month_no
WHERE p.mch_code = ? AND p.price BETWEEN ? AND ?
  AND st.month_no BETWEEN ? AND ? AND st.month_no >= p.first_in_month_no
  AND st.stock_begin > 0
  AND INSTR(LOWER(p.product_name), LOWER(?)) > 0
GROUP BY p.product_id, p.product_name, p.price
HAVING COUNT(*) >= ?
ORDER BY qty_month, p.product_id
"""


# เกณฑ์ PPM ของหมวด (ปรับได้ที่นี่ · แสดงใน "ดูวิธีคิด")
TARGET_BAND = 3.0      # เป้าสต็อกสูงสุดของรุ่นที่ขายอยู่ = เวลาสั่งผลิต + ของเผื่อ + 3 เดือน (ระดับเดียวกับสูตรสั่งเพิ่มใน 15_actions.sql)
BACKLOG_WARN = 3.0     # ของเก่าที่ต้องระบาย (เลิกขาย/Clearance/ของค้าง) เกิน 3 เดือนของยอดหมวด = ระบายก่อน
BACKLOG_STOP = 6.0     # เกิน 6 เดือน = หมวดแน่น ยังไม่ควรรับรุ่นใหม่
OLD_STATUSES = ("Discontinued", "Clearance")

PORTFOLIO_SQL = """
SELECT p.product_id, p.product_name, p.status, h.normal_qty, h.decision, h.cover_month, h.should_have_month,
       COALESCE(sn.stock_qty, h.stock_qty, 0) AS stock,
       COALESCE(sn.repeat_qty, h.repeat_qty, 0) AS inbound
FROM category selected
JOIN category c ON c.mch2_name = selected.mch2_name AND c.mch1_name = selected.mch1_name
JOIN product p ON p.mch_code = c.mch_code
LEFT JOIN product_health h ON h.product_id = p.product_id AND h.as_of_month_no = ?
LEFT JOIN stock_now sn ON sn.product_id = p.product_id
WHERE selected.mch_code = ? AND p.status IN ('ACTIVE', 'Discontinued', 'Clearance')
ORDER BY p.product_id
"""


def portfolio(db, category, horizon):
    group = db.one("SELECT mch2_name, mch1_name FROM category WHERE mch_code = ?", (category,))
    if group is None:
        raise ValueError("ไม่พบหมวดสินค้า กรุณาเลือกหมวดใหม่")
    month = db.one("SELECT MAX(as_of_month_no) AS m FROM product_health")["m"]
    rows = db.query(PORTFOLIO_SQL, (month, category))
    stuck_months = float(CFG.get("STUCK_MONTH", 12))
    # แยก 2 ก้อนตามหลัก PPM: (1) รุ่นที่ขายอยู่ = แข่งยอดกับรุ่นใหม่ (2) ของเก่าที่ต้องระบาย = ภาระที่ต้องเคลียร์ก่อน
    is_old = lambda r: r["status"] in OLD_STATUSES or r["decision"] in ("เคลียร์", "เลิกขายแล้ว")  # noqa: E731
    selling = [r for r in rows if r["status"] == "ACTIVE" and r["decision"] is not None and r["decision"] != "เลิกขายแล้ว"]
    rate = sum(max(0.0, float(r["normal_qty"] or 0)) for r in selling)          # ยอดขายปกติรวมของหมวด / เดือน
    live = [r for r in selling if not is_old(r)]
    live_supply = sum(max(0, r["stock"]) + max(0, r["inbound"]) for r in live)  # ของในคลัง + รอเข้า ของรุ่นที่ขายดีอยู่
    old = [r for r in rows if r["stock"] > 0 and is_old(r)]
    backlog_units = sum(r["stock"] for r in old)
    stock = sum(max(0, r["stock"]) for r in rows)
    inbound = sum(max(0, r["inbound"]) for r in rows)
    unmeasured = sum(r["decision"] is None and (r["stock"] > 0 or r["inbound"] > 0) for r in rows)
    targets = sorted(float(r["should_have_month"]) for r in live if r["should_have_month"] is not None)
    target = median(targets) if targets else 3.0                   # เป้าสต็อก = เวลาสั่งผลิต + ของเผื่อ (ค่ากลางของหมวด)
    healthy_max = target + TARGET_BAND
    cover = live_supply / rate if rate else None
    backlog_months = backlog_units / rate if rate else None
    headroom = max(0, math.floor(rate * healthy_max - live_supply + 1e-9)) if rate else None
    # รายการให้คลิกดู: ของเก่าที่ต้องระบาย + รุ่นที่ขายอยู่แต่ของพอขายเกิน 12 เดือน
    stuck = sorted(old + [r for r in live if r["stock"] > 0 and r["cover_month"] is not None and r["cover_month"] > stuck_months],
                   key=lambda r: (-r["stock"], r["product_id"]))
    stuck_units = sum(r["stock"] for r in stuck)
    if not selling or rate <= 0:
        level = "red" if stock + inbound > 0 else "none"
        risk = "หมวดนี้แทบไม่มียอดขายจากรุ่นที่ยังขายอยู่" if level == "red" else None
    elif cover > stuck_months or backlog_months > BACKLOG_STOP:
        level = "red"
        risk = (f"หมวดแน่น: รุ่นที่ขายอยู่มีของพอขาย {cover:,.1f} เดือน" if cover > stuck_months
                else f"หมวดแน่น: ของเก่าที่ต้องระบาย {backlog_units:,} ชิ้น = {backlog_months:,.1f} เดือนของยอดหมวด")
    elif cover > healthy_max or backlog_months > BACKLOG_WARN:
        level = "orange"
        risk = (f"ของรุ่นที่ขายอยู่เกินเป้า ({cover:,.1f} เดือน · เป้าไม่เกิน {healthy_max:,.1f} เดือน)" if cover > healthy_max
                else f"มีของเก่าต้องระบาย {backlog_units:,} ชิ้น = {backlog_months:,.1f} เดือนของยอดหมวด")
    else:
        level = "green"
        risk = None
    return dict(group=" › ".join(dict.fromkeys(group.values())), month=month, stock=stock, inbound=inbound,
                rate=rate, cover=cover, stuck=stuck, stuck_units=stuck_units, headroom=headroom, risk=risk,
                unmeasured=unmeasured, level=level, target=target, healthy_max=healthy_max,
                backlog_units=backlog_units, backlog_months=backlog_months, live_supply=live_supply,
                n_selling=len(selling), n_old=len(old))


def dimensions_from_name(name):
    """อ่าน กว้าง × ลึก × สูง เมื่อชื่อมีตัวเลขครบสามมิติ."""
    match = _SIZE_PATTERN.search(name or "")
    if not match:
        return None
    unit = (match[4] or "").casefold()
    factor = 0.1 if unit in ("mm", "มม", "มม.") else 1.0
    values = tuple(float(match[i]) * factor for i in (1, 2, 3))
    return values if all(1 <= v <= 600 for v in values) else None


def assess(db, category, list_price, quantity, horizon, keyword="", unit_cost=0, expected_net_price=0, size=None):
    """คืนผลเปรียบเทียบสำหรับวางแผน โดยอ่านข้อมูลอย่างเดียว."""
    if not category:
        raise ValueError("เลือกหมวดสินค้าก่อนประเมิน")
    if not math.isfinite(list_price) or list_price <= 0:
        raise ValueError("กรอกราคาป้ายสินค้าให้มากกว่า 0")
    if quantity <= 0 or horizon not in (3, 6):
        raise ValueError("ระบุจำนวนเสนอขายอย่างน้อย 1 ชิ้นและเลือกช่วง 3 หรือ 6 เดือน")
    if (not all(math.isfinite(v) and v >= 0 for v in (unit_cost, expected_net_price))
            or bool(unit_cost) != bool(expected_net_price)):
        raise ValueError("หากจะประเมินส่วนต่าง ให้กรอกต้นทุนและราคาขายสุทธิทั้งสองช่อง")

    context = portfolio(db, category, horizon)
    as_of = db.one("SELECT MAX(month_no) AS m FROM sales_month")["m"]
    start = as_of - HISTORY_MONTHS + 1 if as_of is not None else None
    peers = [] if start is None else db.query(PEER_SQL, (
        category, list_price * (1 - PRICE_BAND), list_price * (1 + PRICE_BAND),
        start, as_of, keyword.strip(), MIN_OBSERVED_MONTHS,
    ))
    pool_size = len(peers)
    if size:
        peers = [
            row for row in peers
            if (candidate := dimensions_from_name(row["product_name"]))
            and all(abs(value - target) <= target * SIZE_BAND for value, target in zip(candidate, size))
        ]
    gross_margin = ((expected_net_price - unit_cost) / expected_net_price) if expected_net_price else None
    result = {"start": start, "as_of": as_of, "peers": peers, "gross_margin": gross_margin,
              "investment": unit_cost * quantity if unit_cost else None,
              "median": None, "low": None, "trial_qty": None, "months_at_low": None}
    if len(peers) >= MIN_PEERS:
        rates = [float(row["qty_month"]) for row in peers]
        low = rates[math.ceil(len(rates) / 4) - 1]
        result.update(
            median=median(rates), low=low, trial_qty=math.floor(low * horizon + 1e-9),
            months_at_low=quantity / low if low > 0 else None,
        )
    peer_limit = result["trial_qty"]
    level = context["level"]
    # เขียว: ล็อตไม่เกินที่รุ่นเทียบขายได้ และไม่ดันสต็อกหมวดเกินเป้า · ส้ม: รับได้เฉพาะแทนรุ่นเก่า (ใช้ยอดรุ่นเทียบอย่างเดียว)
    if level == "green" and peer_limit is not None and context["headroom"] is not None:
        result["trial_qty"] = min(peer_limit, max(context["headroom"], 0))
    if gross_margin is not None and gross_margin <= 0:
        verdict, level = "ทบทวนราคาหรือต้นทุนก่อนรับ", "red"
    elif level == "red":
        verdict = "ยังไม่ควรรับตอนนี้ · หมวดนี้แน่นหรือระบายช้า"
    elif level == "none":
        verdict = "ข้อมูลสถานการณ์หมวดยังไม่พอ"
    elif peer_limit is None:
        verdict, level = "ข้อมูลรุ่นเทียบยังไม่พอ · ดูสถานการณ์หมวดประกอบ", "none"
    elif result["trial_qty"] == 0 and peer_limit:
        verdict, level = "ชะลอการรับ · พื้นที่ตามเป้าของหมวดยังไม่พอสำหรับ 1 ชิ้น", "orange"
    elif result["trial_qty"] == 0:
        verdict, level = "ยังไม่แนะนำ · รุ่นที่คล้ายกันแทบขายไม่ได้", "red"
    elif level == "orange":
        verdict = "รับได้เฉพาะแทนรุ่นเก่า · ระบายของค้างในหมวดก่อน"
    elif quantity > result["trial_qty"]:
        verdict, level = "รับได้ แต่ควรต่อรองลดล็อต", "yellow"
    else:
        verdict = "รับได้ · หมวดยังมีที่ว่าง จำนวนอยู่ในช่วงปลอดภัย"
    return dict(result, verdict=verdict, level=level, portfolio=context, peer_limit=peer_limit, size=size, size_pool=pool_size)
