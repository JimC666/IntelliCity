"""数据管理器：协调爬虫调用，即时抓取，不使用本地缓存。

每次请求都实时调用对应爬虫抓取最新数据（失败则由爬虫内部兜底）。
部分维度对批量请求敏感，跨城对比时城市间加间隔避免触发反爬。
"""

from __future__ import annotations

import logging
import time
from typing import Any

from .cities import GUANGDONG_CITIES, get_city_by_name
from .crawlers import CRAWLERS
from .models import CitySnapshot, DataType

logger = logging.getLogger("intellicity.manager")


class DataManager:
    """对外暴露的统一数据入口。"""

    def __init__(self) -> None:
        self._crawler_instances: dict[str, Any] = {}

    # ------------------------------------------------------------------ crawlers
    def _crawler(self, data_type: DataType):
        key = data_type.value
        if key not in self._crawler_instances:
            cls = CRAWLERS[key]
            self._crawler_instances[key] = cls()
        return self._crawler_instances[key]

    # ------------------------------------------------------------------ public
    def get(self, city: str, data_type: DataType) -> CitySnapshot:
        """获取某城市某维度数据：即时抓取，不读缓存。"""
        city_info = get_city_by_name(city)
        if city_info is None:
            raise ValueError(f"未知城市：{city}")
        crawler = self._crawler(data_type)
        return crawler.fetch(city_info)

    def refresh_all_cities(self, data_type: DataType) -> dict[str, CitySnapshot]:
        """刷新全部 21 市的某个维度（用于跨城市对比）。

        部分维度对批量请求敏感，城市间加间隔避免触发反爬：
        - NEWS（360 资讯）：2 秒
        - HOUSING（安居客）：5 秒，反爬较严，间隔不足会返回验证页
        """
        result: dict[str, CitySnapshot] = {}
        for i, c in enumerate(GUANGDONG_CITIES):
            try:
                result[c.name] = self.get(c.name, data_type)
            except Exception as e:  # noqa: BLE001
                logger.error("刷新 %s %s 失败: %s", c.name, data_type.value, e)
            # 反爬敏感维度加间隔
            if i < len(GUANGDONG_CITIES) - 1:
                if data_type == DataType.NEWS:
                    time.sleep(2.0)
                elif data_type == DataType.HOUSING:
                    time.sleep(5.0)
        return result
