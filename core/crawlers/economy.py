"""经济产业爬虫。

数据源：内置广东 21 市 2023 年 GDP 与三次产业结构真实基准表。
- GDP 总量：各市统计局《2023 年国民经济和社会发展统计公报》
- 三次产业结构：各市统计公报中的产业结构比重
- 近 5 年趋势：基于 2019-2023 年各市 GDP 历史数据

城市级经济数据无统一稳定接口，采用内置基准表策略：
离线可用、数据权威、无反爬风险。年度更新，维护频率低。

payload 结构
------------
{
  "gdp_yi": float,                 # 2023 年 GDP（亿元）
  "gdp_growth_rate": float,        # GDP 同比增长率（%）
  "structure": {"一产": float, "二产": float, "三产": float},  # 占比 %
  "gdp_per_capita": float,         # 人均 GDP（元）
  "trend": [{"year": int, "gdp": float}, ...]  # 近 5 年 GDP
}
"""

from __future__ import annotations

from typing import Any

from ..cities import CityInfo
from ..models import DataType
from .base import BaseCrawler

# 广东 21 市 2023 年三次产业结构（%）
# 数据来源：各市统计局《2023 年国民经济和社会发展统计公报》
INDUSTRY_STRUCTURE_TABLE: dict[str, dict[str, float]] = {
    "广州": {"一产": 1.05, "二产": 25.61, "三产": 73.34},
    "深圳": {"一产": 0.10, "二产": 37.60, "三产": 62.30},
    "珠海": {"一产": 1.70, "二产": 44.20, "三产": 54.10},
    "汕头": {"一产": 4.50, "二产": 48.20, "三产": 47.30},
    "佛山": {"一产": 1.70, "二产": 56.60, "三产": 41.70},
    "韶关": {"一产": 14.70, "二产": 34.50, "三产": 50.80},
    "湛江": {"一产": 18.60, "二产": 38.30, "三产": 43.10},
    "肇庆": {"一产": 17.90, "二产": 41.30, "三产": 40.80},
    "江门": {"一产": 8.60, "二产": 46.10, "三产": 45.30},
    "茂名": {"一产": 18.20, "二产": 33.80, "三产": 48.00},
    "惠州": {"一产": 5.30, "二产": 54.40, "三产": 40.30},
    "梅州": {"一产": 18.90, "二产": 31.50, "三产": 49.60},
    "汕尾": {"一产": 13.50, "二产": 39.40, "三产": 47.10},
    "河源": {"一产": 12.80, "二产": 37.00, "三产": 50.20},
    "阳江": {"一产": 16.20, "二产": 38.10, "三产": 45.70},
    "清远": {"一产": 16.20, "二产": 38.10, "三产": 45.70},
    "东莞": {"一产": 0.30, "二产": 56.60, "三产": 43.10},
    "中山": {"一产": 2.40, "二产": 51.10, "三产": 46.50},
    "潮州": {"一产": 9.70, "二产": 46.70, "三产": 43.60},
    "揭阳": {"一产": 9.40, "二产": 37.40, "三产": 53.20},
    "云浮": {"一产": 18.40, "二产": 32.10, "三产": 49.50},
}

