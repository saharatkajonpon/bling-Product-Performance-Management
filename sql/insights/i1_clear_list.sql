-- =====================================================================
-- Insight 1 (ข): รายการที่ต้องระบาย เรียงตามเงินจม (ต้นทุน COI) หรือมูลค่าของค้าง (ราคาขายจริง) มากไปน้อย
-- ฐานจริง (มี product_cost): ใช้ จำนวนที่ต้องระบาย × ต้นทุน (COI) · ไม่มีต้นทุนใช้ราคาขายจริงแทน
-- ฐานเดโม (ไม่มี product_cost): ใช้ จำนวนที่ต้องระบาย × ราคาขายจริงปกติเป็นตัวแทน (proxy)
-- จำนวนระบาย = สต็อก − 6 × ยอดปกติ (เลิกขายแล้ว = ระบายทั้งหมด)  มาจาก product_action
-- สะสม % = ทำแค่ N รายการแรกได้กี่ % ของมูลค่าทั้งหมด (ดูว่าควรเริ่มกี่ตัว)
-- =====================================================================
WITH lst AS (
    SELECT ph.product_id, pr.product_name, ph.peer_name, ph.headline, ph.stars,
           ph.stock_qty, ph.normal_qty, ph.cover_month,
           a.action_qty AS clear_qty,
           a.action_text AS method,
           a.action_qty * COALESCE(NULLIF(pc.coi, 0), b.own_price, pr.price) AS clear_value,
           CASE WHEN pc.coi IS NOT NULL AND pc.coi > 0 THEN 0 ELSE 1 END AS used_fallback
    FROM product_health ph
    JOIN calc_param p     ON p.m = ph.as_of_month_no
    JOIN product_action a ON a.as_of_month_no = ph.as_of_month_no
                         AND a.product_id = ph.product_id
                         AND a.action_text LIKE 'ระบาย%'
    JOIN calc_base b      ON b.product_id = ph.product_id
    JOIN product pr       ON pr.product_id = ph.product_id
    LEFT JOIN product_cost pc ON pc.product_id = ph.product_id
)
SELECT ROW_NUMBER() OVER (ORDER BY clear_value DESC, product_id) AS priority_no,
       product_id, product_name, peer_name, headline, stars,
       CASE WHEN stars >= 3 AND headline NOT LIKE 'เลิกขายแล้ว%' THEN 1 ELSE 0 END AS hidden, stock_qty, normal_qty, cover_month,
       clear_qty, method, clear_value, used_fallback,
       100.0 * SUM(clear_value) OVER (ORDER BY clear_value DESC, product_id
                                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
             / NULLIF(SUM(clear_value) OVER (), 0) AS cum_pct
FROM lst
ORDER BY priority_no;
