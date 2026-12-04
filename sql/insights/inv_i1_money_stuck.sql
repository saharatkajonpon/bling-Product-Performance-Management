-- Insight IC-1 (สิริลักษณ์): เงินจมอยู่ตรงไหนใน 3 ชั้น และ action ไหนแก้ได้มากสุด
-- ใช้ตาราง inv_result (ผลจัด 3 ชั้น) JOIN inv_action_rule (คนทำ/คนอนุมัติ) · เดือน = เดือนที่คำนวณล่าสุด
-- สถิติ: จำนวน · ผลรวม · สัดส่วน · ค่าเฉลี่ย และส่วนเบี่ยงเบนมาตรฐานของ "ขายได้อีกกี่เดือน"
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of FROM inv_setting
),
t AS (
    SELECT SUM(r.excess_coi) AS all_excess FROM inv_result r CROSS JOIN s WHERE r.month_no = s.as_of
)
SELECT r.rule_no, r.inv_status, r.product_status,
       a.class_list, a.action_th, a.owner_team, a.approver,
       COUNT(*) AS sku,
       ROUND(SUM(COALESCE(r.coi_stock, 0)) / 1000000, 2) AS stock_m,
       ROUND(SUM(r.excess_coi) / 1000000, 2) AS excess_m,
       ROUND(100 * SUM(r.excess_coi) / NULLIF(MAX(t.all_excess), 0), 1) AS excess_pct,
       ROUND(AVG(r.cover_month), 1) AS cover_avg,
       ROUND(STDDEV_SAMP(r.cover_month), 1) AS cover_sd
FROM inv_result r
JOIN inv_action_rule a ON a.rule_no = r.rule_no
CROSS JOIN s CROSS JOIN t
WHERE r.month_no = s.as_of
GROUP BY r.rule_no, r.inv_status, r.product_status, a.class_list, a.action_th, a.owner_team, a.approver
ORDER BY SUM(r.excess_coi) DESC, COUNT(*) DESC;
