# -*- coding: utf-8 -*-
"""单元测试（项目 18-19）：评分算法与路由配置。

说明：企业/风险表由 MySQL 外部创建（managed=False），Django 测试库不会自动建表，
因此数据库相关页面采用线上冒烟测试（_smoke 流程），这里只测纯算法与路由。
"""
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.urls import reverse

from .risk_calc import (calc_dimension_score, calc_risk, calc_scores_for_row,
                        build_remark, risk_level_of)


class RiskCalcTest(SimpleTestCase):
    """四维评分算法测试。"""

    def test_dimension_full_score_without_records(self):
        """三项指标均为 0 时，单维得满分 25。"""
        score = calc_dimension_score({"a": 0, "b": 0, "c": 0}, ["a", "b", "c"])
        self.assertEqual(score, 25.0)

    def test_dimension_zero_when_avg_over_25(self):
        """平均次数超过 25 时得 0 分，不出现负分。"""
        score = calc_dimension_score({"a": 30, "b": 40, "c": 50}, ["a", "b", "c"])
        self.assertEqual(score, 0.0)

    def test_dimension_uses_average_of_three_years(self):
        """近三年 3/6/9 次，平均 6 次，得分 19。"""
        score = calc_dimension_score({"a": 3, "b": 6, "c": 9}, ["a", "b", "c"])
        self.assertEqual(score, 19.0)

    def test_level_boundaries(self):
        """等级阈值：≥80 低风险，50~79 中风险，<50 高风险。"""
        self.assertEqual(risk_level_of(80), "low")
        self.assertEqual(risk_level_of(50), "medium")
        self.assertEqual(risk_level_of(49.99), "high")

    def test_calc_risk_total(self):
        """四维相等时综合得分等于单维乘 4。"""
        data = {k: 3 for k in ["cai_1", "cai_2", "cai_3", "s_an_1", "s_an_2",
                               "s_an_3", "li_an_1", "li_an_2", "li_an_3",
                               "zhi_1", "zhi_2", "zhi_3"]}
        result = calc_risk(data)
        self.assertEqual(result["financial"], 22.0)
        self.assertEqual(result["total"], 88.0)
        self.assertEqual(result["level"], "low")

    def test_build_remark_mentions_weakest_dimension(self):
        """评分说明应指出最低分维度。"""
        result = {"financial": 10, "operation": 25, "legal": 25, "relation": 25,
                  "total": 85, "level": "low"}
        self.assertIn("财务", build_remark(result))

    def test_calc_scores_for_row_maps_fields(self):
        """ORM 行对象 → 待写回字段字典，键名与 risk_indicator 一致。"""
        row = SimpleNamespace(cai_1=0, cai_2=0, cai_3=0, s_an_1=0, s_an_2=0, s_an_3=0,
                              li_an_1=0, li_an_2=0, li_an_3=0, zhi_1=0, zhi_2=0, zhi_3=0)
        scores = calc_scores_for_row(row)
        self.assertEqual(scores["total_risk_score"], 100.0)
        self.assertEqual(scores["risk_level"], "low")
        self.assertIn("remark", scores)


class UrlConfigTest(SimpleTestCase):
    """路由配置测试：关键页面必须可反向解析。"""

    def test_key_routes(self):
        expected = {
            "risk_app:index": "/",
            "risk_app:data_list": "/data/",
            "risk_app:enterprise_list": "/enterprise/",
            "risk_app:risk_list": "/risk/",
            "risk_app:chart_enterprise": "/chart/enterprise/",
            "risk_app:chart_risk": "/chart/risk/",
            "risk_app:chart_compare": "/chart/compare/",
            "risk_app:predict_page": "/predict/",
            "risk_app:model_show": "/model/",
            "risk_app:admin_dashboard": "/admin/backend/",
        }
        for name, path in expected.items():
            self.assertEqual(reverse(name), path)
