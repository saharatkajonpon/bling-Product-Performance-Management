-- =====================================================================
-- ขั้น 4b: กำไร (ใช้เฉพาะเมื่อมีตาราง product_cost · ไม่มีต้นทุน = ไม่นับเรื่องนี้)
--   % กำไร 12 เดือน = (ยอดขายไม่รวม VAT − ต้นทุน × จำนวนชิ้น) ÷ ยอดขายไม่รวม VAT
--   คะแนน/อันดับ เทียบในกลุ่มเดียวกับขั้น 4 (เฉพาะรุ่นที่มีต้นทุน)
-- =====================================================================
DELETE FROM calc_margin;

INSERT INTO calc_margin (product_id, margin_pct, score_margin, rank_margin)
WITH
mg AS (
    SELECT b.product_id,
           100.0 * (b.sum_baht12 / 1.07 - c.coi * b.sum_qty12) / NULLIF(b.sum_baht12 / 1.07, 0) AS margin
    FROM calc_base b
    JOIN product_cost c ON c.product_id = b.product_id
    WHERE b.sum_baht12 > 0 AND b.sum_qty12 > 0 AND c.coi > 0
),
pairs AS (
    SELECT a.product_id, a.margin AS am, q.margin AS qm
    FROM mg a
    JOIN calc_peer pa ON pa.product_id = a.product_id
    JOIN calc_peer pq ON pq.peer_level = pa.peer_level
                     AND pq.peer_key   = pa.peer_key
                     AND pq.price_tier = pa.price_tier
                     AND pq.product_id <> pa.product_id
    JOIN mg q ON q.product_id = pq.product_id
),
sc AS (
    SELECT product_id,
           100.0 * SUM(CASE WHEN qm < am THEN 1 WHEN qm = am THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_margin,
           1 + SUM(CASE WHEN qm > am THEN 1 ELSE 0 END) AS r_margin
    FROM pairs
    GROUP BY product_id
)
SELECT mg.product_id, mg.margin, sc.s_margin, sc.r_margin
FROM mg
LEFT JOIN sc ON sc.product_id = mg.product_id;
