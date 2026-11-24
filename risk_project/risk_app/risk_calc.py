# -*- coding: utf-8 -*-
"""四维风险评分算法（项目 14 核心）。

算法口径（与《系统设计说明书》3.2.1 保持一致）：
    单维得分 = max(0, 25 - int(三个年度值的平均值))，每维满分 25 分；
    综合得分 = 财务 + 经营 + 法律 + 关联（0~100）；
    ≥80 低风险，50~79 中风险，<50 高风险。

四个维度分别对应 risk_indicator 表中的 12 项指标：
    财务 financial  ← cai_1/2/3   近 1/2/3 年裁判次数
    经营 operation  ← s_an_1/2/3  近 1/2/3 年立案次数
    法律 legal      ← li_an_1/2/3 近 1/2/3 年被立案次数
    关联 relation   ← zhi_1/2/3   近 1/2/3 年被执行次数
"""

DIMENSIONS = {
    "financial": ("财务", ["cai_1", "cai_2", "cai_3"]),
    "operation": ("经营", ["s_an_1", "s_an_2", "s_an_3"]),
    "legal": ("法律", ["li_an_1", "li_an_2", "li_an_3"]),
    "relation": ("关联", ["zhi_1", "zhi_2", "zhi_3"]),
}

RISK_LEVEL_LABEL = {"low": "低风险", "medium": "中风险", "high": "高风险"}

# 每个维度失分时给出的整改建议（报告页使用）
DIMENSION_ADVICE = {
    "financial": "近三年涉诉裁判次数偏多，建议核查主要合同履约情况，评估潜在赔偿与诉讼费用。",
    "operation": "立案数量偏高，建议关注经营合规与合同纠纷，完善内部风控与法务审查流程。",
    "legal": "被立案次数偏高，建议排查行政处罚与监管风险，及时完成整改并留存证明材料。",
    "relation": "被执行次数偏高，说明资金与履约压力较大，建议核查债务结构、担保关系与现金流。",
}


def normalize_cumulative(values):
    """累计口径修正：近 3 年 ≥ 近 2 年 ≥ 近 1 年。

    原始数据存在“近 3 年小于近 2 年”的情况（约 43% 记录），口径上不成立。
    按课程要求取最大值：后一个窗口小于前一个窗口时，用前一个窗口的值补齐。
    """
    v1, v2, v3 = (float(v or 0) for v in values)
    v2 = max(v2, v1)
    v3 = max(v3, v2)
    return v1, v2, v3


def calc_dimension_score(indicators, keys):
    """单维得分：25 - min(int(近三年平均值), 25)，空值按 0 处理，不出现负分。

    计算前先按累计口径修正（长时间窗口取最大值），修正不改变原始库表。
    """
    vals = normalize_cumulative([indicators.get(k, 0) or 0 for k in keys])
    avg = sum(vals) / len(vals) if vals else 0
    return max(0.0, 25.0 - float(min(int(avg), 25)))


def risk_level_of(score):
    """综合得分 → 风险等级代码（阈值集中在此，便于统一调整口径）。"""
    if score >= 80:
        return "low"
    return "medium" if score >= 50 else "high"


def calc_risk(indicators):
    """输入指标字典，返回四维得分、综合得分与等级。"""
    result = {name: calc_dimension_score(indicators, keys)
              for name, (_, keys) in DIMENSIONS.items()}
    result["total"] = round(sum(result.values()), 2)
    result["level"] = risk_level_of(result["total"])
    return result


def build_remark(result):
    """生成一句话评分说明，写入 risk_indicator.remark。"""
    weakest = min(DIMENSIONS, key=lambda k: result[k])
    label = DIMENSIONS[weakest][0]
    return (f"{RISK_LEVEL_LABEL[result['level']]}，主要失分维度："
            f"{label}（{result[weakest]:.1f}/25）")


def risk_row_to_dict(row):
    """把 ORM 对象转成算法需要的 12 项指标字典。"""
    return {field: getattr(row, field, 0) or 0
            for _, keys in DIMENSIONS.values() for field in keys}


def calc_scores_for_row(row):
    """一条 risk_indicator 记录 → 可直接写回数据库的字段字典。"""
    result = calc_risk(risk_row_to_dict(row))
    return {
        "financial_score": round(result["financial"], 2),
        "operation_score": round(result["operation"], 2),
        "legal_score": round(result["legal"], 2),
        "relation_score": round(result["relation"], 2),
        "total_risk_score": result["total"],
        "risk_level": result["level"],
        "remark": build_remark(result),
    }


def build_advice(result):
    """按各维度得分高低给出 1~3 条整改建议（得分越低越需要关注）。"""
    ranked = sorted(DIMENSIONS, key=lambda k: result[k])
    advice = [DIMENSION_ADVICE[name] for name in ranked[:2] if result[name] < 20]
    if not advice:
        advice.append("四个维度得分均较高，建议保持现有合规管理并持续跟踪新增司法与执行记录。")
    if result["level"] == "high":
        advice.append("综合得分处于高风险区间，建议列入重点监控名单，缩短风险复评周期。")
    elif result["level"] == "medium":
        advice.append("综合得分处于中风险区间，建议按季度复核指标变化。")
    return advice
