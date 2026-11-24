# -*- coding: utf-8 -*-
"""模板上下文：向所有页面提供当前用户角色，供导航栏按权限显示菜单。"""
from .permission_decorator import role_of


def nav_context(request):
    """返回 user_role（guest/user/admin）与 is_admin 布尔值。"""
    role = role_of(getattr(request, "user", None))
    return {"user_role": role, "is_admin": role == "admin"}
