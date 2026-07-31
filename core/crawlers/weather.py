"""天气与 AQI 爬虫。

真实数据源：
- 天气：中国天气网 weather.com.cn 的城市 7 天预报页
- AQI：天气后报网 tianqihoubao.com/aqi/{pinyin}.html（每小时更新，含 PM2.5/PM10/SO2/NO2）

payload 结构
------------
{
  "current":  {"temp": int, "condition": str, "humidity": int, "wind": str},
  "aqi":      {"value": int, "level": str, "pm25": int, "pm10": int, "no2": int, "so2": int},
  "forecast": [{"date": str, "day": str, "night": str, "high": int, "low": int}, ...7]
}
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any

from bs4 import BeautifulSoup

from ..cities import CityInfo
from ..models import DataType
from .base import BaseCrawler

# 中国天气网城市代码（广东省 21 市）
WEATHER_CITY_CODES: dict[str, str] = {
    "广州": "101280101", "韶关": "101280201", "惠州": "101280301", "梅州": "101280401",
    "汕头": "101280501", "深圳": "101280601", "珠海": "101280701", "佛山": "101280800",
    "肇庆": "101280901", "湛江": "101281001", "江门": "101281101", "河源": "101281201",
    "清远": "101281301", "云浮": "101281401", "潮州": "101281501", "东莞": "101281601",
    "中山": "101281701", "阳江": "101281801", "揭阳": "101281901", "茂名": "101282001",
    "汕尾": "101282101",
}

AQI_LEVELS = [
    (50, "优"), (100, "良"), (150, "轻度污染"),
    (200, "中度污染"), (300, "重度污染"), (9999, "严重污染"),
]


def _aqi_level(v: int) -> str:
    for threshold, name in AQI_LEVELS:
        if v <= threshold:
            return name
    return "严重污染"


def _parse_temp(text: str | None) -> int | None:
    """从 '25℃' / '30℃' 等文本中提取整数温度。"""
    m = re.search(r"-?\d+", text or "")
    return int(m.group()) if m else None


class WeatherCrawler(BaseCrawler):
    data_type = DataType.WEATHER

    def _fetch_real(self, city: CityInfo) -> dict[str, Any]:
        code = WEATHER_CITY_CODES.get(city.name)
        if not code:
            raise ValueError(f"无 {city.name} 的天气代码")

        url = f"http://www.weather.com.cn/weather/{code}.shtml"
        html = self._get(url)
        soup = BeautifulSoup(html, "lxml")

        # 7 天预报：ul.t > li.sky
        items = soup.select("ul.t.clearfix li.sky")
        if not items:
            # 部分页面 class 略有差异
            items = soup.select("ul.t li")
        if not items:
            raise ValueError("未解析到预报节点")

        forecast: list[dict[str, Any]] = []
        today_high = None
        for li in items[:7]:
            date_el = li.select_one("h1")
            wea_el = li.select_one(".wea")
            tem_el = li.select_one(".tem")
            date = date_el.get_text(strip=True) if date_el else ""
            wea = wea_el.get_text(strip=True) if wea_el else "未知"
            high = low = None
            if tem_el:
                spans = tem_el.find_all("span")
                i_tag = tem_el.find("i")
                if spans:
                    high = _parse_temp(spans[0].get_text())
                if i_tag:
                    low = _parse_temp(i_tag.get_text())
                # 今天只有一个温度值时，作为 high 与 low
                if high is None and low is not None:
                    high = low
                if low is None and high is not None:
                    low = high
            if today_high is None and high is not None:
                today_high = high
            forecast.append({
                "date": date, "day": wea, "night": wea,
                "high": high if high is not None else 0,
                "low": low if low is not None else 0,
            })

        if not forecast:
            raise ValueError("预报为空")

        # 实时天气：优先用 dataSK 接口（含实时温度/湿度/风向/天气状况）
        cur_temp = None
        cur_cond = forecast[0]["day"]
        cur_hum: int | None = None
        cur_wind = "微风"
        try:
            cur_temp, cur_cond, cur_hum, cur_wind = self._fetch_current_real(city)
            # 实况与预报分属两个数据源，需保证图表与卡片显示一致：
            # 1) 天气状况：用实况覆盖今天（forecast[0]）的白天天气
            # 2) 最高温：午后实况可能超过预报最高温，用 max 校正，避免
            #    "当前气温 > 今日最高温" 的视觉矛盾
            if cur_cond:
                forecast[0]["day"] = cur_cond
            if cur_temp is not None and cur_temp > forecast[0]["high"]:
                forecast[0]["high"] = cur_temp
        except Exception:  # noqa: BLE001
            pass

        # 回退：用当天预报最高温
        if cur_temp is None:
            cur_temp = today_high if today_high is not None else 25

        # AQI 抓取失败不应当让整个天气维度作废：单独兜底
        try:
            aqi_data = self._fetch_aqi_real(city)
        except Exception:  # noqa: BLE001
            aqi_data = self._fallback_aqi(city)

        payload: dict[str, Any] = {
            "current": {
                "temp": cur_temp,
                "condition": cur_cond,
                "humidity": cur_hum,
                "wind": cur_wind,
            },
            "aqi": aqi_data,
            "forecast": forecast,
        }
        # 若湿度为空，用兜底补一个合理值
        if payload["current"]["humidity"] is None:
            rng = self._rng(city)
            payload["current"]["humidity"] = rng.randint(60, 90)
        return payload

    def _fetch_current_real(self, city: CityInfo) -> tuple[int | None, str, int | None, str]:
        """从中国天气网 dataSK 接口获取实时天气。

        接口：``http://d1.weather.com.cn/sk_2d/{code}.html``
        返回 ``var dataSK={...}``，含实时温度、湿度、风向、天气状况等。
        """
        code = WEATHER_CITY_CODES.get(city.name)
        if not code:
            raise ValueError(f"无 {city.name} 的天气代码")
        url = f"http://d1.weather.com.cn/sk_2d/{code}.html"
        # 该接口校验 Referer，缺失会返回 403
        html = self._get(url, headers={"Referer": "http://vlife.src.weather.com.cn/"})
        m = re.search(r"var\s+dataSK\s*=\s*(\{.*\})", html)
        if not m:
            raise ValueError(f"未解析到 {city.name} 的实时天气数据")
        data = json.loads(m.group(1))
        temp = int(round(float(data.get("temp", 0))))
        cond = data.get("weather", "") or ""
        sd = data.get("SD", "0%")
        hum_m = re.search(r"\d+", sd)
        hum = int(hum_m.group()) if hum_m else None
        wd = data.get("WD", "")
        ws = data.get("WS", "")
        wind = f"{wd}{ws}" if wd and ws else (wd or ws or "微风")
        return temp, cond, hum, wind

    def _fetch_aqi_real(self, city: CityInfo) -> dict[str, Any]:
        """AQI 真实抓取：双源互备。

        1. 主源：中国天气网官方 JSON 接口
           ``https://d1.weather.com.cn/aqi_mobile/{code}.html``
           返回 ``var aqi={"p":{...}}``，数据由中国环境监测总站提供。
           字段：p1=PM2.5, p2=AQI, p3=NO2, p4=O3, p5=PM10, p6=SO2, p7=CO。
        2. 备用：天气后报网 ``tianqihoubao.com/aqi/{pinyin}.html``（HTML 页面）。
        """
        # 主源
        try:
            return self._fetch_aqi_from_weather_cn(city)
        except Exception:
            pass
        # 备用源
        return self._fetch_aqi_from_tianqihoubao(city)

    def _fetch_aqi_from_weather_cn(self, city: CityInfo) -> dict[str, Any]:
        """中国天气网 AQI JSON 接口（数据来自中国环境监测总站）。"""
        code = WEATHER_CITY_CODES.get(city.name)
        if not code:
            raise ValueError(f"无 {city.name} 的天气代码")
        url = f"https://d1.weather.com.cn/aqi_mobile/{code}.html"
        # 该接口校验 Referer，缺失会返回 403
        html = self._get(url, headers={"Referer": "http://vlife.src.weather.com.cn/"})
        m = re.search(r"var\s+aqi\s*=\s*(\{.*\})", html)
        if not m:
            raise ValueError(f"未解析到 {city.name} 的 AQI JSON")
        data = json.loads(m.group(1))
        p = data.get("p", {})
        aqi_val = int(p.get("p2", 0))
        if aqi_val <= 0:
            raise ValueError(f"{city.name} AQI 值为空")
        return {
            "value": aqi_val,
            "level": _aqi_level(aqi_val),
            "pm25": int(p.get("p1", 0) or 0),
            "pm10": int(p.get("p5", 0) or 0),
            "no2": int(p.get("p3", 0) or 0),
            "so2": int(p.get("p6", 0) or 0),
        }

    def _fetch_aqi_from_tianqihoubao(self, city: CityInfo) -> dict[str, Any]:
        """备用源：天气后报网 HTML 页面。"""
        url = f"http://www.tianqihoubao.com/aqi/{city.pinyin}.html"
        html = self._get(url)
        soup = BeautifulSoup(html, "lxml")
        text = soup.get_text(" ", strip=True)

        m = re.search(r"AQI\s*[:：]\s*(\d+)", text)
        if not m:
            raise ValueError(f"未解析到 {city.name} 的 AQI 值")
        aqi_val = int(m.group(1))

        def _num(pattern: str) -> int:
            mm = re.search(pattern, text)
            return int(mm.group(1)) if mm else 0

        pm25 = _num(r"PM2\.?5\s*浓度\s*[:：]\s*(\d+)")
        pm10 = _num(r"PM10\s*[:：]\s*(\d+)")
        so2 = _num(r"So2\s*[:：]\s*(\d+)")
        no2 = _num(r"No2\s*[:：]\s*(\d+)")

        return {
            "value": aqi_val,
            "level": _aqi_level(aqi_val),
            "pm25": pm25,
            "pm10": pm10,
            "no2": no2,
            "so2": so2,
        }

    def _fallback_aqi(self, city: CityInfo) -> dict[str, Any]:
        """生成兜底 AQI 数据（天气真实但 AQI 无源时复用）。"""
        rng = self._rng(city)
        aqi_val = rng.randint(25, 130)
        return {
            "value": aqi_val,
            "level": _aqi_level(aqi_val),
            "pm25": int(aqi_val * 0.6),
            "pm10": int(aqi_val * 1.1),
            "no2": rng.randint(15, 60),
            "so2": rng.randint(5, 30),
        }

    # ------------------------------------------------------------------ fallback
    def _fallback(self, city: CityInfo) -> dict[str, Any]:
        rng = self._rng(city)
        now = datetime.now()
        # 7 月广东高温多雨；按月份粗略调整基础温度
        month_base = [14, 15, 18, 22, 26, 28, 30, 30, 29, 26, 22, 17][now.month - 1]
        base = month_base + rng.randint(-2, 2)
        conditions = ["晴", "多云", "阴", "阵雨", "雷阵雨", "小雨", "中雨"]

        forecast = []
        for i in range(7):
            # 简单日期推进：用 timedelta
            d = now + timedelta(days=i)
            cond = rng.choice(conditions)
            high = base + rng.randint(0, 4) - i % 2
            low = high - rng.randint(5, 9)
            forecast.append({
                "date": f"{d.month:02d}-{d.day:02d}",
                "day": cond, "night": rng.choice(["晴", "多云", "阴"]),
                "high": high, "low": low,
            })

        cur_cond = forecast[0]["day"]
        cur_temp = forecast[0]["high"]

        return {
            "current": {
                "temp": cur_temp,
                "condition": cur_cond,
                "humidity": rng.randint(55, 92),
                "wind": rng.choice(["微风", "东南风3级", "偏南风2级", "东北风3级"]),
            },
            "aqi": self._fallback_aqi(city),
            "forecast": forecast,
        }
