"""C08 Pro (Open-X Pro) device module for CatLink integration."""

from __future__ import annotations

from .c08 import (
    API_LITTERBOX_ACTION_COMMAND_V3,
    API_LITTERBOX_C08_INFO,
    API_LITTERBOX_C08_WIFI_INFO,
    API_LITTERBOX_CAT_LITTER_SETTING,
    API_LITTERBOX_CHANGE_MODE,
    API_LITTERBOX_DEEP_CLEAN_CONTINUOUS_CLEANING,
    API_LITTERBOX_KITTY_MODEL_SWITCH,
    API_LITTERBOX_NOTICE_CONFIG_LIST_C08,
    API_LITTERBOX_NOTICE_CONFIG_SET,
    API_LITTERBOX_PET_TODAY_COUNTS,
    API_LITTERBOX_PET_WEIGHT_AUTO_UPDATE,
    API_LITTERBOX_SAFE_TIME_SETTING,
    API_LITTERBOX_TODAY_CLEAN_TIMES,
    C08Device,
)

API_C08_PRO = "token/detachableLitterbox"

# No auto burial data; what the app sends for quiet mode without a time window is
# unknown; the cloud refuses to change the two notices (returnCode 4006).
UNSUPPORTED_SWITCHES = {
    "auto_burial",
    "quiet_mode",
    "notice_anti_pinch",
    "notice_firmware_updated",
}


class C08ProDevice(C08Device):
    """C08 with its own API path; token/litterbox/info/c08 rejects its firmware version."""

    API_OVERRIDES = {
        API_LITTERBOX_ACTION_COMMAND_V3: f"{API_C08_PRO}/actionCmd/v2",
        API_LITTERBOX_C08_INFO: f"{API_C08_PRO}/info",
        API_LITTERBOX_C08_WIFI_INFO: f"{API_C08_PRO}/wifi/info",
        API_LITTERBOX_CAT_LITTER_SETTING: f"{API_C08_PRO}/catLitterSetting",
        API_LITTERBOX_CHANGE_MODE: f"{API_C08_PRO}/changeMode",
        API_LITTERBOX_DEEP_CLEAN_CONTINUOUS_CLEANING: f"{API_C08_PRO}/continuousCleaning",
        API_LITTERBOX_KITTY_MODEL_SWITCH: f"{API_C08_PRO}/kittyModelSwitch",
        API_LITTERBOX_NOTICE_CONFIG_LIST_C08: f"{API_C08_PRO}/noticeConfig/list",
        API_LITTERBOX_NOTICE_CONFIG_SET: f"{API_C08_PRO}/noticeConfig/set",
        API_LITTERBOX_PET_TODAY_COUNTS: f"{API_C08_PRO}/petTodayCounts",
        API_LITTERBOX_PET_WEIGHT_AUTO_UPDATE: f"{API_C08_PRO}/pet/weight/autoUpdate",
        API_LITTERBOX_SAFE_TIME_SETTING: f"{API_C08_PRO}/safeTimeSetting",
        API_LITTERBOX_TODAY_CLEAN_TIMES: f"{API_C08_PRO}/todayCleanTimes",
    }

    @property
    def hass_sensor(self) -> dict:
        """Return the device sensors; the Pro reports no litter weight."""
        return {k: v for k, v in super().hass_sensor.items() if k != "litter_weight"}

    @property
    def hass_switch(self) -> dict:
        """Return the device switches the Pro supports."""
        return {
            k: v
            for k, v in super().hass_switch.items()
            if k not in UNSUPPORTED_SWITCHES
        }

    async def async_set_child_lock(self, enable: bool, **kwargs) -> bool:
        """Enable or disable child lock."""
        return await self._set_pro("keyLock", "Child lock", lockStatus=enable)

    async def async_set_indicator_light(self, enable: bool, **kwargs) -> bool:
        """Enable or disable indicator light."""
        return await self._set_pro(
            "panelIndicatorLight", "Indicator light", status="01" if enable else "00"
        )

    async def async_set_keypad_tone(self, enable: bool, **kwargs) -> bool:
        """Enable or disable keypad tone."""
        return await self._set_pro("paneltone", "Keypad tone", enable=enable)

    async def _set_pro(self, path: str, name: str, **params) -> bool:
        """Write a setting whose parameters differ from the C08."""
        rdt = await self.account.request(
            f"{API_C08_PRO}/{path}", {**params, "deviceId": self.id}, "POST"
        )
        return await self._handle_action_result(rdt, name)
