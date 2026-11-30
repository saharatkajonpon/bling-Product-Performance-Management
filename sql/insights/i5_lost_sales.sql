-- =====================================================================
-- Insight 5: ยอดที่เสียไปเพราะของขาด · 12 ด. ล่าสุด
-- เดือนของขาด = ต้นเดือนไม่มีของ และเดือนนั้นขายไม่ได้เลย
-- ยอดที่เสีย (ประมาณ) = เดือนของขาด × ยอดเฉลี่ยตอนมีของ × ราคาปกติของตัวเอง
-- ดูเฉพาะสินค้าที่ยังขายอยู่ (ดัน / จับตา) เพราะเป็นตัวที่ควรมีของ
-- ไม่นับสินค้าสั่งผลิตตามออเดอร์ (ORDER) เพราะปกติไม่เก็บของ ไม่มีของไม่ได้แปลว่าของขาด
-- =====================================================================
WITH oos AS (
    SELECT cm.product_id,
           SUM(CASE WHEN cm.has_stock = 0 THEN 1 ELSE 0 END) AS out_months,
           COUNT(*) AS months
    FROM calc_month cm
    JOIN calc_base b  ON b.product_id = cm.product_id
    JOIN calc_param p ON 1 = 1
    WHERE cm.month_no BETWEEN GREATEST(b.eff_start, p.m - 11) AND p.m
    GROUP BY cm.product_id
)
SELECT ROW_NUMBER() OVER (ORDER BY o.out_months * b.qty_when_stock * COALESCE(b.own_price, pr.price) DESC,
                                   ph.product_id) AS priority_no,
       ph.product_id, pr.product_name, ph.peer_name, ph.decision, ph.stars,
       o.out_months, o.months, b.qty_when_stock,
       o.out_months * b.qty_when_stock AS lost_qty,
       o.out_months * b.qty_when_stock * COALESCE(b.own_price, pr.price) AS lost_baht,
       ph.cover_month, ph.should_have_month, ph.stock_qty
FROM oos o
JOIN calc_base b       ON b.product_id = o.product_id
JOIN product pr        ON pr.product_id = o.product_id
JOIN product_health ph ON ph.product_id = o.product_id
JOIN calc_param p      ON p.m = ph.as_of_month_no
WHERE o.out_months > 0 AND b.is_ended = 0 AND b.qty_when_stock > 0
  AND ph.decision IN ('ดัน', 'จับตา')
  AND pr.status <> 'ORDER'
ORDER BY priority_no;
