-- ============================================================
-- 企业风险评估系统 —— 索引设计（项目 3 物理设计产出）
-- 数据库：risk_assessment（MySQL 8.0.46 / InnoDB / utf8mb4）
-- 说明：项目 1 导入阶段只保留了主键，本脚本按设计文档表 2-6 补齐索引。
-- 执行：mysql -h127.0.0.1 -P3308 -urisk_user -p < sql/indexes.sql
-- ============================================================

USE risk_assessment;

-- ------------------------------------------------------------
-- 1. enterprise：列表检索、详情定位、统计分组
-- ------------------------------------------------------------
ALTER TABLE enterprise
    ADD UNIQUE KEY uk_firm_eid   (firm_eid),
    ADD UNIQUE KEY uk_usc_code   (usc_code),
    ADD KEY        idx_firm_name (firm_name),
    ADD KEY        idx_status    (ope_status),
    ADD KEY        idx_est_date  (est_date),
    ADD KEY        idx_ind_name  (ind_econ_name);

-- 说明：firm_category 在全表中取值恒为 'E'（区分度为 0），不建索引；
--       ope_status 虽有 3 个取值，但与 firm_category 组合后区分度不再提升，
--       故采用单列索引而非联合索引。

-- ------------------------------------------------------------
-- 2. risk_indicator（19 字段快照表）：企业名称检索
-- ------------------------------------------------------------
ALTER TABLE risk_indicator
    ADD KEY idx_name (name);

-- ------------------------------------------------------------
-- 3. risk_indicator 迁移为 29 字段后追加（项目 4 执行）
-- ------------------------------------------------------------
-- ALTER TABLE risk_indicator
--     ADD KEY        idx_ent_latest (enterprise_id, is_latest),
--     ADD KEY        idx_ent_time   (enterprise_id, calc_time),
--     ADD KEY        idx_score      (total_risk_score),
--     ADD KEY        idx_level      (risk_level);
