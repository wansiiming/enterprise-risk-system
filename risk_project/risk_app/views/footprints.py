# -*- coding: utf-8 -*-
"""我的足迹视图：查询 / 对比 / AI 预估的操作留痕（个性化模块）。"""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..permission_decorator import login_required_custom


# ------------------------------------------ 我的足迹（个性化模块，操作留痕）
@login_required_custom
def footprints_page(request):
    """我的足迹：查询、对比、AI 预估的操作记录；普通用户看自己，管理员看全部。"""
    from .. import history
    from ..permission_decorator import role_of

    is_admin = role_of(request.user) == "admin"
    username = request.GET.get("username", "").strip()
    module = request.GET.get("module", "")
    try:
        page = int(request.GET.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    records, page_obj, users = history.list_footprints(
        request.user, is_admin=is_admin, username=username, module=module, page=page)
    return render(request, "footprints.html", {
        "records": records, "page_obj": page_obj, "users": users,
        "username": username, "module": module, "is_admin": is_admin,
        "modules": history.MODULES,
    })


@login_required_custom
@require_POST
def footprint_delete(request, footprint_id):
    """删除一条足迹：本人或管理员。"""
    from .. import history
    from ..permission_decorator import role_of

    ok = history.delete_footprint(footprint_id, request.user,
                                  is_admin=role_of(request.user) == "admin")
    if ok:
        messages.success(request, "已删除该条足迹。")
    else:
        messages.warning(request, "记录不存在或无权删除。")
    return redirect("/footprints/")


@login_required_custom
@require_POST
def footprint_clear(request):
    """清空本人的足迹。"""
    from .. import history

    count = history.clear_footprints(request.user)
    messages.success(request, "已清空本人 %d 条足迹。" % count)
    return redirect("/footprints/")
