# -*- coding: utf-8 -*-
"""风险指标查询、详情、报告与 PDF 导出（项目 11~14）。"""
import os
from pathlib import Path

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from ..models import RiskIndicator
from ..risk_calc import RISK_LEVEL_LABEL, build_advice, build_remark
from .common import (LEVEL_MAP, SORT_MAP, _has_filter, _page, _radar_data,
                     _risk_result, _risk_title)


# ------------------------------------------------------- 风险指标（项目 11~13）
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

    from .. import history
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
