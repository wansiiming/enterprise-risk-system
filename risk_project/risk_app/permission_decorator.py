# -*- coding: utf-8 -*-
"""权限装饰器集合（5 个，项目 15）。

权限矩阵（与《系统设计说明书》5.2 节一致）：
    游客        → 可浏览首页与只读数据页面
    普通用户    → 额外可使用风险报告、AI 预估、本地 NLP 识别
    管理员      → 企业数据增删改查、用户账号管理、自定义后台

装饰器同时兼容 HTML 页面与 AJAX 接口：接口请求返回 JSON 401/403，
页面请求重定向登录页或渲染 403.html。
"""
from functools import wraps

from django.http import JsonResponse
from django.shortcuts import redirect, render


def _is_ajax(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _deny(request, message="权限不足"):
    if _is_ajax(request):
        return JsonResponse({"code": 403, "message": message}, status=403)
    return render(request, "403.html", status=403)


def role_of(user):
    """超级用户视为 admin，其余读取 user_profile.role（缺省 user）。"""
    if not getattr(user, "is_authenticated", False):
        return "guest"
    if user.is_superuser:
        return "admin"
    try:
        return user.profile.role or "user"
    except Exception:  # 扩展表没有记录时按普通用户处理
        return "user"


# 1. 登录校验（页面）
def login_required_custom(view_func):
    """未登录跳转 /login/?next=...，用于需要登录的业务页面。"""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/login/?next=" + request.get_full_path())
        return view_func(request, *args, **kwargs)

    return _wrapped


# 2. 登录校验（接口）
def api_login_required(view_func):
    """接口未登录一律返回 JSON 401，避免前端拿到登录页 HTML。"""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"code": 401, "message": "请先登录"}, status=401)
        return view_func(request, *args, **kwargs)

    return _wrapped


# 3. 角色校验
def role_required(*roles):
    """指定角色可访问，如 @role_required("admin", "user")。"""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("/login/?next=" + request.get_full_path())
            if role_of(request.user) in roles:
                return view_func(request, *args, **kwargs)
            return _deny(request)

        return _wrapped

    return decorator


# 4. 管理员
def admin_required(view_func):
    """管理端页面：登录 + admin 角色，否则 403。"""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/login/?next=" + request.get_full_path())
        if role_of(request.user) == "admin":
            return view_func(request, *args, **kwargs)
        return _deny(request, "该页面仅管理员可访问")

    return _wrapped


# 5. 本人或管理员
def owner_or_admin(field="user"):
    """只允许记录本人或管理员操作（如修改个人资料、删除自己创建的记录）。"""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, obj, *args, **kwargs):
            owner = getattr(obj, field, None)
            if request.user.is_authenticated and (
                    request.user.is_superuser or owner == request.user):
                return view_func(request, obj, *args, **kwargs)
            return _deny(request)

        return _wrapped

    return decorator
