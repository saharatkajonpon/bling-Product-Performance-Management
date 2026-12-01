-- =====================================================================
-- ขั้น 4: อันดับและคะแนน 0-100 ในกลุ่มเทียบ (เอกสารสูตร ข้อ 3)
--   อันดับ = 1 + จำนวนรุ่นในกลุ่มที่ค่ามากกว่า    (จาก N + 1)
--   คะแนน = (จำนวนที่ค่าน้อยกว่า + ครึ่งหนึ่งของที่เท่ากัน) ÷ N × 100
--   N = จำนวนรุ่นในกลุ่ม ไม่นับตัวเอง
-- ไม่มีเรื่องกำไรในระบบนี้ (ข้อตกลง: ห้ามใช้ต้นทุน/กำไร)
-- =====================================================================
DELETE FROM calc_score;

INSERT INTO calc_score (product_id, peer_n,
    score_money, score_qty, score_branch, score_best3,
    rank_money, rank_qty, rank_branch, group_trend_pct, score_launch, rank_launch, launch_n)
WITH
pairs AS (
    SELECT b.product_id,
           b.normal_baht AS bm, q.normal_baht AS qm,
           b.normal_qty  AS bq, q.normal_qty  AS qq,
           b.branches12  AS bb, q.branches12  AS qb,
           b.best3       AS b3, q.best3       AS q3
    FROM calc_base b
    JOIN calc_peer pb ON pb.product_id = b.product_id
    JOIN calc_peer pq ON pq.peer_level = pb.peer_level
                     AND pq.peer_key   = pb.peer_key
                     AND pq.price_tier = pb.price_tier
                     AND pq.product_id <> pb.product_id
    JOIN calc_base q  ON q.product_id = pq.product_id
                     AND q.is_member = 1
                     AND (pb.seasoned_only = 0 OR q.age_month >= 6)
),
sc AS (
    SELECT product_id,
           COUNT(*) AS peer_n,
           100.0 * SUM(CASE WHEN qm < bm THEN 1 WHEN qm = bm THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_money,
           100.0 * SUM(CASE WHEN qq < bq THEN 1 WHEN qq = bq THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_qty,
           100.0 * SUM(CASE WHEN qb < bb THEN 1 WHEN qb = bb THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_branch,
           100.0 * SUM(CASE WHEN q3 < b3 THEN 1 WHEN q3 = b3 THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_best3,
           1 + SUM(CASE WHEN qm > bm THEN 1 ELSE 0 END) AS r_money,
           1 + SUM(CASE WHEN qq > bq THEN 1 ELSE 0 END) AS r_qty,
           1 + SUM(CASE WHEN qb > bb THEN 1 ELSE 0 END) AS r_branch
    FROM pairs
    GROUP BY product_id
),
-- แนวโน้มของทั้งกลุ่ม (รวมยอดทุกรุ่นที่มียอด) ใช้แบบเดียวกับของสินค้า
gt AS (
    SELECT pq.peer_level, pq.peer_key, pq.price_tier,
           SUM(CASE WHEN q.has_yoy = 1 THEN q.qr6    ELSE 0 END) AS g_r6,
           SUM(CASE WHEN q.has_yoy = 1 THEN q.qr6_ly ELSE 0 END) AS g_ly,
           SUM(CASE WHEN q.age_month >= 6 THEN q.qr3      ELSE 0 END) AS g_3,
           SUM(CASE WHEN q.age_month >= 6 THEN q.qr3_prev ELSE 0 END) AS g_3p
    FROM calc_peer pq
    JOIN calc_base q ON q.product_id = pq.product_id AND q.is_member = 1
    GROUP BY pq.peer_level, pq.peer_key, pq.price_tier
),
-- สินค้าใหม่: เทียบยอดเฉลี่ย k เดือนแรก กับ k เดือนแรกของรุ่นอื่นในกลุ่ม
lpair AS (
    SELECT b.product_id, q.product_id AS qid, b.launch_qty AS bl, AVG(l.qty) AS ql
    FROM calc_base b
    JOIN calc_peer pb ON pb.product_id = b.product_id
    JOIN calc_peer pq ON pq.peer_level = pb.peer_level
                     AND pq.peer_key   = pb.peer_key
                     AND pq.price_tier = pb.price_tier
                     AND pq.product_id <> pb.product_id
    JOIN calc_base q  ON q.product_id = pq.product_id
                     AND q.is_member = 1 AND q.age_month >= 6
    JOIN calc_life l  ON l.product_id = q.product_id AND l.life_no <= b.launch_k
    WHERE b.age_month < 6 AND b.launch_k > 0
    GROUP BY b.product_id, q.product_id, b.launch_qty
),
ls AS (
    SELECT product_id,
           100.0 * SUM(CASE WHEN ql < bl THEN 1 WHEN ql = bl THEN 0.5 ELSE 0 END) / NULLIF(COUNT(*), 0) AS s_launch,
           1 + SUM(CASE WHEN ql > bl THEN 1 ELSE 0 END) AS r_launch,
           COUNT(*) AS n_launch
    FROM lpair
    GROUP BY product_id
)
SELECT pb.product_id,
       COALESCE(sc.peer_n, 0),
       sc.s_money, sc.s_qty, sc.s_branch, sc.s_best3,
       sc.r_money, sc.r_qty, sc.r_branch,
       CASE WHEN b.trend_basis = 'YOY6' THEN 100.0 * (gt.g_r6 - gt.g_ly) / NULLIF(gt.g_ly, 0)
            WHEN b.trend_basis = 'M3'   THEN 100.0 * (gt.g_3 - gt.g_3p) / NULLIF(gt.g_3p, 0) END,
       ls.s_launch, ls.r_launch, ls.n_launch
FROM calc_peer pb
JOIN calc_base b ON b.product_id = pb.product_id
LEFT JOIN sc ON sc.product_id = pb.product_id
LEFT JOIN gt ON gt.peer_level = pb.peer_level AND gt.peer_key = pb.peer_key AND gt.price_tier = pb.price_tier
LEFT JOIN ls ON ls.product_id = pb.product_id;
