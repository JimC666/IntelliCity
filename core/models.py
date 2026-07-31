"""城市运行数据的数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class DataType(str, Enum):
    """六类城市运行数据维度。"""

    WEATHER = "weather"        # 天气与 AQI
    ECONOMY = "economy"        # 经济产业
    ENERGY = "energy"          # 能源消耗
    POPULATION = "population"  # 人口变化
    HOUSING = "housing"        # 房价趋势
    NEWS = "news"              # 新闻热点

    @property
    def label(self) -> str:
        return {
            DataType.WEATHER: "天气与 AQI",
            DataType.ECONOMY: "经济产业",
            DataType.ENERGY: "能源消耗",
            DataType.POPULATION: "人口变化",
            DataType.HOUSING: "房价趋势",
            DataType.NEWS: "新闻热点",
        }[self]


@dataclass
class CitySnapshot:
    """某个城市某次抓取的快照数据。

    每个维度对应一个 dict，键值含义见各爬虫模块的 docstring。
    `source` 标记数据来源：real（真实抓取）/ demo（兜底模拟）。
    """

    city: str
    data_type: DataType
    timestamp: str  # ISO 格式
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "demo"  # real | demo

    @staticmethod
    def now_iso() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
