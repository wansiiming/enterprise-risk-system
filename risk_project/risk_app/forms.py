# -*- coding: utf-8 -*-
"""表单定义：管理员新增 / 编辑企业时使用。"""
from django import forms

from .models import Enterprise


class EnterpriseForm(forms.ModelForm):
    """企业工商信息表单（只暴露模型映射的常用字段）。"""

    class Meta:
        model = Enterprise
        fields = ["firm_name", "usc_code", "legal_rep", "ope_status", "est_date",
                  "reg_cap", "reg_agency", "firm_category", "province", "city", "district"]
        widgets = {
            "est_date": forms.DateInput(attrs={"type": "date"}),
            "ope_status": forms.Select(choices=[
                ("1", "在营"), ("2", "注销"), ("3", "吊销"), ("4", "迁出"), ("5", "其他")]),
            "reg_cap": forms.NumberInput(attrs={"step": "0.000001"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "input")
