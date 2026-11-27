# -*- coding: utf-8 -*-
"""三类可视化视图：企业信息、风险指标、两家 / 多公司指标对比（项目 12~13）。"""
import json

from django.db.models import Avg, Count, Q
from django.shortcuts import render

from ..models import Enterprise, RiskIndicator
from ..risk_calc import DIMENSIONS
from .common import LEVEL_MAP, STATUS_MAP, _level_stats, _score_bands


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

    from .. import history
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
        from ..permission_decorator import role_of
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
