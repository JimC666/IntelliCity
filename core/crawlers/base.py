"""爬虫基类：统一 HTTP 会话、异常处理与「真实抓取失败即兜底」的策略。

设计原则
--------
1. 每个子类实现 `_fetch_real(city_info)`，返回 payload dict；失败抛异常。
2. 基类 `fetch()` 调用 `_fetch_real`，捕获任何异常后调用 `_fallback(city_info)`
   生成确定性模拟数据（基于城市基础信息 + 当前日期，保证可复现）。
3. `source` 字段如实标记：real / demo。

真实网站常有时效性与反爬限制，本工具优先尝试真实抓取；当网络不可达、
页面结构变更或被反爬拦截时，自动回落到 demo 数据，保证 GUI 始终可用。
"""

from __future__ import annotations

import logging
import random
from typing import Any

import requests

from ..cities import CityInfo
from ..models import CitySnapshot, DataType

logger = logging.getLogger("intellicity.crawler")

# 通用桌面浏览器 UA，降低被基础反爬拦截的概率
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# 网络请求统一超时（秒）：连接 5s，读取 8s
REQ_TIMEOUT = (5, 8)


class BaseCrawler:
    """所有爬虫的抽象基类。"""

    data_type: DataType = DataType.WEATHER  # 子类覆盖

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    # ------------------------------------------------------------------ public
    def fetch(self, city_info: CityInfo) -> CitySnapshot:
        """抓取某个城市的数据：先真实抓取，失败则兜底。"""
        try:
            payload = self._fetch_real(city_info)
            logger.info("[%s] %s 真实抓取成功", self.data_type.value, city_info.name)
            return CitySnapshot(
                city=city_info.name,
                data_type=self.data_type,
                timestamp=CitySnapshot.now_iso(),
                payload=payload,
                source="real",
            )
        except Exception as e:  # noqa: BLE001 —— 任何失败都兜底
            logger.warning(
                "[%s] %s 真实抓取失败 (%s)，使用 demo 数据",
                self.data_type.value, city_info.name, e,
            )
            payload = self._fallback(city_info)
            return CitySnapshot(
                city=city_info.name,
                data_type=self.data_type,
                timestamp=CitySnapshot.now_iso(),
                payload=payload,
                source="demo",
            )

    # ------------------------------------------------------------------ helpers
    def _get(self, url: str, **kwargs) -> str:
        """带超时的 GET，返回文本。失败抛异常。"""
        resp = self.session.get(url, timeout=REQ_TIMEOUT, **kwargs)
        resp.raise_for_status()
        # 优先按 apparent 编码解码，避免中文乱码
        if resp.encoding is None or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding
        return resp.text

    def _seed(self, city_info: CityInfo) -> int:
        """基于城市名生成稳定随机种子，保证 demo 数据可复现。"""
        return abs(hash(city_info.name)) % (2**31)

    def _rng(self, city_info: CityInfo) -> random.Random:
        return random.Random(self._seed(city_info))

    # ------------------------------------------------------------------ to impl
    def _fetch_real(self, city_info: CityInfo) -> dict[str, Any]:
        raise NotImplementedError

    def _fallback(self, city_info: CityInfo) -> dict[str, Any]:
        raise NotImplementedError
