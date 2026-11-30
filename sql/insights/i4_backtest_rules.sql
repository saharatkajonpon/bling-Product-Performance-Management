-- =====================================================================
-- Insight 4 (ก): กฎทายถูกกี่ครั้งใน 10 (ทดสอบย้อนหลัง)
-- ย้อนไปแต่ละเดือน t ให้กฎตัดสินจากข้อมูลเท่าที่มีตอนนั้น (product_health ณ t)
-- แล้วดูผลจริงใน 6 เดือนถัดไป (t+1..t+6) เทียบกับ "เดาสุ่ม" = สัดส่วนที่เกิดขึ้นเองในสินค้าทั้งหมด
-- ใช้เฉพาะเดือน t ที่มีข้อมูลหลังจากนั้นครบ 6 เดือน
-- ครึ่งบนของกลุ่ม = อันดับยอดขายบาท 6 ด. ถัดไป (มากไปน้อย) <= จำนวนในกลุ่ม ÷ 2  (นิยามเดียวกับ i4_backtest_stars)
-- =====================================================================
WITH
ph AS (
    SELECT h.*
    FROM product_health h
    JOIN calc_param p ON h.as_of_month_no <= p.latest_m - 6
    WHERE h.decision <> 'เลิกขายแล้ว'
),
nx AS (
    SELECT ph.as_of_month_no AS t, ph.product_id,
           COALESCE(SUM(s.qty), 0) / 6.0 AS next_qty,
           COALESCE(SUM(s.sales_baht), 0) / 6.0 AS next_baht
    FROM ph
    LEFT JOIN sales_month s ON s.product_id = ph.product_id
                           AND s.month_no BETWEEN ph.as_of_month_no + 1 AND ph.as_of_month_no + 6
    GROUP BY ph.as_of_month_no, ph.product_id
),
so AS (   -- ของหมด (สต็อกต้นเดือน = 0) ในช่วง 3 เดือนถัดไป
    SELECT ph.as_of_month_no AS t, ph.product_id,
           MAX(CASE WHEN sm.stock_begin <= 0 THEN 1 ELSE 0 END) AS out3
    FROM ph
    JOIN stock_month sm ON sm.product_id = ph.product_id
                       AND sm.month_no BETWEEN ph.as_of_month_no + 1 AND ph.as_of_month_no + 3
    GROUP BY ph.as_of_month_no, ph.product_id
),
r AS (
    SELECT ph.as_of_month_no AS t, ph.product_id, ph.stars, ph.headline, ph.decision, ph.stock_qty,
           ph.normal_qty, ph.peer_level, ph.peer_key, ph.price_tier, nx.next_qty, nx.next_baht,
           COALESCE(so.out3, 0) AS out3,
           RANK()   OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier
                          ORDER BY nx.next_baht DESC) AS rk,
           COUNT(*) OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier) AS cnt
    FROM ph
    JOIN nx ON nx.t = ph.as_of_month_no AND nx.product_id = ph.product_id
    LEFT JOIN so ON so.t = ph.as_of_month_no AND so.product_id = ph.product_id
),
-- ครึ่งบน = อันดับยอดขาย 6 ด. ถัดไปอยู่ครึ่งบนของกลุ่ม และต้องขายได้จริง (ขาย 0 ที่เสมอกันไม่นับเป็นครึ่งบน)
e AS (
    SELECT r.*,
           CASE WHEN rk <= cnt / 2.0 AND next_baht > 0 THEN 1 ELSE 0 END AS top_half,
           CASE WHEN next_qty = 0 THEN 1 ELSE 0 END AS no_sale,
           CASE WHEN stock_qty > 0 AND (next_qty = 0 OR stock_qty / NULLIF(next_qty, 0) > 12)
                THEN 1 ELSE 0 END AS still_stuck,
           CASE WHEN next_qty < normal_qty THEN 1 ELSE 0 END AS below_normal
    FROM r WHERE cnt > 1
)
SELECT 1 AS rule_no, 'ไม่มียอดขาย 6 ด. -> 6 ด. ถัดไปยังขายไม่ได้' AS rule_name,
       SUM(CASE WHEN headline LIKE 'หยุดขาย%' THEN 1 ELSE 0 END) AS n,
       100.0 * AVG(CASE WHEN headline LIKE 'หยุดขาย%' THEN no_sale END) AS hit_pct,
       100.0 * AVG(CASE WHEN stock_qty > 0 THEN no_sale END) AS random_pct
