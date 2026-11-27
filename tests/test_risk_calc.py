# -*- coding: utf-8 -*-
"""风险评分算法的纯逻辑测试（不依赖 Django / MySQL，可在 CI 直接跑）。

运行：pytest -q tests
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# 把 risk_project 加入路径，直接导入算法模块（它本身不 import Django）
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "risk_project"))

from risk_app.risk_calc import (  # noqa: E402
    build_remark,
    calc_dimension_score,
    calc_risk,
    calc_scores_for_row,
    normalize_cumulative,
    risk_level_of,
)


def test_normalize_cumulative_fixes_decreasing_series():
    """近 3 年小于近 2 年的脏数据要被补齐成单调不减。"""
    assert normalize_cumulative([5, 9, 3]) == (5.0, 9.0, 9.0)
    assert normalize_cumulative([0, 0, 0]) == (0.0, 0.0, 0.0)


def test_normalize_cumulative_keeps_valid_series():
    """本来就单调的数据不应被改动。"""
    assert normalize_cumulative([2, 4, 7]) == (2.0, 4.0, 7.0)


@pytest.mark.parametrize("values,expected", [
    ([0, 0, 0], 25.0),        # 无风险记录，满分
    ([3, 3, 3], 22.0),        # 平均 3 → 25-3
    ([10, 10, 10], 15.0),     # 平均 10 → 25-10
    ([30, 30, 30], 0.0),      # 超过 25 封顶到 0，不出现负分
])
def test_dimension_score_never_out_of_range(values, expected):
    indicators = dict(zip(["cai_1", "cai_2", "cai_3"], values))
    assert calc_dimension_score(indicators, ["cai_1", "cai_2", "cai_3"]) == expected


def test_dimension_score_uses_cumulative_correction():
    """原始值 1/5/2 修正为 1/5/5，平均 3.67 → 取整 3 → 22 分。"""
    indicators = {"cai_1": 1, "cai_2": 5, "cai_3": 2}
    assert calc_dimension_score(indicators, ["cai_1", "cai_2", "cai_3"]) == 22.0


@pytest.mark.parametrize("score,level", [
    (100, "low"), (80, "low"), (79.99, "medium"),
    (50, "medium"), (49.99, "high"), (0, "high"),
])
def test_risk_level_thresholds(score, level):
    assert risk_level_of(score) == level


def test_total_is_sum_of_four_dimensions():
    indicators = {
        "cai_1": 2, "cai_2": 4, "cai_3": 6,
        "s_an_1": 1, "s_an_2": 2, "s_an_3": 3,
        "li_an_1": 4, "li_an_2": 4, "li_an_3": 4,
        "zhi_1": 0, "zhi_2": 0, "zhi_3": 0,
    }
    result = calc_risk(indicators)
    total = (result["financial"] + result["operation"]
             + result["legal"] + result["relation"])
    assert result["total"] == round(total, 2)
    assert result["level"] in ("low", "medium", "high")


def test_scores_for_row_is_rounded_and_writable():
    """写回数据库的字段必须是两位小数，且包含 remark。

    calc_scores_for_row 用 getattr 读取属性，所以传入带属性的对象（ORM 行）而不是字典。
    """
    row = SimpleNamespace(cai_1=3, cai_2=3, cai_3=3,
                          s_an_1=0, s_an_2=0, s_an_3=0,
                          li_an_1=0, li_an_2=0, li_an_3=0,
                          zhi_1=0, zhi_2=0, zhi_3=0)
    data = calc_scores_for_row(row)
    assert set(data) == {"financial_score", "operation_score", "legal_score",
                         "relation_score", "total_risk_score", "risk_level", "remark"}
    assert data["financial_score"] == 22.0
    assert data["total_risk_score"] == 97.0
    assert data["risk_level"] == "low"


def test_remark_points_to_weakest_dimension():
    """备注里应写明失分最多的维度。"""
    result = {"financial": 25.0, "operation": 25.0, "legal": 3.0, "relation": 25.0,
              "total": 78.0, "level": "medium"}
    remark = build_remark(result)
    assert "法律" in remark
