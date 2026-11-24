"""应用路由：首页 + 数据展示 + 查询 + 可视化 + 报告 + AI/NLP + 管理后台。"""
from django.urls import path

from . import auth_views, views

app_name = "risk_app"

urlpatterns = [
    # 首页与课堂实验
    path("", views.index, name="index"),
    path("hello/", views.hello, name="hello"),
    path("time/", views.time, name="time"),

    # 认证（项目 8）
    path("login/", auth_views.login_view, name="login"),
    path("logout/", auth_views.logout_view, name="logout"),
    path("register/", auth_views.register_view, name="register"),
    path("profile/", auth_views.profile_view, name="profile"),
    path("password/", auth_views.reset_password_view, name="password"),

    # 数据总表（项目 9）与企业信息（项目 10）
    path("data/", views.data_list, name="data_list"),
    path("enterprise/", views.enterprise_list, name="enterprise_list"),
    path("enterprise/<str:pk>/", views.enterprise_detail, name="enterprise_detail"),

    # 风险指标（项目 11）
    path("risk/", views.risk_list, name="risk_list"),
    path("risk/<int:pk>/", views.risk_detail, name="risk_detail"),

    # 风险报告与 PDF（项目 14）
    path("risk/<int:pk>/report/", views.risk_report, name="risk_report"),
    path("risk/<int:pk>/report.pdf", views.report_pdf, name="report_pdf"),

    # 可视化（项目 12~13）
    path("chart/enterprise/", views.chart_enterprise, name="chart_enterprise"),
    path("chart/risk/", views.chart_risk, name="chart_risk"),
    path("chart/compare/", views.chart_compare, name="chart_compare"),

    # AI 大模型（项目 16）与本地 NLP（项目 17）
    path("predict/", views.predict_page, name="predict_page"),

    # 我的足迹（个性化模块：查询 / 对比 / AI 预估留痕）
    path("footprints/", views.footprints_page, name="footprints_page"),
    path("footprints/<int:footprint_id>/delete/", views.footprint_delete, name="footprint_delete"),
    path("footprints/clear/", views.footprint_clear, name="footprint_clear"),

    path("api/predict/", views.predict_api, name="predict_api"),
    path("api/compare/ai/", views.compare_ai_api, name="compare_ai_api"),
    path("model/", views.model_show, name="model_show"),
    path("api/model/analyze/", views.model_analyze_api, name="model_analyze_api"),

    # 管理后台（项目 15）
    path("admin/backend/", views.admin_dashboard, name="admin_dashboard"),
    path("admin/backend/enterprise/add/", views.enterprise_add, name="enterprise_add"),
    path("admin/backend/enterprise/<str:pk>/edit/", views.enterprise_edit, name="enterprise_edit"),
    path("admin/backend/enterprise/<str:pk>/delete/", views.enterprise_delete, name="enterprise_delete"),
    path("admin/backend/users/", views.admin_users, name="admin_users"),
    path("admin/backend/users/create/", views.admin_user_create, name="admin_user_create"),
    path("admin/backend/users/<int:user_id>/toggle/", views.admin_user_toggle, name="admin_user_toggle"),

    # 403
    path("403/", views.page_403, name="page_403"),
]
