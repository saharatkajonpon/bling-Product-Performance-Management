-- =====================================================================
-- 30_inv_schema.sql : ตารางของเมนูใหม่ "Inventory Class" (หน้าร้านว่าขาด คลังว่าล้น)
-- จัดสินค้าทุกตัว 3 ชั้น = สถานะสต็อก x สถานะสินค้า x Class แล้วบอก action + ติดตามรายเดือน
-- ทุกตารางขึ้นต้นด้วย inv_ · ต่อกับตารางเดิม (product / calendar / category) ด้วย FK
-- รันซ้ำได้ (IF NOT EXISTS) ไม่ลบข้อมูลเดิม
-- =====================================================================

-- 1) ค่าตั้ง (เกณฑ์ทุกตัวที่ใช้คำนวณ) · แก้ได้ในแอป (CRUD) · มีเหตุผลว่าทำไมใช้ค่านี้
CREATE TABLE IF NOT EXISTS inv_setting (
    setting_key    VARCHAR(30)  NOT NULL PRIMARY KEY,
    setting_value  DOUBLE       NOT NULL,
    unit_th        VARCHAR(20),
    label_th       VARCHAR(120) NOT NULL,
    why_th         VARCHAR(400)
);

-- 2) กติกาต่อหมวดสินค้า: หมวดขายเร็ว/ช้า + จุดแบ่งราคาถูก/แพง (จากไฟล์ price_band.csv ของทีม)
CREATE TABLE IF NOT EXISTS inv_group_rule (
    mch_code     VARCHAR(20)  NOT NULL PRIMARY KEY,
    speed        VARCHAR(5)   NOT NULL,             -- Fast / Slow (ตาม MKT)
    split_price  DECIMAL(12,2),                     -- ว่าง = หมวดนี้ไม่แบ่งราคา
    CONSTRAINT fk_igr_cat FOREIGN KEY (mch_code) REFERENCES category(mch_code)
);

-- 3) สต็อก ณ สิ้นเดือน (1 แถว ต่อสินค้า ต่อเดือน) · มาจากไฟล์ Stock + Repeat ที่อัปโหลด
CREATE TABLE IF NOT EXISTS inv_stock_month (
    product_id    VARCHAR(20)   NOT NULL,
    month_no      INT           NOT NULL,
    stock_qty     INT           NOT NULL DEFAULT 0,   -- คงเหลือ (คงคลัง - ติดจอง)
    repeat_qty    INT           NOT NULL DEFAULT 0,   -- สั่งแล้ว กำลังมา
    reserved_qty  INT           NOT NULL DEFAULT 0,
    display_qty   INT           NOT NULL DEFAULT 0,
    coi_unit      DOUBLE,                             -- ทุนต่อชิ้น (แปลงตัวเลขแล้ว)
    PRIMARY KEY (product_id, month_no),
    CONSTRAINT fk_ism_product FOREIGN KEY (product_id) REFERENCES product(product_id),
    CONSTRAINT fk_ism_month   FOREIGN KEY (month_no)   REFERENCES calendar(month_no)
);

-- 4) KPI + เป้าหมาย + เหตุผลที่ตั้งเกณฑ์นี้ (CRUD แก้เป้าได้)
CREATE TABLE IF NOT EXISTS inv_kpi_target (
    kpi_code        VARCHAR(10)  NOT NULL PRIMARY KEY,
    kpi_name        VARCHAR(120) NOT NULL,
    unit_th         VARCHAR(20)  NOT NULL,
    direction       VARCHAR(4)   NOT NULL,          -- down = ยิ่งน้อยยิ่งดี / up = ยิ่งมากยิ่งดี
    baseline_value  DOUBLE       NOT NULL,
    baseline_month  INT          NOT NULL,
    target_value    DOUBLE       NOT NULL,
    due_ym          CHAR(7)      NOT NULL,          -- เดือนที่ต้องถึงเป้า เช่น 2027-01
    owner_team      VARCHAR(60)  NOT NULL,
    why_th          VARCHAR(600) NOT NULL,
    CONSTRAINT fk_ikt_base FOREIGN KEY (baseline_month) REFERENCES calendar(month_no)
);

-- 5) ตาราง action 16 แบบ: ใครทำ ใครอนุมัติ และวัดผลด้วย KPI ตัวไหน
CREATE TABLE IF NOT EXISTS inv_action_rule (
    rule_no        INT          NOT NULL PRIMARY KEY,
    inv_status     VARCHAR(12)  NOT NULL,
    product_status VARCHAR(15)  NOT NULL,
    class_list     VARCHAR(20)  NOT NULL,
    action_th      VARCHAR(200) NOT NULL,
    owner_team     VARCHAR(60)  NOT NULL,
    approver       VARCHAR(80)  NOT NULL,
    kpi_code       VARCHAR(10),
    CONSTRAINT fk_iar_kpi FOREIGN KEY (kpi_code) REFERENCES inv_kpi_target(kpi_code)
);

