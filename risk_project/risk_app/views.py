# -*- coding: utf-8 -*-
"""视图层（项目 7~17）。

覆盖：首页看板、数据总表、企业与风险查询、详情、三类可视化、
风险报告与 PDF、登录后的 AI 预估 / 本地 NLP、管理员后台。
"""
import json
import os
import uuid
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Avg, Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import EnterpriseForm
from .llm_predict import compare_companies, predict_risk
from .models import Enterprise, RiskIndicator, UserProfile
from .nlp_infer import analyze_text, service_status
from .permission_decorator import (admin_required, api_login_required,
                                   login_required_custom)
from .risk_calc import DIMENSIONS, RISK_LEVEL_LABEL, build_advice, build_remark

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


# --------------------------------------------------------------------------- 首页
def index(request):
    """首页看板：4 个统计卡片 + 3 张 ECharts 图 + TOP10。"""
    levels = _level_stats()
    level_data = [{"name": LEVEL_MAP.get(k, k or "未评级"), "value": v}
                  for k, v in levels.items()]

    status_rows = (Enterprise.objects.exclude(ope_status__isnull=True)
                   .exclude(ope_status="")
                   .values("ope_status").annotate(n=Count("id")).order_by("-n"))
    status_data = [{"name": STATUS_MAP.get(str(r["ope_status"]), str(r["ope_status"])),
                    "value": r["n"]} for r in status_rows]

    bands = _score_bands(RiskIndicator.objects.values_list("total_risk_score", flat=True))
    top10 = (RiskIndicator.objects.select_related("enterprise")
             .order_by("-total_risk_score")[:10])
    ctx = {
        "now": timezone.localtime(),
        "ent_total": Enterprise.objects.count(),
        "risk_total": RiskIndicator.objects.count(),
        "high_total": levels.get("high", 0),
        "medium_total": levels.get("medium", 0),
        "low_total": levels.get("low", 0),
        "avg_score": round(float(RiskIndicator.objects.aggregate(v=Avg("total_risk_score"))["v"] or 0), 2),
        "level_json": json.dumps(level_data, ensure_ascii=False),
        "status_json": json.dumps(status_data, ensure_ascii=False),
        "band_json": json.dumps(bands),
        "top10": top10,
    }
    return render(request, "index.html", ctx)


def time(request):
    """当前时间页（课堂小实验）。"""
    return render(request, "time.html", {"now": timezone.localtime()})


def hello(request):
    """示例视图（课堂小实验）：验证路由与视图是否打通。"""
    html = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Hello - 企业风险评估系统</title>
