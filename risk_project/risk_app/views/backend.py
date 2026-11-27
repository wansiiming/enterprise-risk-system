# -*- coding: utf-8 -*-
"""自定义管理后台：企业增删改查、用户账号管理、403 页（项目 15）。"""
import uuid

from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..forms import EnterpriseForm
from ..models import Enterprise, RiskIndicator, UserProfile
from ..permission_decorator import admin_required
from .common import _level_stats, _page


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