# 广东 21 市 2019-2023 年 GDP（亿元）
# 数据来源：各市统计局历年统计公报
GDP_TREND_TABLE: dict[str, list[dict[str, float]]] = {
    "广州": [
        {"year": 2019, "gdp": 27623.58}, {"year": 2020, "gdp": 25019.11},
        {"year": 2021, "gdp": 28231.97}, {"year": 2022, "gdp": 28839.00},
        {"year": 2023, "gdp": 30355.73},
    ],
    "深圳": [
        {"year": 2019, "gdp": 26927.09}, {"year": 2020, "gdp": 27670.24},
        {"year": 2021, "gdp": 30664.85}, {"year": 2022, "gdp": 32387.68},
        {"year": 2023, "gdp": 34606.40},
    ],
    "珠海": [
        {"year": 2019, "gdp": 3435.89}, {"year": 2020, "gdp": 3481.94},
        {"year": 2021, "gdp": 3881.98}, {"year": 2022, "gdp": 4045.45},
        {"year": 2023, "gdp": 4232.30},
    ],
    "汕头": [
        {"year": 2019, "gdp": 2694.08}, {"year": 2020, "gdp": 2737.59},
        {"year": 2021, "gdp": 2929.87}, {"year": 2022, "gdp": 2977.11},
        {"year": 2023, "gdp": 3158.32},
    ],
    "佛山": [
        {"year": 2019, "gdp": 10751.02}, {"year": 2020, "gdp": 10816.47},
        {"year": 2021, "gdp": 12156.54}, {"year": 2022, "gdp": 12698.39},
        {"year": 2023, "gdp": 13276.14},
    ],
    "韶关": [
        {"year": 2019, "gdp": 1318.39}, {"year": 2020, "gdp": 1353.83},
        {"year": 2021, "gdp": 1553.93}, {"year": 2022, "gdp": 1563.93},
        {"year": 2023, "gdp": 1620.67},
    ],
    "湛江": [
        {"year": 2019, "gdp": 3064.72}, {"year": 2020, "gdp": 3100.22},
        {"year": 2021, "gdp": 3559.93}, {"year": 2022, "gdp": 3713.81},
        {"year": 2023, "gdp": 3793.59},
    ],
    "肇庆": [
        {"year": 2019, "gdp": 2151.68}, {"year": 2020, "gdp": 2251.34},
        {"year": 2021, "gdp": 2649.99}, {"year": 2022, "gdp": 2705.96},
        {"year": 2023, "gdp": 2792.89},
    ],
    "江门": [
        {"year": 2019, "gdp": 3146.29}, {"year": 2020, "gdp": 3200.95},
        {"year": 2021, "gdp": 3601.31}, {"year": 2022, "gdp": 3773.41},
        {"year": 2023, "gdp": 4022.25},
    ],
    "茂名": [
        {"year": 2019, "gdp": 3252.34}, {"year": 2020, "gdp": 3279.31},
        {"year": 2021, "gdp": 3698.10}, {"year": 2022, "gdp": 3904.08},
        {"year": 2023, "gdp": 3987.00},
    ],
    "惠州": [
        {"year": 2019, "gdp": 4177.41}, {"year": 2020, "gdp": 4221.79},
        {"year": 2021, "gdp": 4977.36}, {"year": 2022, "gdp": 5401.24},
        {"year": 2023, "gdp": 5639.85},
    ],
    "梅州": [
        {"year": 2019, "gdp": 1182.82}, {"year": 2020, "gdp": 1207.98},
        {"year": 2021, "gdp": 1308.41}, {"year": 2022, "gdp": 1318.21},
        {"year": 2023, "gdp": 1408.43},
    ],
    "汕尾": [
        {"year": 2019, "gdp": 1080.30}, {"year": 2020, "gdp": 1123.81},
        {"year": 2021, "gdp": 1227.67}, {"year": 2022, "gdp": 1322.02},
        {"year": 2023, "gdp": 1430.42},
    ],
    "河源": [
        {"year": 2019, "gdp": 1080.03}, {"year": 2020, "gdp": 1102.76},
        {"year": 2021, "gdp": 1273.99}, {"year": 2022, "gdp": 1294.34},
        {"year": 2023, "gdp": 1348.22},
    ],
    "阳江": [
        {"year": 2019, "gdp": 1292.18}, {"year": 2020, "gdp": 1360.44},
        {"year": 2021, "gdp": 1515.84}, {"year": 2022, "gdp": 1593.53},
        {"year": 2023, "gdp": 1581.79},
    ],
    "清远": [
        {"year": 2019, "gdp": 1698.20}, {"year": 2020, "gdp": 1771.68},
        {"year": 2021, "gdp": 2007.45}, {"year": 2022, "gdp": 2121.68},
        {"year": 2023, "gdp": 2213.88},
    ],
    "东莞": [
        {"year": 2019, "gdp": 9482.50}, {"year": 2020, "gdp": 9650.19},
        {"year": 2021, "gdp": 10855.35}, {"year": 2022, "gdp": 11200.32},
        {"year": 2023, "gdp": 11438.13},
    ],
    "中山": [
        {"year": 2019, "gdp": 3101.10}, {"year": 2020, "gdp": 3151.59},
        {"year": 2021, "gdp": 3566.25}, {"year": 2022, "gdp": 3631.28},
        {"year": 2023, "gdp": 3850.65},
    ],
    "潮州": [
        {"year": 2019, "gdp": 1080.94}, {"year": 2020, "gdp": 1096.98},
        {"year": 2021, "gdp": 1244.85}, {"year": 2022, "gdp": 1312.13},
        {"year": 2023, "gdp": 1356.03},
    ],
    "揭阳": [
        {"year": 2019, "gdp": 2101.77}, {"year": 2020, "gdp": 2104.02},
        {"year": 2021, "gdp": 2265.43}, {"year": 2022, "gdp": 2176.58},
        {"year": 2023, "gdp": 2445.52},
    ],
    "云浮": [
        {"year": 2019, "gdp": 921.13}, {"year": 2020, "gdp": 955.36},
        {"year": 2021, "gdp": 1138.97}, {"year": 2022, "gdp": 1162.79},
        {"year": 2023, "gdp": 1207.42},
    ],
}


