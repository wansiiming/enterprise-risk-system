-- 项目 4：把项目 1 建的两张表升级为《系统设计说明书》表 2-2 / 2-3 的 63 / 29 字段结构
-- 执行方式：python tools/apply_schema_upgrade.py

-- ============ 1. 企业表 59 → 63 ============
ALTER TABLE enterprise
    ADD COLUMN create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    ADD COLUMN update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    ADD COLUMN is_deleted TINYINT NOT NULL DEFAULT 0 COMMENT '软删除标记 0/1',
    ADD COLUMN data_source VARCHAR(32) NULL DEFAULT 'csv' COMMENT '数据来源 csv/manual';

-- ============ 2. 风险表 19 → 29 ============
-- 2.1 先补企业外键，按企业名称回填（1 万条全部可匹配）
ALTER TABLE risk_indicator
    ADD COLUMN enterprise_id VARCHAR(64) NULL COMMENT '所属企业 enterprise.id' AFTER id;

UPDATE risk_indicator r
    JOIN enterprise e ON r.name = e.firm_name
SET r.enterprise_id = e.id;

-- 2.2 原 id 为 UUID，无业务含义；改为自增主键
ALTER TABLE risk_indicator DROP PRIMARY KEY;
ALTER TABLE risk_indicator DROP COLUMN id;
ALTER TABLE risk_indicator DROP COLUMN id_num;
ALTER TABLE risk_indicator
    ADD COLUMN id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST;

-- 2.3 评分与审计字段
ALTER TABLE risk_indicator
    ADD COLUMN financial_score DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT '司法维度得分 0~25',
    ADD COLUMN operation_score DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT '经营维度得分 0~25',
    ADD COLUMN legal_score DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT '监管维度得分 0~25',
    ADD COLUMN relation_score DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT '关联维度得分 0~25',
    ADD COLUMN total_risk_score DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT '综合得分 0~100',
    ADD COLUMN risk_level VARCHAR(10) NOT NULL DEFAULT 'low' COMMENT '等级 low/medium/high',
    ADD COLUMN calc_time DATETIME NULL COMMENT '计算时间',
    ADD COLUMN calc_by INT NULL COMMENT '计算人 auth_user.id',
    ADD COLUMN is_latest TINYINT NOT NULL DEFAULT 1 COMMENT '是否最新记录',
    ADD COLUMN remark VARCHAR(255) NULL COMMENT '评分备注';

-- 2.4 索引
ALTER TABLE risk_indicator
    ADD INDEX idx_enterprise (enterprise_id),
    ADD INDEX idx_level (risk_level),
    ADD INDEX idx_score (total_risk_score);
