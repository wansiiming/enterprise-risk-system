# -*- coding: utf-8 -*-
"""视图层（项目 7~17）。

覆盖：首页看板、数据总表、企业与风险查询、详情、三类可视化、
风险报告与 PDF、登录后的 AI 预估 / 本地 NLP、管理员后台。

按业务拆分为 views 包：
    common      公共常量与私有工具函数
    dashboard   index / time / hello
    data        数据总表、企业列表与详情
    risk        风险列表、详情、报告与 PDF
    charts      三类可视化
    footprints  我的足迹（原 risk_app/history.py 已占用 history 名称）
    ai          AI 预估、多公司对比评价、本地 NLP
    backend     自定义管理后台与 403

这里统一重导出，`from . import views` + `views.xxx` 的既有写法保持不变。
"""
from .common import (LEVEL_MAP, PAGE_SIZES, SORT_MAP, STATUS_MAP, _data_title,
                     _enterprise_title, _has_filter, _level_stats, _page,
                     _radar_data, _risk_result, _risk_title, _score_bands)
from .dashboard import *
from .data import *
from .risk import *
from .charts import *
from .footprints import *
from .ai import *
from .backend import *
