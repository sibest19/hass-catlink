"""Exercise setup, entities, refresh and reload with an installed HA release.

Run with ``python dev/runtime_smoke.py`` in an environment containing Home
Assistant and the manifest requirements. No pytest HA plugin or account needed.
Only the CatLink cloud transport is replaced; HA and the integration are real.
"""

import asyncio
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import homeassistant  # noqa: E402
from homeassistant import bootstrap, loader  # noqa: E402
from homeassistant.config_entries import ConfigEntry, ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.catlink.modules.account import Account  # noqa: E402


async def cloud_reply(self, api, pms=None, method="GET", **kwargs):
    """Return deterministic cloud data, including an optional endpoint failure."""
    if api.endswith("login/email"):
        return {"returnCode": 0, "data": {"token": "smoke-token"}}
    if api.endswith("sortedListV2"):
        return {
            "returnCode": 0,
            "data": [
                {
                    "id": "smoke-device",
                    "mac": "AA:BB:CC:DD:EE:FF",
                    "deviceType": "C08",
                    "deviceName": "Smoke litter box",
                    "model": "C08",
                }
            ],
        }
    if api.endswith("info/c08"):
        return {
            "returnCode": 0,
            "data": {
                "deviceInfo": {
                    "workStatus": "00",
                    "workModel": "00",
                    "online": True,
                }
            },
        }
    if api.endswith("v3/cats"):
        return {
            "returnCode": 0,
            "data": {"cats": [{"id": "smoke-cat", "petName": "Smoke cat"}]},
        }
    return {"returnCode": 1000, "data": None}


async def main():
    """Boot an isolated HA and load the integration without mocking its classes."""
    with TemporaryDirectory(prefix="catlink-ha-smoke-") as config:
        Path(config, "custom_components").symlink_to(
            Path(__file__).resolve().parents[1] / "custom_components",
            target_is_directory=True,
        )
        hass = HomeAssistant(config)
        loader.async_setup(hass)
        try:
            if (
                await bootstrap.async_from_config_dict(
                    {"homeassistant": {"time_zone": "Europe/Rome"}}, hass
                )
                is None
            ):
                raise AssertionError("Home Assistant bootstrap failed")
            entry = ConfigEntry(
                version=1,
                minor_version=1,
                domain="catlink",
                title="Smoke account",
                data={"email": "smoke@example.com", "password": "smoke-password"},
                options={},
                source="user",
                unique_id="email-smoke@example.com",
                discovery_keys=MappingProxyType({}),
                subentries_data=[],
            )
            cat_weight = 6.9

            async def reply(account, api, *args, **kwargs):
                if api.endswith("stats/data/compare/v2"):
                    return {
                        "returnCode": 0,
                        "data": {
                            "compareData": {
                                "weightAvg": cat_weight,
                                "weightUnitTip": "kg",
                                "durationAvg": 42 if cat_weight else 0,
                            }
                        },
                    }
                if api.endswith("chart/summarySimple"):
                    return {
                        "returnCode": 0,
                        "data": {
                            "petSummarySimpleVO": {
                                "weightsInfo": {
                                    "currentWeight": cat_weight,
                                    "weightUnitTip": "kg",
                                }
                            }
                        },
                    }
                return await cloud_reply(account, api, *args, **kwargs)

            with patch.object(Account, "request", reply):
                await hass.config_entries.async_add(entry)
                await hass.async_block_till_done()
                assert entry.state is ConfigEntryState.LOADED, entry.state
                coordinator = hass.data["catlink"]["entry_coordinators"][entry.entry_id]
                weight_sensor = "sensor.smoke_cat_weight"
                average_weight = "sensor.smoke_litter_box_average_weight"
                average_duration = "sensor.smoke_litter_box_average_duration"
                assert float(hass.states.get(weight_sensor).state) == 6.9
                cat_weight = 0
                await coordinator.async_refresh()
                assert float(hass.states.get(weight_sensor).state) == 6.9
                assert hass.states.get(average_weight).state == "unknown"
                assert hass.states.get(average_duration).state == "unknown"
                cat_weight = 7.1
                await coordinator.async_refresh()
                assert float(hass.states.get(weight_sensor).state) == 7.1
                assert float(hass.states.get(average_weight).state) == 7.1
                assert float(hass.states.get(average_duration).state) == 42
                assert coordinator.last_update_success
                states = [
                    s
                    for s in hass.states.async_all()
                    if s.entity_id.startswith(
                        (
                            "sensor.smoke_",
                            "select.smoke_",
                            "switch.smoke_",
                            "binary_sensor.smoke_",
                        )
                    )
                ]
                assert len(states) > 10, [s.entity_id for s in hass.states.async_all()]
                assert hass.services.has_service("catlink", "request_api")
                assert await hass.config_entries.async_reload(entry.entry_id)
                await hass.async_block_till_done()
                assert entry.state is ConfigEntryState.LOADED
                assert await hass.config_entries.async_unload(entry.entry_id)
                print(
                    f"PASS: setup, {len(states)} entities, null API data, refresh, reload, unload"
                )
        finally:
            await hass.async_stop(force=True)


if __name__ == "__main__":
    asyncio.run(main())
