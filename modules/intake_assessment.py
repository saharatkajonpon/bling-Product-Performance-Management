"""ประเมินล็อตทดลองก่อนรับสินค้าใหม่ด้วยประวัติสินค้าใกล้เคียง."""
import math
from statistics import median


HISTORY_MONTHS = 6
MIN_OBSERVED_MONTHS = 3
MIN_PEERS = 5
PRICE_BAND = 0.30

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


def assess(db, category, list_price, quantity, horizon, keyword="", unit_cost=0, expected_net_price=0):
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

    as_of = db.one("SELECT MAX(month_no) AS m FROM sales_month")["m"]
    start = as_of - HISTORY_MONTHS + 1 if as_of is not None else None
    peers = [] if start is None else db.query(PEER_SQL, (
        category, list_price * (1 - PRICE_BAND), list_price * (1 + PRICE_BAND),
        start, as_of, keyword.strip(), MIN_OBSERVED_MONTHS,
    ))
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
    if gross_margin is not None and gross_margin <= 0:
        verdict = "ทบทวนราคาหรือต้นทุนก่อนรับ"
    elif result["trial_qty"] is None:
        verdict = "ข้อมูลรุ่นเทียบยังไม่พอ"
    elif result["trial_qty"] == 0:
        verdict = "ยังไม่แนะนำให้รับเข้าสต็อกตามยอดเทียบ"
    elif quantity > result["trial_qty"]:
        verdict = "ลองต่อรองให้รับล็อตเล็กลง"
    else:
        verdict = "จำนวนอยู่ในช่วงที่พอทดลองได้"
    return dict(result, verdict=verdict)
