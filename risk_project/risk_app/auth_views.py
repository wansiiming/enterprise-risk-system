# -*- coding: utf-8 -*-
"""认证视图（5 个，项目 8）：登录 / 退出 / 注册 / 个人中心 / 修改密码。

使用 Django 内置用户体系（auth_user）完成账号密码校验，
登录成功后写入 session；user_profile 扩展表保存角色与部门信息。
"""
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.shortcuts import redirect, render

from .models import UserProfile


def _get_or_create_profile(user):
    """取用户扩展信息，没有则补一条（普通用户角色）。"""
    profile = getattr(user, "profile", None)
    if profile is None:
        profile = UserProfile.objects.create(
            user=user, role="admin" if user.is_superuser else "user")
    return profile


def login_view(request):
    """登录页：校验用户名密码，支持“记住我”（7 天免登录）。"""
    next_url = request.GET.get("next") or request.POST.get("next") or "/"
    if request.user.is_authenticated:
        return redirect(next_url)

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_active:
            login(request, user)
            _get_or_create_profile(user)
            # 勾选“记住我”则 session 保存 7 天，否则浏览器关闭即失效
            request.session.set_expiry(7 * 24 * 3600 if request.POST.get("remember") else 0)
            return redirect(next_url)
        messages.error(request, "用户名或密码错误，或账号已被禁用。")

    return render(request, "login.html", {"next": next_url})


def logout_view(request):
    """退出登录并回到登录页。"""
    logout(request)
    return redirect("/login/")


def register_view(request):
    """注册：创建 auth_user 与 user_profile（默认普通用户角色）。"""
    if request.user.is_authenticated:
        return redirect("/")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        password2 = request.POST.get("password2", "")
        email = request.POST.get("email", "").strip()
        department = request.POST.get("department", "").strip()

        if not username or not password:
            messages.error(request, "用户名和密码不能为空。")
        elif len(password) < 6:
            messages.error(request, "密码长度至少 6 位。")
        elif password != password2:
            messages.error(request, "两次输入的密码不一致。")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "该用户名已存在。")
        else:
            user = User.objects.create_user(username=username, email=email, password=password)
            UserProfile.objects.create(user=user, role="user", department=department)
            login(request, user)
            return redirect("/")

    return render(request, "register.html")


def profile_view(request):
    """个人中心：展示账号信息，支持修改部门与联系电话。"""
    if not request.user.is_authenticated:
        return redirect("/login/?next=/profile/")
    profile = _get_or_create_profile(request.user)

    if request.method == "POST":
        profile.department = request.POST.get("department", "").strip()[:50]
        profile.phone = request.POST.get("phone", "").strip()[:20]
        profile.save(update_fields=["department", "phone"])
        messages.success(request, "个人资料已更新。")

    return render(request, "profile.html", {"profile": profile})


def reset_password_view(request):
    """修改密码：校验原密码，成功后保持登录状态。"""
    if not request.user.is_authenticated:
        return redirect("/login/?next=/password/")

    if request.method == "POST":
        old = request.POST.get("old_password", "")
        new = request.POST.get("new_password", "")
        new2 = request.POST.get("new_password2", "")
        if not request.user.check_password(old):
            messages.error(request, "原密码不正确。")
        elif len(new) < 6:
            messages.error(request, "新密码长度至少 6 位。")
        elif new != new2:
            messages.error(request, "两次输入的新密码不一致。")
        else:
            request.user.set_password(new)
            request.user.save()
            login(request, request.user)
            messages.success(request, "密码修改成功。")

    return render(request, "password.html")
