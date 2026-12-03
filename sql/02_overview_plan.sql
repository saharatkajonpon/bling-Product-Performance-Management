-- หน้ากลุ่มสินค้า (ขายดี / ยอดตก / ขายน้อย / ของค้าง) ใต้เมนูภาพรวม
-- งานใน Action Plan ที่ทีมเพิ่มเอง (task_key ขึ้นต้นด้วย c) · note = ข้อความงาน
CREATE TABLE IF NOT EXISTS overview_action_plan (
    group_key VARCHAR(16) NOT NULL,
    task_key VARCHAR(24) NOT NULL,
    note VARCHAR(2000) NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (group_key, task_key)
);

-- ACTION / NOTE รายสินค้าในตารางของแต่ละกลุ่ม (CRUD: เพิ่ม · ดู · แก้ · ลบเมื่อล้างทั้งสองช่อง)
CREATE TABLE IF NOT EXISTS group_product_action (
    group_key   VARCHAR(16)   NOT NULL,
    product_id  VARCHAR(20)   NOT NULL,
    action_text VARCHAR(500)  NOT NULL DEFAULT '',
    note        VARCHAR(2000) NOT NULL DEFAULT '',
    updated_at  VARCHAR(19),
    PRIMARY KEY (group_key, product_id),
    CONSTRAINT fk_gpa_product FOREIGN KEY (product_id) REFERENCES product(product_id)
);

-- งบจัดซื้อรายเดือน / รายปี สำหรับจัดลำดับคิวสั่งซื้อรายโรงงาน (CRUD)
CREATE TABLE IF NOT EXISTS purchase_budget (
    plan_key     VARCHAR(40)  NOT NULL,
    period_type  VARCHAR(16)  NOT NULL,
    period_label VARCHAR(80)  NOT NULL,
    budget_baht  DOUBLE       NOT NULL,
    note         VARCHAR(300) NOT NULL DEFAULT '',
    updated_at   VARCHAR(30),
    PRIMARY KEY (plan_key)
);