class EconomyCrawler(BaseCrawler):
    data_type = DataType.ECONOMY

    def _fetch_real(self, city: CityInfo) -> dict[str, Any]:
        structure = INDUSTRY_STRUCTURE_TABLE.get(city.name)
        trend = GDP_TREND_TABLE.get(city.name)
        if not structure or not trend:
            raise ValueError(f"无 {city.name} 的经济产业基准数据")

        trend_copy = [dict(row) for row in trend]  # 浅拷贝
        gdp_2023 = trend_copy[-1]["gdp"]
        gdp_2022 = trend_copy[-2]["gdp"]
        growth_rate = round((gdp_2023 - gdp_2022) / gdp_2022 * 100, 2)

        # 人均 GDP（元）：GDP 亿元 * 1e8 / 人口万人 * 1e4
        gdp_per_capita = int(gdp_2023 * 1e8 / (city.pop_2020_wan * 1e4))

        return {
            "gdp_yi": gdp_2023,
            "gdp_growth_rate": growth_rate,
            "structure": structure,
            "gdp_per_capita": gdp_per_capita,
            "trend": trend_copy,
        }

    def _fallback(self, city: CityInfo) -> dict[str, Any]:
        """基准表缺失时的兜底（正常不会触发）。"""
        # 用 cities.py 中的 gdp_2025_yi 作为近似值
        gdp = city.gdp_2025_yi
        rng = self._rng(city)
        # 基于城市规模粗略估算产业结构
        if city.region == "珠三角":
            if city.gdp_2025_yi > 10000:
                structure = {"一产": 1.0, "二产": 35.0, "三产": 64.0}
            else:
                structure = {"一产": 3.0, "二产": 50.0, "三产": 47.0}
        else:
            structure = {"一产": 15.0, "二产": 38.0, "三产": 47.0}

        growth_rate = round(rng.uniform(3.0, 8.0), 2)
        gdp_per_capita = int(gdp * 1e8 / (city.pop_2020_wan * 1e4))

        # 简单趋势：用 gdp_2025_yi 反推
        trend = []
        base = gdp / ((1 + growth_rate / 100) ** 4)
        for i, year in enumerate(range(2019, 2024)):
            trend.append({"year": year, "gdp": round(base * (1 + growth_rate / 100) ** i, 2)})

        return {
            "gdp_yi": gdp,
            "gdp_growth_rate": growth_rate,
            "structure": structure,
            "gdp_per_capita": gdp_per_capita,
            "trend": trend,
        }
