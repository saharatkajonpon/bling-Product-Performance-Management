-- =====================================================================
-- ขั้น 2: ตัวเลขพื้นฐานต่อสินค้า 1 ตัว (เอกสารสูตร ข้อ 2)
-- ทุกตัวเลขคิดที่นี่ครั้งเดียว ขั้นอื่นและหน้าจออ่านจากตารางนี้เท่านั้น
-- หน้าต่าง 12 เดือน = 12 เดือนเต็มล่าสุดถึงเดือน as-of (m-11 .. m)
-- =====================================================================
DELETE FROM calc_base;

INSERT INTO calc_base (
    product_id, mch_code, status, price, age_month, eff_start, n_months,
    normal_qty, normal_baht, qty3,
    sum_qty12, sum_baht12, sum_project12, sum_normal_baht12,
    qr6, qr6_ly, has_yoy, qr3, qr3_prev, trend_pct, trend_basis,
    months_stock12, steady_months, stock_months3, stock_months6, sales6,
    stock_qty, repeat_qty, cover_month, should_have, reorder_point,
    own_price, disc_real12, heavy_months12, qty_disc, qty_nodisc, qty_when_stock,
    branches12, best3, factory_late, launch_qty, launch_k,
    is_member, is_ended, is_stocked)
WITH
-- เดือนเริ่มนับ: ถ้าเดือนที่รับเข้ายังไม่มียอด ข้ามเดือนนั้น (ของมักเข้าปลายเดือน)
st AS (
    SELECT pr.product_id, pr.mch_code, pr.status, pr.price,
           pr.lead_time_month,
           -- Class ที่ใช้คิดของเผื่อ = ค่าที่ระบบคำนวณเอง (calc_class, ขั้น 0) · ไม่มีค่าคำนวณค่อยใช้ค่าจากชีต
           COALESCE(cc.class_calc, pr.blf_class) AS blf_class,
           pr.first_in_month_no AS fi,
           p.m - pr.first_in_month_no + 1 AS age_month,
           pr.first_in_month_no + CASE WHEN COALESCE(s.qty, 0) > 0 THEN 0 ELSE 1 END AS eff_start,
           p.m AS m
    FROM product pr
    JOIN calc_param p ON 1 = 1
    LEFT JOIN calc_class cc ON cc.product_id = pr.product_id
    LEFT JOIN sales_month s
      ON s.product_id = pr.product_id AND s.month_no = pr.first_in_month_no
    WHERE pr.first_in_month_no <= p.m
),
win AS (
    SELECT st.product_id, st.mch_code, st.status, st.price, st.lead_time_month,
           st.blf_class, st.fi, st.age_month, st.eff_start, st.m,
           GREATEST(st.eff_start, st.m - 11) AS w_start
    FROM st
),
-- แถวในหน้าต่าง 12 เดือน พร้อมลำดับเพื่อตัดเดือนสูงสุด/ต่ำสุด (TRIMMEAN 20%)
-- ไม่นับยอดงานโครงการ (Project = สั่งก้อนใหญ่ครั้งเดียว ไม่ใช่ความต้องการหน้าร้าน) · ยอดเงินตัดตามสัดส่วนชิ้น
w12 AS (
    SELECT cm.product_id, cm.month_no, (cm.qty - cm.project_qty) AS qty, COALESCE(cm.baht * (cm.qty - cm.project_qty) / NULLIF(cm.qty, 0), 0) AS baht, cm.qty AS qty_all, cm.baht AS baht_all, cm.project_qty,
           cm.normal_baht, cm.has_stock,
           ROW_NUMBER() OVER (PARTITION BY cm.product_id ORDER BY (cm.qty - cm.project_qty),  cm.month_no) AS rq,
           ROW_NUMBER() OVER (PARTITION BY cm.product_id ORDER BY COALESCE(cm.baht * (cm.qty - cm.project_qty) / NULLIF(cm.qty, 0), 0), cm.month_no) AS rb,
           COUNT(*)     OVER (PARTITION BY cm.product_id) AS n
    FROM calc_month cm
    JOIN win w ON w.product_id = cm.product_id
              AND cm.month_no BETWEEN w.w_start AND w.m
),
-- ยอดขายปกติ (Trim AVG): ครบ 12 เดือน ตัดสูงสุด 1 + ต่ำสุด 1 แล้วเฉลี่ย 10 เดือน, ไม่ครบ = ผลรวม ÷ n
agg12 AS (
    SELECT product_id,
           MAX(n) AS n_months,
           CASE WHEN MAX(n) = 12 THEN AVG(CASE WHEN rq BETWEEN 2 AND 11 THEN qty END)
                ELSE AVG(qty) END AS normal_qty,
           CASE WHEN MAX(n) = 12 THEN AVG(CASE WHEN rb BETWEEN 2 AND 11 THEN baht END)
                ELSE AVG(baht) END AS normal_baht,
           SUM(qty_all) AS sum_qty12, SUM(baht_all) AS sum_baht12,   -- ยอดรวมจริง (รวมงานโครงการ) ใช้คิด % ส่วนลด / % Project
           SUM(project_qty) AS sum_project12, SUM(normal_baht) AS sum_normal_baht12,
           SUM(has_stock) AS months_stock12,
           AVG(CASE WHEN has_stock = 1 THEN qty END) AS qty_when_stock
    FROM w12
    GROUP BY product_id
),
-- เดือนที่ขายได้ >= ครึ่งหนึ่งของยอดปกติ (นับเฉพาะเดือนที่มีของ)
stdy AS (
    SELECT w12.product_id,
           SUM(CASE WHEN w12.has_stock = 1 AND a.normal_qty > 0
                     AND w12.qty >= 0.5 * a.normal_qty THEN 1 ELSE 0 END) AS steady_months
    FROM w12
    JOIN agg12 a ON a.product_id = w12.product_id
    GROUP BY w12.product_id
),
-- ยอดช่วงล่าสุด / แนวโน้ม (qr = ยอดไม่รวม Project เพราะ Project เป็นยอดก้อน)
rec AS (
    SELECT cm.product_id,
           AVG(CASE WHEN cm.month_no >= w.m - 2 AND cm.month_no >= w.w_start THEN (cm.qty - cm.project_qty) END) AS qty3,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 5  AND w.m      THEN cm.qty - cm.project_qty ELSE 0 END) AS qr6,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 17 AND w.m - 12 THEN cm.qty - cm.project_qty ELSE 0 END) AS qr6_ly,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 2  AND w.m      THEN cm.qty - cm.project_qty ELSE 0 END) AS qr3,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 5  AND w.m - 3  THEN cm.qty - cm.project_qty ELSE 0 END) AS qr3_prev,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 2  AND w.m      THEN cm.has_stock ELSE 0 END) AS stock_months3,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 5  AND w.m      THEN cm.has_stock ELSE 0 END) AS stock_months6,
           SUM(CASE WHEN cm.month_no BETWEEN w.m - 5  AND w.m      THEN cm.qty ELSE 0 END) AS sales6
    FROM calc_month cm
    JOIN win w ON w.product_id = cm.product_id
    GROUP BY cm.product_id
),
-- ราคาปกติของตัวเอง = มัธยฐาน (ค่ากลาง) ราคาขายจริง/ชิ้น 24 เดือน ต้องมีอย่างน้อย 4 เดือนที่ขายได้
unit AS (
    SELECT product_id,
           baht / NULLIF(qty, 0) AS unit_price,
           ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY baht / NULLIF(qty, 0), month_no) AS r,
           COUNT(*)     OVER (PARTITION BY product_id) AS c
    FROM calc_month
    WHERE qty > 0
),
own AS (
    SELECT product_id,
           CASE WHEN MAX(c) >= 4 THEN AVG(unit_price) END AS own_price
    FROM unit
    WHERE r = FLOOR((c + 1) / 2) OR r = FLOOR((c + 2) / 2)
    GROUP BY product_id
),
-- เดือนลดหนัก = ราคาขายจริง/ชิ้น ต่ำกว่าราคาปกติของตัวเองเกิน 20%
flag AS (
    SELECT cm.product_id, cm.month_no, cm.qty, cm.has_stock,
           CASE WHEN cm.qty > 0 AND o.own_price IS NOT NULL
                 AND cm.baht / NULLIF(cm.qty, 0) < (1 - p.heavy_disc) * o.own_price
                THEN 1 ELSE 0 END AS heavy
    FROM calc_month cm
    JOIN calc_param p ON 1 = 1
    LEFT JOIN own o ON o.product_id = cm.product_id
),
dsc AS (
    SELECT f.product_id,
           AVG(CASE WHEN f.heavy = 1 THEN f.qty END) AS qty_disc,
           AVG(CASE WHEN f.heavy = 0 AND f.has_stock = 1 THEN f.qty END) AS qty_nodisc,
           SUM(CASE WHEN f.heavy = 1 AND f.month_no >= w.w_start THEN 1 ELSE 0 END) AS heavy_months12
    FROM flag f
    JOIN win w ON w.product_id = f.product_id
    GROUP BY f.product_id
),
-- จำนวนสาขาที่ขายได้ใน 12 ด. (ไม่นับ E-COM)
br AS (
    SELECT sb.product_id, COUNT(DISTINCT sb.branch_code) AS branches12
    FROM sales_branch_month sb
    JOIN branch b ON b.branch_code = sb.branch_code AND b.is_ecom = 0
    JOIN win w    ON w.product_id = sb.product_id
    WHERE sb.qty > 0 AND sb.month_no BETWEEN w.w_start AND w.m
    GROUP BY sb.product_id
),
-- ช่วงขายดีที่สุด = ยอด 3 เดือนติดกันสูงสุด (ทั้งประวัติถึงเดือน as-of)
roll AS (
    SELECT a.product_id, a.month_no, SUM(b.qty) AS s3
    FROM sales_month a
    JOIN calc_param p ON 1 = 1
    JOIN sales_month b
      ON b.product_id = a.product_id
     AND b.month_no BETWEEN a.month_no - 2 AND a.month_no
    WHERE a.qty > 0 AND a.month_no <= p.m
    GROUP BY a.product_id, a.month_no
),
b3 AS (
    SELECT product_id, MAX(s3) AS best3 FROM roll GROUP BY product_id
),
-- โรงงานส่งช้ากว่ากำหนด (เดือน) เฉลี่ยจากรอบที่รับแล้ว
late AS (
    SELECT product_id,
           AVG(GREATEST(0, DATEDIFF(received_date, first_eta)) / 30.0) AS factory_late
    FROM repeat_order
    WHERE received_date IS NOT NULL
    GROUP BY product_id
),
-- ยอดช่วงเปิดตัว (เฉพาะสินค้าที่ขายมาไม่ถึง 6 เดือน)
lnc AS (
    SELECT product_id, AVG(qty) AS launch_qty, COUNT(*) AS launch_k
    FROM calc_life
    GROUP BY product_id
),
-- สต็อก: ถ้าคิด ณ เดือนล่าสุด ใช้สต็อกวันนี้ ถ้าย้อนหลังใช้สต็อกต้นเดือนถัดไป
stk AS (
    SELECT w.product_id,
           CASE WHEN p.m = p.latest_m THEN COALESCE(sn.stock_qty, 0)
                ELSE COALESCE(nx.stock_begin, 0) END AS stock_qty,
           CASE WHEN p.m = p.latest_m THEN COALESCE(sn.repeat_qty, 0) ELSE 0 END AS repeat_qty
    FROM win w
    JOIN calc_param p ON 1 = 1
    LEFT JOIN stock_now sn   ON sn.product_id = w.product_id
    LEFT JOIN stock_month nx ON nx.product_id = w.product_id AND nx.month_no = p.m + 1
)
SELECT w.product_id, w.mch_code, w.status, w.price, w.age_month, w.eff_start,
       COALESCE(a.n_months, 0),
       COALESCE(a.normal_qty, 0), COALESCE(a.normal_baht, 0), COALESCE(r.qty3, 0),
       COALESCE(a.sum_qty12, 0), COALESCE(a.sum_baht12, 0),
       COALESCE(a.sum_project12, 0), COALESCE(a.sum_normal_baht12, 0),
       COALESCE(r.qr6, 0), COALESCE(r.qr6_ly, 0),
       CASE WHEN w.eff_start <= w.m - 17 THEN 1 ELSE 0 END,
       COALESCE(r.qr3, 0), COALESCE(r.qr3_prev, 0),
       -- แนวโน้ม: ขายมาก่อนช่วงปีก่อน = 6 ด. เทียบปีก่อน, ไม่ถึง = 3 ด. ล่าสุด เทียบ 3 ด. ก่อนหน้า
       CASE WHEN w.eff_start <= w.m - 17
            THEN 100.0 * (r.qr6 - r.qr6_ly) / NULLIF(r.qr6_ly, 0)
            WHEN w.age_month >= 6
            THEN 100.0 * (r.qr3 - r.qr3_prev) / NULLIF(r.qr3_prev, 0) END,
       CASE WHEN w.eff_start <= w.m - 17 THEN 'YOY6'
            WHEN w.age_month >= 6 THEN 'M3' END,
       COALESCE(a.months_stock12, 0), COALESCE(sd.steady_months, 0),
       COALESCE(r.stock_months3, 0), COALESCE(r.stock_months6, 0), COALESCE(r.sales6, 0),
       k.stock_qty, k.repeat_qty,
       -- พอขายอีก (เดือน) = สต็อกในคลัง ÷ ยอดขายปกติ  (ไม่มียอด = ว่าง)
       k.stock_qty / NULLIF(a.normal_qty, 0),
       -- ควรมี (เดือน) = Lead Time + ของเผื่อตาม BLF Class
       w.lead_time_month + COALESCE(bc.buffer_month, 0),
       COALESCE(a.normal_qty, 0) * (w.lead_time_month + COALESCE(bc.buffer_month, 0)),
       o.own_price,
       1 - a.sum_baht12 / NULLIF(a.sum_normal_baht12, 0),
       COALESCE(d.heavy_months12, 0), d.qty_disc, d.qty_nodisc, a.qty_when_stock,
       COALESCE(bb.branches12, 0), COALESCE(b3.best3, 0), COALESCE(lt.factory_late, 0),
       CASE WHEN w.age_month < 6 THEN l.launch_qty END,
       CASE WHEN w.age_month < 6 THEN l.launch_k END,
       CASE WHEN COALESCE(a.sum_baht12, 0) > 0 THEN 1 ELSE 0 END,
       -- เลิกขายแล้ว = สถานะเลิก/เคลียร์ หรือ ไม่มีความเคลื่อนไหวเลย 12 ด. (ไม่มียอด ไม่มีของ ไม่มีของรอเข้า)
       CASE WHEN w.status IN ('Clearance', 'Discontinued') THEN 1
            WHEN COALESCE(a.sum_qty12, 0) <= 0 AND COALESCE(k.stock_qty, 0) <= 0
             AND COALESCE(k.repeat_qty, 0) <= 0 AND w.age_month >= 12 THEN 1
            ELSE 0 END,
       -- เก็บสต็อก = สถานะ ACTIVE/JYSK และมีของในคลังจริงอย่างน้อย 1 เดือนใน 12 ด. (สั่งผลิตตามออเดอร์ = ไม่เก็บสต็อก)
       CASE WHEN w.status IN ('ACTIVE', 'JYSK')
             AND (COALESCE(a.months_stock12, 0) > 0 OR COALESCE(k.stock_qty, 0) > 0) THEN 1 ELSE 0 END
FROM win w
LEFT JOIN agg12 a      ON a.product_id  = w.product_id
LEFT JOIN stdy sd       ON sd.product_id = w.product_id
LEFT JOIN rec r        ON r.product_id  = w.product_id
LEFT JOIN own o        ON o.product_id  = w.product_id
LEFT JOIN dsc d        ON d.product_id  = w.product_id
LEFT JOIN br bb        ON bb.product_id = w.product_id
LEFT JOIN b3           ON b3.product_id = w.product_id
LEFT JOIN late lt      ON lt.product_id = w.product_id
LEFT JOIN lnc l        ON l.product_id  = w.product_id
LEFT JOIN stk k        ON k.product_id  = w.product_id
LEFT JOIN blf_class bc ON bc.blf_class  = w.blf_class;