-- 6) ผลจัด 3 ชั้น ต่อสินค้า ต่อเดือน (เก็บทุกเดือน = ประวัติไว้ติดตาม)
CREATE TABLE IF NOT EXISTS inv_result (
    month_no          INT          NOT NULL,
    product_id        VARCHAR(20)  NOT NULL,
    product_status    VARCHAR(15)  NOT NULL,         -- ACTIVE / Discontinued (Clearance นับเป็น Discontinued)
    class_code        VARCHAR(5)   NOT NULL,         -- A B C Dead New
    inv_status        VARCHAR(12)  NOT NULL,         -- Stock Out / Balanced / Over Stock / Inactive
    demand            VARCHAR(10)  NOT NULL,
    group_level       TINYINT      NOT NULL,         -- 1 = MCH1+ราคา · 2 = ทั้ง MCH1 · 3 = ทั้ง MCH2
    sold_months       INT          NOT NULL,
    trim_qty          DOUBLE       NOT NULL,         -- ขายปกติ ชิ้น/เดือน
    stock_qty         INT          NOT NULL,
    repeat_qty        INT          NOT NULL,
    cover_month       DOUBLE,                        -- ขายได้อีกกี่เดือน (ว่าง = ไม่มียอดขาย)
    need_month        DOUBLE       NOT NULL,         -- ต้องมีพอขายกี่เดือน (Lead + ของเผื่อ)
    lead_month        DOUBLE       NOT NULL,
    coi_unit          DOUBLE,
    coi_stock         DOUBLE,
    excess_qty        DOUBLE       NOT NULL DEFAULT 0,
    excess_coi        DOUBLE       NOT NULL DEFAULT 0,
    unit_price_real   DOUBLE       NOT NULL DEFAULT 0,
    unit_profit       DOUBLE,
    lost_baht_month   DOUBLE       NOT NULL DEFAULT 0,
    short_month       DOUBLE       NOT NULL DEFAULT 0,
    profit_lost_fixed DOUBLE       NOT NULL DEFAULT 0, -- กำไรที่เสียไปแล้วแน่ๆ (ของมาไม่ทัน)
    profit_restock    DOUBLE       NOT NULL DEFAULT 0, -- กำไรที่ได้คืนต่อเดือนถ้าเติมของ
    data_check        VARCHAR(40),                   -- สต็อกติดลบ = ต้องตรวจข้อมูล
    rule_no           INT          NOT NULL,
    PRIMARY KEY (product_id, month_no),
    CONSTRAINT fk_ir_product FOREIGN KEY (product_id) REFERENCES product(product_id),
    CONSTRAINT fk_ir_month   FOREIGN KEY (month_no)   REFERENCES calendar(month_no),
    CONSTRAINT fk_ir_rule    FOREIGN KEY (rule_no)    REFERENCES inv_action_rule(rule_no)
);

-- 7) บันทึกการทำ action (CRUD): ใครรับไป ทำถึงไหน
CREATE TABLE IF NOT EXISTS inv_action_log (
    log_id      INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    product_id  VARCHAR(20)  NOT NULL,
    month_no    INT          NOT NULL,
    rule_no     INT          NOT NULL,
    task_state  VARCHAR(12)  NOT NULL DEFAULT 'รอทำ',    -- รอทำ / กำลังทำ / เสร็จ / ไม่ทำ
    owner_name  VARCHAR(60),
    note        VARCHAR(300),
    updated_at  DATE         NOT NULL,
    CONSTRAINT fk_ial_product FOREIGN KEY (product_id) REFERENCES product(product_id),
    CONSTRAINT fk_ial_month   FOREIGN KEY (month_no)   REFERENCES calendar(month_no),
    CONSTRAINT fk_ial_rule    FOREIGN KEY (rule_no)    REFERENCES inv_action_rule(rule_no)
);

-- ตารางพักงานคำนวณ (สร้างใหม่ทุกครั้งที่กดคำนวณ ใน 32_inv_calc.sql)
CREATE TABLE IF NOT EXISTS calc_inv_month (
    product_id  VARCHAR(20) NOT NULL,
    month_no    INT         NOT NULL,
    qty         DOUBLE      NOT NULL,
    in_avg      TINYINT     NOT NULL,   -- 1 = นับในค่าเฉลี่ย (ตั้งแต่เดือนที่รับเข้า)
    PRIMARY KEY (product_id, month_no)
);
CREATE TABLE IF NOT EXISTS calc_inv_base (
    product_id   VARCHAR(20)  NOT NULL PRIMARY KEY,
    mch2         VARCHAR(100),
    mch1         VARCHAR(100),
    price_band   VARCHAR(5)   NOT NULL,
    speed        VARCHAR(5)   NOT NULL,
    age_day      INT          NOT NULL,
    sold_months  INT          NOT NULL,
    avg_qty      DOUBLE       NOT NULL,
    trim_qty     DOUBLE       NOT NULL,
    demand       VARCHAR(10)  NOT NULL
);
CREATE TABLE IF NOT EXISTS calc_inv_class (
    product_id   VARCHAR(20)  NOT NULL PRIMARY KEY,
    m1           DOUBLE,
    m2           DOUBLE,
    m3           DOUBLE,
    n1           INT,
    n2           INT,
    ns1          INT,
    ns2          INT,
    group_level  TINYINT      NOT NULL,
    class_code   VARCHAR(5)   NOT NULL,
    star_code    VARCHAR(1)   NOT NULL
);
