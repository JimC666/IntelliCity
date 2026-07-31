"""IntelliCity 核心模块：城市数据采集、建模与管理。"""

from .cities import GUANGDONG_CITIES, get_city_by_name, CityInfo
from .models import CitySnapshot, DataType
from .data_manager import DataManager

__all__ = [
    "GUANGDONG_CITIES",
    "get_city_by_name",
    "CityInfo",
    "CitySnapshot",
    "DataType",
    "DataManager",
]
