"""Device classes for CatLink integration."""

from .base import Device
from .cat import CatDevice
from .c08 import C08Device
from .c08_pro import C08ProDevice
from .feeder import FeederDevice
from .litterbox import LitterBox
from .scooper import ScooperDevice
from .scooper_pro_ultra import ScooperProUltraDevice

__all__ = [
    "CatDevice",
    "Device",
    "C08Device",
    "C08ProDevice",
    "FeederDevice",
    "LitterBox",
    "ScooperDevice",
    "ScooperProUltraDevice",
]
