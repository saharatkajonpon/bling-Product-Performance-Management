-- =====================================================================
-- Insight 7 (ข): ดาวรุ่งเคยทายถูกไหม (ทดสอบย้อนหลัง)
-- สินค้าใหม่ ณ เดือน t ที่คะแนนเปิดตัว >= 60 -> 6 ด. ถัดไปติดครึ่งบนของกลุ่ม (ยอดขายบาท)
-- เทียบกับสินค้าใหม่ทั้งหมด (เดาสุ่ม) · นิยามครึ่งบนเดียวกับ Insight 4
-- =====================================================================
WITH ph AS (
    SELECT h.* FROM product_health h
    JOIN calc_param p ON h.as_of_month_no <= p.latest_m - 6
),
nx AS (
    SELECT ph.as_of_month_no AS t, ph.product_id, COALESCE(SUM(s.sales_baht), 0) / 6.0 AS next_baht
    FROM ph
    LEFT JOIN sales_month s ON s.product_id = ph.product_id
                           AND s.month_no BETWEEN ph.as_of_month_no + 1 AND ph.as_of_month_no + 6
    GROUP BY ph.as_of_month_no, ph.product_id
),
r AS (
    SELECT ph.as_of_month_no AS t, ph.product_id, ph.age_month, ph.score_launch, nx.next_baht,
           RANK()   OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier
                          ORDER BY nx.next_baht DESC) AS rk,
           COUNT(*) OVER (PARTITION BY ph.as_of_month_no, ph.peer_level, ph.peer_key, ph.price_tier) AS cnt
    FROM ph JOIN nx ON nx.t = ph.as_of_month_no AND nx.product_id = ph.product_id
),
-- ครึ่งบน = อันดับยอดขาย 6 ด. ถัดไปอยู่ครึ่งบนของกลุ่ม และต้องขายได้จริง (ขาย 0 ที่เสมอกันไม่นับเป็นครึ่งบน)
e AS (
    SELECT r.*, CASE WHEN rk <= cnt / 2.0 AND next_baht > 0 THEN 1 ELSE 0 END AS top_half
    FROM r WHERE cnt > 1 AND age_month < 6 AND score_launch IS NOT NULL
)
SELECT SUM(CASE WHEN score_launch >= 60 THEN 1 ELSE 0 END) AS n_star,
       100.0 * AVG(CASE WHEN score_launch >= 60 THEN top_half END) AS hit_pct,
       COUNT(*) AS n_new,
       100.0 * AVG(top_half) AS random_pct
FROM e;
