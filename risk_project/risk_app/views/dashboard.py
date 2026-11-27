# -*- coding: utf-8 -*-
"""首页看板与课堂小实验视图（项目 7）。"""
import json

from django.db.models import Avg, Count
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from ..models import Enterprise, RiskIndicator
from .common import LEVEL_MAP, STATUS_MAP, _level_stats, _score_bands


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
