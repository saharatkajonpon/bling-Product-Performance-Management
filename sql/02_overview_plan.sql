CREATE TABLE IF NOT EXISTS overview_action_plan (
    group_key VARCHAR(16) NOT NULL,
    task_key VARCHAR(24) NOT NULL,
    note VARCHAR(2000) NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (group_key, task_key)
);
