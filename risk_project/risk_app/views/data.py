# -*- coding: utf-8 -*-
"""数据总表与企业信息视图（项目 9、10、15）。"""
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from ..models import Enterprise, RiskIndicator
from .common import (LEVEL_MAP, _data_title, _enterprise_title, _has_filter,
                     _page)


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
    from .. import history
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

    from .. import history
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