<style>
  body{margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;
       font-family:"Microsoft YaHei",sans-serif;background:#f6f8fb;color:#1f3b73}
  h1{font-size:42px;margin:0 0 16px}
  p{font-size:16px;color:#4a5568;margin:0 0 8px}
  .tag{font-size:13px;color:#8a94a6}
</style></head>
<body>
  <h1>Hello，王子鸣</h1>
  <p>企业风险评估系统 · 路由与视图测试成功</p>
  <p class="tag">URL: /hello/&nbsp;&nbsp;|&nbsp;&nbsp;View: risk_app.views.hello&nbsp;&nbsp;|&nbsp;&nbsp;HTTP 200</p>
</body></html>"""
    return HttpResponse(html, content_type="text/html; charset=utf-8")


# --------------------------------------------------------------- 数据总表（项目 9）
def data_list(request):
    """企业 + 风险数据总表：8 个条件任意组合（企业与风险两表联查）。"""
    cond = {
        "q": request.GET.get("q", "").strip(),
        "status": request.GET.get("status", "").strip(),
        "level": request.GET.get("level", "").strip(),
        "type": request.GET.get("type", "").strip(),
        "score_min": request.GET.get("score_min", "").strip(),
        "score_max": request.GET.get("score_max", "").strip(),
        "cap_min": request.GET.get("cap_min", "").strip(),
        "cap_max": request.GET.get("cap_max", "").strip(),
    }
    qs = RiskIndicator.objects.select_related("enterprise")
    if cond["q"]:
        qs = qs.filter(Q(name__icontains=cond["q"]) | Q(f_ren__icontains=cond["q"])
                       | Q(enterprise__firm_name__icontains=cond["q"])
                       | Q(enterprise__usc_code__icontains=cond["q"])
                       | Q(enterprise__legal_rep__icontains=cond["q"]))
    if cond["status"]:
        qs = qs.filter(enterprise__ope_status=cond["status"])
    if cond["level"] in LEVEL_MAP:
        qs = qs.filter(risk_level=cond["level"])
    if cond["type"]:
        qs = qs.filter(qiye_type=cond["type"])
    for key, lookup in (("score_min", "gte"), ("score_max", "lte")):
        if cond[key]:
            try:
                qs = qs.filter(**{"total_risk_score__" + lookup: float(cond[key])})
            except ValueError:
                messages.warning(request, "综合得分区间不是有效数字。")
    for key, lookup in (("cap_min", "gte"), ("cap_max", "lte")):
        if cond[key]:
            try:
                qs = qs.filter(**{"enterprise__reg_cap__" + lookup: float(cond[key])})
            except ValueError:
                messages.warning(request, "注册资本区间不是有效数字。")

    qs = qs.order_by("-total_risk_score", "id")
    page_obj, size = _page(qs, request)
    total = page_obj.paginator.count

    types = (RiskIndicator.objects.exclude(qiye_type__isnull=True)
             .exclude(qiye_type="").values_list("qiye_type", flat=True).distinct().order_by("qiye_type"))
    from . import history
    if _has_filter(cond):
        history.record(request, "data", "数据总表：%s" % _data_title(cond),
                       "/data/", total)
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("size", None)
    return render(request, "data_list.html", {
        "page_obj": page_obj, "cond": cond, "q": cond["q"], "size": size,
        "total": total, "types": types, "base_query": params.urlencode()})


# --------------------------------------------------------- 企业信息（项目 10、15）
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


def enterprise_list(request):
    """企业信息：名称 / 信用代码 / 法人 / 状态 / 注册资本区间 / 成立日期区间，任意组合。"""
    cond = {
        "q": request.GET.get("q", "").strip(),
        "usc": request.GET.get("usc", "").strip(),
        "legal": request.GET.get("legal", "").strip(),
        "status": request.GET.get("status", "").strip(),
        "cap_min": request.GET.get("cap_min", "").strip(),
        "cap_max": request.GET.get("cap_max", "").strip(),
        "date_from": request.GET.get("date_from", "").strip(),
        "date_to": request.GET.get("date_to", "").strip(),
    }
    sort = request.GET.get("sort", "-est_date")
    if sort not in ("-est_date", "est_date", "-reg_cap", "reg_cap", "firm_name"):
        sort = "-est_date"

    qs = Enterprise.objects.all()
    if cond["q"]:
        qs = qs.filter(Q(firm_name__icontains=cond["q"]) | Q(usc_code__icontains=cond["q"])
                       | Q(legal_rep__icontains=cond["q"]))
    if cond["usc"]:
        qs = qs.filter(usc_code__icontains=cond["usc"])
    if cond["legal"]:
        qs = qs.filter(legal_rep__icontains=cond["legal"])
    if cond["status"]:
        qs = qs.filter(ope_status=cond["status"])
    if cond["cap_min"]:
        try:
            qs = qs.filter(reg_cap__gte=float(cond["cap_min"]))
        except ValueError:
            messages.warning(request, "注册资本下限不是有效数字。")
    if cond["cap_max"]:
        try:
            qs = qs.filter(reg_cap__lte=float(cond["cap_max"]))
        except ValueError:
            messages.warning(request, "注册资本上限不是有效数字。")
    if cond["date_from"]:
        qs = qs.filter(est_date__gte=cond["date_from"])
    if cond["date_to"]:
        qs = qs.filter(est_date__lte=cond["date_to"])

    qs = qs.order_by(sort)
    page_obj, size = _page(qs, request)
    total = page_obj.paginator.count

    from . import history
    if _has_filter(cond):
        history.record(request, "enterprise", _enterprise_title(cond), "/enterprise/", total)

    params = request.GET.copy()
    params.pop("page", None)
    params.pop("size", None)
    return render(request, "enterprise_list.html", {
        "page_obj": page_obj, "cond": cond, "q": cond["q"], "status": cond["status"],
        "sort": sort, "size": size, "total": total, "base_query": params.urlencode(),
    })



def enterprise_detail(request, pk):
    """企业详情：工商字段 + 关联风险记录。"""
    obj = get_object_or_404(Enterprise, pk=pk)
    risk = RiskIndicator.objects.filter(enterprise_id=pk).first()
    return render(request, "enterprise_detail.html", {"obj": obj, "risk": risk})


# ------------------------------------------------------- 风险指标（项目 11~13）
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


def risk_list(request):
    """风险指标：名称 / 等级 / 企业类型 / 得分区间 / 裁判与执行阈值，任意组合。"""
    cond = {
        "q": request.GET.get("q", "").strip(),
        "level": request.GET.get("level", "").strip(),
        "type": request.GET.get("type", "").strip(),
        "score_min": request.GET.get("score_min", "").strip(),
        "score_max": request.GET.get("score_max", "").strip(),
        "cai_min": request.GET.get("cai_min", "").strip(),
        "zhi_min": request.GET.get("zhi_min", "").strip(),
    }
    sort = request.GET.get("sort", "score_desc")
    if sort not in SORT_MAP:
        sort = "score_desc"

    qs = RiskIndicator.objects.select_related("enterprise")
    if cond["q"]:
        qs = qs.filter(Q(name__icontains=cond["q"]) | Q(f_ren__icontains=cond["q"]))
    if cond["level"] in LEVEL_MAP:
        qs = qs.filter(risk_level=cond["level"])
    if cond["type"]:
        qs = qs.filter(qiye_type=cond["type"])
    for key, lookup in (("score_min", "gte"), ("score_max", "lte")):
        if cond[key]:
            try:
                qs = qs.filter(**{"total_risk_score__" + lookup: float(cond[key])})
            except ValueError:
                messages.warning(request, "综合得分区间不是有效数字。")
    if cond["cai_min"]:
        try:
            qs = qs.filter(cai_3__gte=int(float(cond["cai_min"])))
        except ValueError:
            messages.warning(request, "裁判次数阈值不是有效数字。")
    if cond["zhi_min"]:
        try:
            qs = qs.filter(zhi_3__gte=int(float(cond["zhi_min"])))
        except ValueError:
            messages.warning(request, "被执行次数阈值不是有效数字。")

    qs = qs.order_by(SORT_MAP[sort], "id")
    page_obj, size = _page(qs, request)
    total = page_obj.paginator.count

    from . import history
    if _has_filter(cond):
        history.record(request, "risk", _risk_title(cond), "/risk/", total)

    types = (RiskIndicator.objects.exclude(qiye_type__isnull=True)
             .exclude(qiye_type="").values_list("qiye_type", flat=True).distinct().order_by("qiye_type"))
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("size", None)
    return render(request, "risk_list.html", {
        "page_obj": page_obj, "cond": cond, "q": cond["q"], "level": cond["level"],
        "qtype": cond["type"], "score_min": cond["score_min"], "score_max": cond["score_max"],
        "cai_min": cond["cai_min"], "zhi_min": cond["zhi_min"], "sort": sort,
        "size": size, "total": total, "types": types, "base_query": params.urlencode(),
    })


def risk_detail(request, pk):
    """风险详情：12 项指标 + 四维得分 + 雷达图 + 关联企业。"""
    obj = get_object_or_404(RiskIndicator, pk=pk)
    ent = obj.enterprise
    result = _risk_result(obj)
    return render(request, "risk_detail.html", {
        "obj": obj, "ent": ent, "result": result,
        "radar_json": _radar_data(obj),
        "advice": build_advice(result)})


# ------------------------------------------------------------ 可视化（项目 12~13）
def chart_enterprise(request):
    """企业信息可视化：注册资本 TOP10、成立年份分布、经营状态分布。"""
    top_cap = list(Enterprise.objects.exclude(reg_cap__isnull=True)
                   .order_by("-reg_cap")[:10])
    cap_data = [[(e.firm_name or "—")[:14], float(e.reg_cap or 0)] for e in top_cap]

    years = {}
    for d in Enterprise.objects.exclude(est_date__isnull=True).values_list("est_date", flat=True):
        years[d.year] = years.get(d.year, 0) + 1
    recent_years = sorted(y for y in years if y >= 2000)
    year_data = [[str(y), years[y]] for y in recent_years]

    status_rows = (Enterprise.objects.exclude(ope_status__isnull=True).exclude(ope_status="")
                   .values("ope_status").annotate(n=Count("id")).order_by("-n"))
    status_data = [{"name": STATUS_MAP.get(str(r["ope_status"]), str(r["ope_status"])),
                    "value": r["n"]} for r in status_rows]

    return render(request, "chart_enterprise.html", {
        "cap_json": json.dumps(cap_data, ensure_ascii=False),
        "year_json": json.dumps(year_data, ensure_ascii=False),
        "status_json": json.dumps(status_data, ensure_ascii=False),
        "ent_total": Enterprise.objects.count(),
    })


def chart_risk(request):
    """风险指标可视化：等级分布、得分段、四维平均分、12 项指标年度合计。"""
    levels = _level_stats()
    level_data = [{"name": LEVEL_MAP.get(k, k or "未评级"), "value": v}
                  for k, v in levels.items()]
    bands = _score_bands(RiskIndicator.objects.values_list("total_risk_score", flat=True))

    agg = RiskIndicator.objects.aggregate(
        f=Avg("financial_score"), o=Avg("operation_score"),
        l=Avg("legal_score"), r=Avg("relation_score"))
    dim_data = [round(float(agg["f"] or 0), 2), round(float(agg["o"] or 0), 2),
                round(float(agg["l"] or 0), 2), round(float(agg["r"] or 0), 2)]

    yearly = RiskIndicator.objects.aggregate(
        c1=Avg("cai_1"), c2=Avg("cai_2"), c3=Avg("cai_3"),
        s1=Avg("s_an_1"), s2=Avg("s_an_2"), s3=Avg("s_an_3"),
        l1=Avg("li_an_1"), l2=Avg("li_an_2"), l3=Avg("li_an_3"),
        z1=Avg("zhi_1"), z2=Avg("zhi_2"), z3=Avg("zhi_3"))
    indicator_data = {
        "裁判": [round(float(yearly[k] or 0), 2) for k in ("c1", "c2", "c3")],
        "立案": [round(float(yearly[k] or 0), 2) for k in ("s1", "s2", "s3")],
        "被立案": [round(float(yearly[k] or 0), 2) for k in ("l1", "l2", "l3")],
        "被执行": [round(float(yearly[k] or 0), 2) for k in ("z1", "z2", "z3")],
    }

    return render(request, "chart_risk.html", {
        "level_json": json.dumps(level_data, ensure_ascii=False),
        "band_json": json.dumps(bands),
        "dim_json": json.dumps(dim_data),
        "indicator_json": json.dumps(indicator_data, ensure_ascii=False),
        "risk_total": RiskIndicator.objects.count(),
    })


def chart_compare(request):
    """指标对比：两家精细对比 + 多公司批量对比（最多 100 家）。"""
    # ---------------- 两家对比
    candidates = (RiskIndicator.objects.select_related("enterprise")
                  .order_by("id")[:50])
    ids = [str(r.id) for r in candidates]
    id1 = request.GET.get("id1") or (ids[0] if ids else "")
    id2 = request.GET.get("id2") or (ids[1] if len(ids) > 1 else id1)

    def _fetch(rid):
        try:
            return RiskIndicator.objects.select_related("enterprise").filter(id=rid).first()
        except (TypeError, ValueError):
            return None

    r1, r2 = _fetch(id1), _fetch(id2)
    r1 = r1 or RiskIndicator.objects.select_related("enterprise").first()
    r2 = r2 or r1

    def _name(obj):
        return (obj.enterprise.firm_name if obj and obj.enterprise else
                (obj.name if obj else "—"))

    compare = {
        "name1": _name(r1), "name2": _name(r2),
        "dim1": [float(getattr(r1, f"{k}_score", 0) or 0) for k in DIMENSIONS],
        "dim2": [float(getattr(r2, f"{k}_score", 0) or 0) for k in DIMENSIONS],
        "total1": float(getattr(r1, "total_risk_score", 0) or 0),
        "total2": float(getattr(r2, "total_risk_score", 0) or 0),
    }
    indicators = []
    for label, keys in (("裁判次数", ["cai_1", "cai_2", "cai_3"]),
                        ("立案数", ["s_an_1", "s_an_2", "s_an_3"]),
                        ("被立案数", ["li_an_1", "li_an_2", "li_an_3"]),
                        ("被执行数", ["zhi_1", "zhi_2", "zhi_3"])):
        indicators.append({
            "label": label,
            "v1": [int(getattr(r1, k, 0) or 0) for k in keys],
            "v2": [int(getattr(r2, k, 0) or 0) for k in keys],
        })

    # ---------------- 多公司对比（最多 100 家）
    mcond = {
        "q": request.GET.get("mq", "").strip(),
        "status": request.GET.get("mstatus", "").strip(),
        "level": request.GET.get("mlevel", "").strip(),
        "type": request.GET.get("mtype", "").strip(),
        "score_min": request.GET.get("mscore_min", "").strip(),
        "score_max": request.GET.get("mscore_max", "").strip(),
        "cap_min": request.GET.get("mcap_min", "").strip(),
        "cap_max": request.GET.get("mcap_max", "").strip(),
    }
    mqs = RiskIndicator.objects.select_related("enterprise")
    if mcond["q"]:
        mqs = mqs.filter(Q(name__icontains=mcond["q"]) | Q(f_ren__icontains=mcond["q"])
                         | Q(enterprise__firm_name__icontains=mcond["q"]))
    if mcond["status"]:
        mqs = mqs.filter(enterprise__ope_status=mcond["status"])
    if mcond["level"] in LEVEL_MAP:
        mqs = mqs.filter(risk_level=mcond["level"])
    if mcond["type"]:
        mqs = mqs.filter(qiye_type=mcond["type"])
    for key, lookup in (("score_min", "gte"), ("score_max", "lte")):
        if mcond[key]:
            try:
                mqs = mqs.filter(**{"total_risk_score__" + lookup: float(mcond[key])})
            except ValueError:
                pass
    for key, lookup in (("cap_min", "gte"), ("cap_max", "lte")):
        if mcond[key]:
            try:
                mqs = mqs.filter(**{"enterprise__reg_cap__" + lookup: float(mcond[key])})
            except ValueError:
                pass

    mtotal = mqs.count()
    pool = list(mqs.order_by("-total_risk_score", "id")[:100])
    mtypes = (RiskIndicator.objects.exclude(qiye_type__isnull=True)
              .exclude(qiye_type="").values_list("qiye_type", flat=True).distinct().order_by("qiye_type"))

    sel_ids = []
    for raw in request.GET.getlist("sel"):
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value not in sel_ids and len(sel_ids) < 100:
            sel_ids.append(value)

    action = request.GET.get("action", "")
    if action not in ("filter", "compare", "two"):
        action = "compare" if sel_ids else "filter"

    rows = []
    if action == "compare" and sel_ids:
        selected = list(RiskIndicator.objects.select_related("enterprise").filter(id__in=sel_ids))
        selected.sort(key=lambda r: float(r.total_risk_score or 0))
        for r in selected:
            name = (r.enterprise.firm_name if r.enterprise else r.name) or "未命名企业"
            rows.append({
                "id": r.id, "name": name,
                "enterprise_id": r.enterprise.id if r.enterprise else "",
                "total": float(r.total_risk_score or 0),
                "financial": float(r.financial_score or 0),
                "operation": float(r.operation_score or 0),
                "legal": float(r.legal_score or 0),
                "relation": float(r.relation_score or 0),
                "level": r.risk_level or "high",
                "level_text": LEVEL_MAP.get(r.risk_level or "", "—"),
            })

    multi_data = {
        "names": [x["name"][:18] for x in rows],
        "totals": [x["total"] for x in rows],
        "levels": [x["level"] for x in rows],
        "ids": [x["id"] for x in rows],
    }
    avg_score = round(sum(x["total"] for x in rows) / len(rows), 2) if rows else 0

    from . import history
    footprint_id = None
    ai_snapshot = None
    if action == "two" and r1 and r2:
        history.record(request, "compare",
                       "两家对比：%s vs %s" % (_name(r1), _name(r2)),
                       "/chart/compare/", 2)
    elif action == "compare" and rows:
        footprint_id = history.record(
            request, "compare_multi", "多公司对比：%d 家企业" % len(rows),
            "/chart/compare/", len(rows), extra={"rows": rows})

    snap = request.GET.get("snap")
    if snap and getattr(request.user, "is_authenticated", False):
        item = history.get_footprint(snap)
        from .permission_decorator import role_of
        if item and (item["user_id"] == request.user.id or role_of(request.user) == "admin"):
            ai_snapshot = (item["extra"] or {}).get("ai")

    return render(request, "chart_compare.html", {
        "candidates": candidates, "id1": r1.id if r1 else "", "id2": r2.id if r2 else "",
        "compare_data": compare, "compare_name1": compare["name1"],
        "compare_name2": compare["name2"],
        "indicators": indicators, "r1": r1, "r2": r2,
        "mcond": mcond, "pool": pool, "mtotal": mtotal, "mtypes": mtypes,
        "sel_ids": sel_ids, "sel_ids_json": json.dumps(sel_ids),
        "rows": rows, "multi_data": multi_data, "action": action,
        "avg_score": avg_score, "footprint_id": footprint_id,
        "ai_snapshot": ai_snapshot,
        "high_count": sum(1 for x in rows if x["level"] == "high"),
    })


# --------------------------------------------------------- 风险报告（项目 14）
def risk_report(request, pk):
    """企业风险报告：评分、指标、结论与整改建议。"""
    obj = get_object_or_404(RiskIndicator, pk=pk)
    ent = obj.enterprise
    result = _risk_result(obj)
    return render(request, "report.html", {
        "obj": obj, "ent": ent, "result": result,
        "advice": build_advice(result),
        "remark": obj.remark or build_remark(result),
        "now": timezone.localtime(),
    })


PDF_FONT_PATH = Path(os.environ.get("PDF_FONT_PATH", r"C:\Windows\Fonts\simhei.ttf"))


def report_pdf(request, pk):
    """导出风险报告 PDF（fpdf2 + 系统黑体，支持中文）。"""
    from fpdf import FPDF

    obj = get_object_or_404(RiskIndicator, pk=pk)
    ent = obj.enterprise
    result = _risk_result(obj)
    advice = build_advice(result)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    if not PDF_FONT_PATH.exists():
        return HttpResponse("服务器缺少中文字体，无法导出 PDF。", status=500)
    pdf.add_font("SimHei", "", str(PDF_FONT_PATH))

    pdf.set_font("SimHei", size=18)
    pdf.cell(0, 12, "企业风险评估报告", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("SimHei", size=9)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 6, f"报告编号：R-{obj.id}    生成时间：{timezone.localtime():%Y-%m-%d %H:%M}",
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

    def section(title):
        pdf.set_font("SimHei", size=12)
        pdf.set_fill_color(234, 241, 255)
        pdf.cell(0, 8, f"  {title}", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    def kv_row(left, right):
        pdf.set_font("SimHei", size=9)
        pdf.cell(93, 7, left, border=1)
        pdf.cell(93, 7, right, border=1, new_x="LMARGIN", new_y="NEXT")

    section("一、企业基本信息")
    # 企业名称单独占一行，避免长名称压到右侧单元格
    pdf.set_font("SimHei", size=9)
    pdf.cell(186, 7, f"企业名称：{(ent.firm_name if ent else obj.name) or '—'}", border=1,
             new_x="LMARGIN", new_y="NEXT")
    kv_row(f"信用代码：{(ent.usc_code if ent else '—') or '—'}",
           f"法定代表人：{(ent.legal_rep if ent else obj.f_ren) or '—'}")
    kv_row(f"经营状态：{ent.status_text if ent else '—'}",
           f"成立日期：{ent.est_date if ent and ent.est_date else '—'}")
    capital = ent.reg_cap if ent and ent.reg_cap is not None else obj.zhuce_money
    cap_text = f"{float(capital):.2f}".rstrip("0").rstrip(".") + " 万元" if capital is not None else "—"
    kv_row(f"注册资本：{cap_text}",
           f"企业类型：{(obj.qiye_type if obj.qiye_type else '—') or '—'}")
    pdf.ln(3)

    section("二、风险评分结果")
    pdf.set_font("SimHei", size=10)
    pdf.cell(37, 12, "财务维度", border=1, align="C")
    pdf.cell(37, 12, "经营维度", border=1, align="C")
    pdf.cell(37, 12, "法律维度", border=1, align="C")
    pdf.cell(37, 12, "关联维度", border=1, align="C")
    pdf.cell(38, 12, "综合得分", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(37, 10, f"{result['financial']:.2f}", border=1, align="C")
    pdf.cell(37, 10, f"{result['operation']:.2f}", border=1, align="C")
    pdf.cell(37, 10, f"{result['legal']:.2f}", border=1, align="C")
    pdf.cell(37, 10, f"{result['relation']:.2f}", border=1, align="C")
    pdf.cell(38, 10, f"{result['total']:.2f}", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("SimHei", size=10)
    pdf.cell(0, 8, f"风险等级：{RISK_LEVEL_LABEL[result['level']]}    "
                   f"评分说明：{obj.remark or '—'}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    section("三、近三年风险指标（次）")
    pdf.set_font("SimHei", size=9)
    header = ["指标", "近 1 年", "近 2 年", "近 3 年"]
    widths = [66, 40, 40, 40]
    for w, h in zip(widths, header):
        pdf.cell(w, 8, h, border=1, align="C")
    pdf.ln()
    for label, keys in (("裁判次数", ["cai_1", "cai_2", "cai_3"]),
                        ("立案数", ["s_an_1", "s_an_2", "s_an_3"]),
                        ("被立案数", ["li_an_1", "li_an_2", "li_an_3"]),
                        ("被执行数", ["zhi_1", "zhi_2", "zhi_3"])):
        pdf.cell(widths[0], 7, label, border=1)
        for w, k in zip(widths[1:], keys):
            pdf.cell(w, 7, str(getattr(obj, k) or 0), border=1, align="C")
        pdf.ln()
    pdf.ln(3)

    section("四、风险结论与整改建议")
    pdf.set_font("SimHei", size=9)
    for index, text in enumerate(advice, 1):
        pdf.multi_cell(0, 6.5, f"{index}. {text}")
        pdf.ln(1)
    pdf.ln(2)
    pdf.set_font("SimHei", size=8)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 5, "说明：本报告由企业风险评估系统依据近三年司法、经营、监管与关联数据"
                         "自动生成，评分口径为四维各 25 分、综合 100 分，仅供内部参考。")

    filename = f"risk_report_{obj.id}.pdf"
    response = HttpResponse(bytes(pdf.output()), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# ------------------------------------------------------- AI 预估（项目 16）
@login_required_custom
def predict_page(request):
    """AI 风险预估页：选择一条风险记录，调用大模型生成分析。"""
    q = request.GET.get("q", "").strip()
    qs = RiskIndicator.objects.select_related("enterprise").order_by("-total_risk_score")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(f_ren__icontains=q))
    records = qs[:30]
    selected = request.GET.get("record")
    if selected:
        try:
            obj = RiskIndicator.objects.select_related("enterprise").filter(id=int(selected)).first()
        except (TypeError, ValueError):
            obj = None
        if obj:
            from . import history
            name = (obj.enterprise.firm_name if obj.enterprise else obj.name) or "未命名企业"
            history.record(request, "predict", "AI 预估：%s" % name, "/predict/", 1)
    return render(request, "predict.html", {"records": records, "q": q, "selected": selected})


# ------------------------------------------ 我的足迹（个性化模块，操作留痕）
@login_required_custom
def footprints_page(request):
    """我的足迹：查询、对比、AI 预估的操作记录；普通用户看自己，管理员看全部。"""
    from . import history
    from .permission_decorator import role_of

    is_admin = role_of(request.user) == "admin"
    username = request.GET.get("username", "").strip()
    module = request.GET.get("module", "")
    try:
        page = int(request.GET.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    records, page_obj, users = history.list_footprints(
        request.user, is_admin=is_admin, username=username, module=module, page=page)
    return render(request, "footprints.html", {
        "records": records, "page_obj": page_obj, "users": users,
        "username": username, "module": module, "is_admin": is_admin,
        "modules": history.MODULES,
    })


@login_required_custom
@require_POST
def footprint_delete(request, footprint_id):
    """删除一条足迹：本人或管理员。"""
    from . import history
    from .permission_decorator import role_of

    ok = history.delete_footprint(footprint_id, request.user,
                                  is_admin=role_of(request.user) == "admin")
    if ok:
        messages.success(request, "已删除该条足迹。")
    else:
        messages.warning(request, "记录不存在或无权删除。")
    return redirect("/footprints/")


@login_required_custom
@require_POST
def footprint_clear(request):
    """清空本人的足迹。"""
    from . import history

    count = history.clear_footprints(request.user)
    messages.success(request, "已清空本人 %d 条足迹。" % count)
    return redirect("/footprints/")


@api_login_required
@require_POST
def predict_api(request):
    """AI 预估接口：POST JSON {record_id, provider}，返回大模型或本地规则分析结果。

    provider=cloud 云端模型；local 本地 Ollama 模型；both 同时调用两者做对比。
    """
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except ValueError:
        return JsonResponse({"code": 400, "message": "请求体不是合法 JSON"}, status=400)

    record_id = payload.get("record_id")
    provider = (payload.get("provider") or "cloud").strip()
    if provider not in ("cloud", "local", "both"):
        provider = "cloud"
    obj = RiskIndicator.objects.select_related("enterprise").filter(id=record_id).first()
    if obj is None:
        return JsonResponse({"code": 404, "message": "风险记录不存在"}, status=404)

    started = timezone.now()
    enterprise_name = (obj.enterprise.firm_name if obj.enterprise else obj.name)

    if provider == "both":
        results = {}
        for name in ("cloud", "local"):
            t0 = timezone.now()
            item = predict_risk(obj.enterprise, obj, provider=name)
            item["elapsed"] = round((timezone.now() - t0).total_seconds(), 2)
            results[name] = item
        return JsonResponse({"code": 0, "data": {
            "record_id": obj.id, "enterprise": enterprise_name, "both": True,
            "results": results,
            "elapsed": round((timezone.now() - started).total_seconds(), 2),
        }})

    result = predict_risk(obj.enterprise, obj, provider=provider)
    result["record_id"] = obj.id
    result["enterprise"] = enterprise_name
    result["elapsed"] = round((timezone.now() - started).total_seconds(), 2)
    return JsonResponse({"code": 0, "data": result})


# ------------------------------------------------------- 多公司对比 AI 评价
@api_login_required
@require_POST
def compare_ai_api(request):
    """POST JSON {ids: [...], provider}，返回对大模型的多公司总结与筛选建议。"""
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except ValueError:
        return JsonResponse({"code": 400, "message": "请求体不是合法 JSON"}, status=400)

    ids = payload.get("ids") or []
    if not isinstance(ids, list):
        return JsonResponse({"code": 400, "message": "ids 必须是数组"}, status=400)
    clean = []
    for raw in ids:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value not in clean and len(clean) < 100:
            clean.append(value)
    if not clean:
        return JsonResponse({"code": 400, "message": "请先选择要对比的企业"}, status=400)

    provider = (payload.get("provider") or "cloud").strip()
    if provider not in ("cloud", "local"):
        provider = "cloud"

    rows = []
    for r in RiskIndicator.objects.select_related("enterprise").filter(id__in=clean):
        name = (r.enterprise.firm_name if r.enterprise else r.name) or "未命名企业"
        rows.append({
            "name": name,
            "total": float(r.total_risk_score or 0),
            "dims": {
                "financial": float(r.financial_score or 0),
                "operation": float(r.operation_score or 0),
                "legal": float(r.legal_score or 0),
                "relation": float(r.relation_score or 0),
            },
            "level_text": LEVEL_MAP.get(r.risk_level or "", "—"),
        })
    rows.sort(key=lambda x: x["total"])

    started = timezone.now()
    result = compare_companies(rows, provider=provider)
    result["count"] = len(rows)
    result["elapsed"] = round((timezone.now() - started).total_seconds(), 2)

    history_id = payload.get("history_id")
    if history_id:
        try:
            from . import history
            history.update_extra(int(history_id), {"ai": result})
        except (TypeError, ValueError):
            pass
    return JsonResponse({"code": 0, "data": result})


# ------------------------------------------------------- 本地 NLP（项目 17）
@login_required_custom
def model_show(request):
    """本地 NLP 模型交互页，展示微服务运行状态。"""
    return render(request, "model_show.html", {"service": service_status()})


@api_login_required
@require_POST
def model_analyze_api(request):
    """NLP 识别接口：POST JSON {text}，返回风险标签与关键词。"""
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except ValueError:
        return JsonResponse({"code": 400, "message": "请求体不是合法 JSON"}, status=400)

    text = str(payload.get("text") or "").strip()
    if len(text) > 600:
        return JsonResponse({"code": 400, "message": "文本过长，请控制在 600 字以内"}, status=400)

    result = analyze_text(text)
    if result.get("code") != 0:
        return JsonResponse(result, status=400)
    result["record"] = {"length": len(text)}
    return JsonResponse({"code": 0, "data": result})


# ------------------------------------------------- 管理员后台（项目 15）
@admin_required
def admin_dashboard(request):
    """自定义管理后台：统计概览 + 企业数据增删改查入口。"""
    q = request.GET.get("q", "").strip()
    qs = Enterprise.objects.all().order_by("-est_date")
    if q:
        qs = qs.filter(Q(firm_name__icontains=q) | Q(usc_code__icontains=q)
                       | Q(legal_rep__icontains=q))
    page_obj, size = _page(qs, request, 10)
    levels = _level_stats()
    return render(request, "admin_backend.html", {
        "page_obj": page_obj, "q": q, "size": size, "total": qs.count(),
        "ent_total": Enterprise.objects.count(),
        "risk_total": RiskIndicator.objects.count(),
        "user_total": User.objects.count(),
        "levels": {
            "high": levels.get("high", 0),
            "medium": levels.get("medium", 0),
            "low": levels.get("low", 0),
        },
    })


@admin_required
def enterprise_add(request):
    """新增企业（管理员）。"""
    form = EnterpriseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.id = str(uuid.uuid4())
        obj.is_history = 0
        obj.save()
        messages.success(request, f"企业「{obj.firm_name}」已新增。")
        return redirect("/admin/backend/")
    return render(request, "enterprise_form.html", {"form": form, "mode": "add"})


@admin_required
def enterprise_edit(request, pk):
    """编辑企业（管理员，仅更新模型映射的工商字段）。"""
    obj = get_object_or_404(Enterprise, pk=pk)
    form = EnterpriseForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "企业信息已更新。")
        return redirect("/admin/backend/")
    return render(request, "enterprise_form.html", {"form": form, "mode": "edit", "obj": obj})


@admin_required
@require_POST
def enterprise_delete(request, pk):
    """删除企业及其关联风险记录（管理员）。"""
    obj = get_object_or_404(Enterprise, pk=pk)
    name = obj.firm_name
    RiskIndicator.objects.filter(enterprise_id=pk).delete()
    obj.delete()
    messages.success(request, f"企业「{name}」及其风险记录已删除。")
    return redirect("/admin/backend/")


@admin_required
def admin_users(request):
    """用户账号管理：列表 + 新增普通用户 + 启用/禁用 + 角色调整。"""
    users = User.objects.select_related().order_by("-date_joined")
    rows = []
    for user in users:
        profile = getattr(user, "profile", None)
        rows.append({
            "user": user,
            "role": "admin" if user.is_superuser else getattr(profile, "role", "user"),
            "department": getattr(profile, "department", "") or "—",
            "phone": getattr(profile, "phone", "") or "—",
        })
    return render(request, "admin_users.html", {"rows": rows, "manager_id": request.user.id})


@admin_required
@require_POST
def admin_user_create(request):
    """新增用户：用户名、密码、角色（普通用户 / 管理员）。"""
    username = request.POST.get("username", "").strip()
    password = request.POST.get("password", "")
    role = request.POST.get("role", "user")
    if role not in ("user", "admin"):
        role = "user"

    if not username or len(password) < 6:
        messages.error(request, "用户名不能为空，密码至少 6 位。")
    elif User.objects.filter(username=username).exists():
        messages.error(request, "用户名已存在。")
    else:
        user = User.objects.create_user(username=username, password=password)
        if role == "admin":
            user.is_staff = True
            user.save(update_fields=["is_staff"])
        UserProfile.objects.create(user=user, role=role)
        messages.success(request, f"用户 {username} 已创建（角色：{role}）。")
    return redirect("/admin/backend/users/")


@admin_required
@require_POST
def admin_user_toggle(request, user_id):
    """启用 / 禁用账号（不能操作自己）。"""
    user = get_object_or_404(User, pk=user_id)
    if user.id == request.user.id:
        messages.error(request, "不能禁用当前登录账号。")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"用户 {user.username} 已{'启用' if user.is_active else '禁用'}。")
    return redirect("/admin/backend/users/")


def page_403(request):
    """统一的 403 提示页。"""
    return render(request, "403.html", status=403)
