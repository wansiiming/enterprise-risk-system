# -*- coding: utf-8 -*-
"""视图层公共部分：模块级常量 + 私有工具函数。

各业务视图模块统一从这里导入，避免重复定义分页、统计与结果整理逻辑。
"""
import json

from django.core.paginator import Paginator
from django.db.models import Count

from ..models import RiskIndicator
from ..risk_calc import DIMENSIONS

STATUS_MAP = {"1": "在营", "2": "注销", "3": "吊销", "4": "迁出", "5": "其他"}
LEVEL_MAP = {"low": "低风险", "medium": "中风险", "high": "高风险"}
PAGE_SIZES = (10, 20, 50)
SORT_MAP = {
    "score_desc": "-total_risk_score",
    "score_asc": "total_risk_score",
    "name": "name",
    "newest": "-calc_time",
}


def _page(qs, request, default_size=10):
    """统一分页：支持 ?size=10/20/50 与 ?page=N。"""
    try:
        size = int(request.GET.get("size", default_size))
    except (TypeError, ValueError):
        size = default_size
    if size not in PAGE_SIZES:
        size = default_size
    page_obj = Paginator(qs, size).get_page(request.GET.get("page"))
    return page_obj, size


def _score_bands(values):
    """把综合得分切成 5 段，返回 [0-59, 60-69, 70-79, 80-89, 90-100] 的数量。"""
    bands = [0, 0, 0, 0, 0]
    for v in values:
        s = float(v or 0)
        if s < 60:
            bands[0] += 1
        elif s < 70:
            bands[1] += 1
        elif s < 80:
            bands[2] += 1
        elif s < 90:
            bands[3] += 1
        else:
            bands[4] += 1
    return bands


def _level_stats():
    """风险等级统计：{low: n, medium: n, high: n}。"""
    rows = (RiskIndicator.objects.values("risk_level").annotate(n=Count("id")))
    stats = {row["risk_level"] or "unknown": row["n"] for row in rows}
    return stats


def _risk_result(obj):
    """把库中四维得分整理成报告/图表用的统一结构。"""
    result = {
        "financial": float(obj.financial_score or 0),
        "operation": float(obj.operation_score or 0),
        "legal": float(obj.legal_score or 0),
        "relation": float(obj.relation_score or 0),
    }
    result["total"] = float(obj.total_risk_score or 0)
    result["level"] = obj.risk_level or "high"
    return result


def _radar_data(obj):
    """详情页雷达图数据：四维得分（满分 25）。"""
    return json.dumps({
        "indicator": [{"name": DIMENSIONS[k][0] + "维度", "max": 25} for k in DIMENSIONS],
        "values": [float(getattr(obj, f"{k}_score") or 0) for k in DIMENSIONS],
    }, ensure_ascii=False)


def _has_filter(cond):
    return any((cond.get(k) or "").strip() for k in cond)


def _data_title(d):
    parts = []
    if d["q"]:
        parts.append("关键词“%s”" % d["q"])
    if d["status"]:
        parts.append("状态=%s" % STATUS_MAP.get(d["status"], d["status"]))
    if d["level"]:
        parts.append(LEVEL_MAP.get(d["level"], d["level"]))
    if d["type"]:
        parts.append("类型=%s" % d["type"])
    if d["score_min"] or d["score_max"]:
        parts.append("得分 %s~%s" % (d["score_min"] or "不限", d["score_max"] or "不限"))
    if d["cap_min"] or d["cap_max"]:
        parts.append("资本 %s~%s 万" % (d["cap_min"] or "不限", d["cap_max"] or "不限"))
    return "、".join(parts) or "全部"


def _enterprise_title(d):
    """把筛选条件拼成一句可读的查询描述，写入我的足迹。"""
    parts = []
    if d["q"]:
        parts.append("关键词“%s”" % d["q"])
    if d["usc"]:
        parts.append("信用代码含“%s”" % d["usc"])
    if d["legal"]:
        parts.append("法人含“%s”" % d["legal"])
    if d["status"]:
        parts.append("状态=%s" % STATUS_MAP.get(d["status"], d["status"]))
    if d["cap_min"] or d["cap_max"]:
        parts.append("注册资本 %s~%s 万" % (d["cap_min"] or "不限", d["cap_max"] or "不限"))
    if d["date_from"] or d["date_to"]:
        parts.append("成立 %s~%s" % (d["date_from"] or "不限", d["date_to"] or "不限"))
    return "、".join(parts) or "全部企业"


def _risk_title(d):
    parts = []
    if d["q"]:
        parts.append("关键词“%s”" % d["q"])
    if d["level"]:
        parts.append(LEVEL_MAP.get(d["level"], d["level"]))
    if d["type"]:
        parts.append("类型=%s" % d["type"])
    if d["score_min"] or d["score_max"]:
        parts.append("得分 %s~%s" % (d["score_min"] or "不限", d["score_max"] or "不限"))
    if d["cai_min"]:
        parts.append("近3年裁判≥%s" % d["cai_min"])
    if d["zhi_min"]:
        parts.append("近3年执行≥%s" % d["zhi_min"])
    return "、".join(parts) or "全部风险记录"
