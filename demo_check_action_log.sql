-- เดโม CRUD: ดูว่าปุ่มในแอปบันทึกลงตาราง MySQL จริง
-- กด Ctrl+Enter (หรือไอคอนสายฟ้า) ทุกครั้งหลังกดปุ่มในแอป
USE product_health_real;

SELECT log_id, product_id, month_no, rule_no, task_state, owner_name, note, updated_at
FROM inv_action_log
ORDER BY log_id DESC
LIMIT 5;