FROM e
UNION ALL
SELECT 2, 'ดัน -> 6 ด. ถัดไปติดครึ่งบนของกลุ่ม',
       SUM(CASE WHEN decision = 'ดัน' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN decision = 'ดัน' THEN top_half END),
       100.0 * AVG(top_half)
FROM e
UNION ALL
SELECT 3, 'หยุด -> 6 ด. ถัดไปอยู่ครึ่งล่างของกลุ่ม',
       SUM(CASE WHEN decision = 'หยุด' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN decision = 'หยุด' THEN 1 - top_half END),
       100.0 * AVG(1 - top_half)
FROM e
UNION ALL
SELECT 4, 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน -> 6 ด. ถัดไปยังต่ำกว่ายอดปกติ',
       SUM(CASE WHEN headline = 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN headline = 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน' THEN below_normal END),
       100.0 * AVG(CASE WHEN normal_qty > 0 THEN below_normal END)
FROM e
UNION ALL
SELECT 5, 'เคลียร์ -> 6 ด. ถัดไปของยังค้าง ถ้าไม่ทำอะไร (พอขายอีก > 12 ด.)',
       SUM(CASE WHEN decision = 'เคลียร์' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN decision = 'เคลียร์' THEN still_stuck END),
       100.0 * AVG(CASE WHEN stock_qty > 0 THEN still_stuck END)
FROM e
UNION ALL
SELECT 6, 'ขายดี ของใกล้หมด -> ของหมดภายใน 3 ด.',
       SUM(CASE WHEN headline = 'ขายดี ของใกล้หมด' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN headline = 'ขายดี ของใกล้หมด' THEN out3 END),
       100.0 * AVG(CASE WHEN stock_qty > 0 THEN out3 END)
FROM e
UNION ALL
SELECT 7, 'ยอดตกแรง 3 ด. -> 6 ด. ถัดไปยังต่ำกว่ายอดปกติ',
       SUM(CASE WHEN headline LIKE '3 ด. ล่าสุด ยอดตกแรง%' THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN headline LIKE '3 ด. ล่าสุด ยอดตกแรง%' THEN below_normal END),
       100.0 * AVG(CASE WHEN normal_qty > 0 THEN below_normal END)
FROM e
UNION ALL
-- แยก "ดัน" ตามว่าตอนตัดสินมีของในคลังไหม: ดันได้ผลจริงต้องมีของให้ขาย
SELECT 8, 'ดัน (ตอนนั้นมีของ) -> 6 ด. ถัดไปติดครึ่งบนของกลุ่ม',
       SUM(CASE WHEN decision = 'ดัน' AND stock_qty > 0 THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN decision = 'ดัน' AND stock_qty > 0 THEN top_half END),
       100.0 * AVG(CASE WHEN stock_qty > 0 THEN top_half END)
FROM e
UNION ALL
SELECT 9, 'ดัน (ตอนนั้นของหมด) -> 6 ด. ถัดไปติดครึ่งบนของกลุ่ม',
       SUM(CASE WHEN decision = 'ดัน' AND stock_qty <= 0 THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN decision = 'ดัน' AND stock_qty <= 0 THEN top_half END),
       100.0 * AVG(CASE WHEN stock_qty <= 0 THEN top_half END)
FROM e
ORDER BY rule_no;
