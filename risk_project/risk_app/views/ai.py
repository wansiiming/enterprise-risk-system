# -*- coding: utf-8 -*-
"""AI 大模型预估与本地 NLP 视图（项目 16~17）。"""
import json

from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..llm_predict import compare_companies, predict_risk
from ..models import RiskIndicator
from ..nlp_infer import analyze_text, service_status
from ..permission_decorator import api_login_required, login_required_custom
from .common import LEVEL_MAP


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
            from .. import history
            name = (obj.enterprise.firm_name if obj.enterprise else obj.name) or "未命名企业"
            history.record(request, "predict", "AI 预估：%s" % name, "/predict/", 1)
    return render(request, "predict.html", {"records": records, "q": q, "selected": selected})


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
            from .. import history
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
