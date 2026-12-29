# Changelog

All notable changes to this project are listed here.

## Unreleased

### Added

- Open-X Pro (`C08_PRO`) support, with the same entities as the SCOOPER SE 2 except Litter weight,
  Auto burial, Quiet mode, Notify: anti-pinch triggered and Notify: firmware update.

### Changed

- A command that CatLink refuses or does not answer now fails with an error in Home Assistant.
  Before, a refusal only showed in the Error sensor, and a missing answer counted as success.
  Automations that ignored such failures now stop at the failed action, unless it has
  `continue_on_error: true`.
- When a device cannot be read, only its own entities become unavailable, until the next successful
  update. Before, one litter box that could not be read made the whole account unavailable, cats
  included, or showed wrong states, such as Child lock off.
- SCOOPER SE 2: turning on Quiet mode without quiet hours now says to set them in the CatLink app
  first.

### Removed

- Switches for notifications that CatLink lists as locked. On the SCOOPER SE 2 these are Notify:
  anti-pinch triggered and Notify: firmware update, which CatLink never let anyone turn off.

## 3.2.0 - 2026-12-21

### Added

- *Germany* server region. Accounts on CatLink's German server could not sign in, because every other
  server answers "Please register first". Automatic detection tries it too.

## 3.1.3 - 2026-12-15

- The SCOOPER SE 2 reports unknown daily average weight and visit duration when CatLink reports
  zero or no measurement. Daily visit counters can still report zero.

## 3.1.2 - 2026-12-15

- The cat weight sensor keeps its last valid measurement when the daily CatLink weight is zero or missing.

## 3.1.1 - 2026-12-15

### Fixed

- CatLink replies containing `data: null` no longer interrupt device and cat updates,
  including the SCOOPER SE 2 supplemental readings and device logs.
- Parallel requests with an expired session share one login instead of invalidating
  each other's replacement tokens.
- Malformed JSON responses are treated as request failures instead of crashing updates.

### Changed

- Update phonenumbers to 9.0.45 and require Pydantic 2.13.5 or newer in the 2.x series,
  allowing Home Assistant to select its compatible version.
- Pin the unit test environment and add an independent runtime check on Home Assistant
  2026.12.2 covering entity creation, refresh, reload and unload.

## 3.1.0 - 2026-11-20

### Changed

- **Weights follow your Home Assistant unit system** (kg and g for metric, lb and oz for US
  customary) instead of the unit set in the CatLink app. Existing weight sensors switch on the next
  start, unless you picked a unit for them yourself. Their long-term statistics may ask to be
  adjusted once, because the stored unit changes.
- The SCOOPER SE 2 Average weight now has a unit (it was a bare number in the app's unit), and
  Average duration is in seconds.

## 3.0.0 - 2026-11-20

First release from [sibest19/hass-catlink](https://github.com/sibest19/hass-catlink), the maintained
continuation of [hasscc/catlink](https://github.com/hasscc/catlink). The domain is still `catlink`,
so existing installs upgrade in place. See the README section "Migrating from hasscc/catlink".

Only the SCOOPER SE 2 (`C08`) and cat profiles are verified on real hardware. The other device
types were matched against the official app's code but are not tested on hardware.

### ⚠️ Breaking

- **Entity states are now lowercase keys instead of English labels.** Home Assistant translates
  them in the UI, but **automations, scripts, templates and dashboard conditions that compare
  against the old strings stop matching**. History before the upgrade keeps the old values.

  | Entity | Before | After |
  | --- | --- | --- |
  | `select.*_litter_type` | `Bentonite`, `Mixed` | `bentonite`, `mixed` |
  | `select.*_safe_time` | `1 min` … `30 min` | `min_1` … `min_30` |
  | `select.*_action` (SCOOPER SE 2) | `Clean: start` | `clean_start` |
  | `select.*_action` (Scooper C1) | `Cleaning`, `Pause` | `cleaning`, `empty`, `cancel` |
  | `select.*_garbage` | `Change Bag`, `Reset` | `change_bag`, `reset` |
  | `select.*_box_full_sensitivity` | `Level 1` … `Level 4` | `level_1` … `level_4` |
  | `select.*_mode` (PurePro) | `Flowing mode`, `Eco-mode`, `Smart mode` | `flowing`, `eco`, `smart` |
  | `sensor.*_garbage_tobe_status` | `Normal`, `Full` | `normal`, `almost_full`, `full` |
  | `sensor.cat_*_gender_label` | `Male`, `Neutered male` | `male`, `neutered_male` |

  Values that were already lowercase (`auto`, `manual`, `idle`, `running`, `need_reset`, `start`,
  `pause`, `time`, `empty`) are unchanged.
- **The State sensor of the SCOOPER SE 2 and the Scooper C1 shows the app's run state.** Instead of
  `idle` / `running` / `need_reset` it reports `idle`, `cleaning`, `leveling`, `emptying`, `paused`,
  `cancelling` (SCOOPER SE 2) or `idle`, `cleaning`, `emptying`, `resetting`, `changing_bag`
  (Scooper C1). The Scooper keeps `idle` / `running` / `need_reset`.
- **Removed entities** (see Removed below). Home Assistant deletes them from the entity registry
  on the first start.
- **The `online` sensor is now a Connectivity binary sensor** (on / off instead of a text value).
- **SCOOPER SE 2 "Total cleanings" is now "Cleanings today"** and "Visits" is now "Litter box
  visits today", the counts the app shows. The entity IDs are unchanged, but the values reset every
  day.
- **The Scooper C1 Action select no longer offers Pause.** It now offers Clean, Empty and Cancel,
  the same buttons as the app.
- **Values now come from the same fields as the app**, so some change meaning:
  - PurePro: Water level is the app's text, Filter days left is in days (was a percentage), and
    Temperature is the heater temperature, shown only when a heater is attached.
  - Scooper and Scooper C1: Total cleanings now also counts scheduled cleans.
  - Cats: weight comes from the app's weight card, and the daily counters from the app's day cards.
- **Entity names changed** to follow Home Assistant's naming. Home Assistant now puts the device
  name in front itself, for example `Caronte Gender` instead of `Caronte gender_label`.
- **Entity IDs are no longer set by the integration.** Existing entities keep their entity IDs.
  New entities get IDs generated by Home Assistant from the device and entity name.
- Home Assistant 2026.3.0 or newer is required.

### Fixed

- Polling stopped after the CatLink token expired (error 1002) until Home Assistant was restarted.
  The re-login retry crashed and reused the old request signature.
- A login answered with error 1002 could retry forever.
- Devices shared with the account after setup never appeared: an empty device selection was read
  as "show nothing" instead of "not narrowed down".
- Countdown sensors crashed on every refresh for devices that do not report them. They now show
  *unknown* instead of a misleading `0`.
- Reloading the integration, or using several accounts, could share or reuse stale devices between
  config entries.
- An account with no devices could be added twice.
- Scooper Pro Ultra was listed as "Limited support", was not pre-selected during setup and in
  practice was never added. ([hasscc/catlink#57](https://github.com/hasscc/catlink/issues/57))
- Scooper Pro Ultra sensors went blank when the API sent an empty field.
- Entity IDs were built with the integration domain, which Home Assistant warns about and will
  reject from 2027.5. ([hasscc/catlink#61](https://github.com/hasscc/catlink/issues/61))
- Cat gender codes for "female" and "neutered male" were swapped.
- SCOOPER SE 2 quiet mode, child lock and keypad tone sent a different payload than the app.
- Scooper C1 reset litter and reset deodorant buttons used a different endpoint than the app.
- Booleans are sent as `true` / `false`, like the app. All network errors are caught instead of
  some escaping as crashes.
- Password fields in the config flow were not masked.
- The encrypted password was written to the log on a failed login.
- Passwords longer than 16 characters were sent unencrypted, so the login failed.
  ([hasscc/catlink#60](https://github.com/hasscc/catlink/issues/60))
- The session token was written to the debug log. It is now redacted, and an unused private key
  was removed from the code. ([hasscc/catlink#69](https://github.com/hasscc/catlink/pull/69))
- The `catlink.request_api` action did not exist, although it was documented. It is now available,
  and only reaches CatLink's own servers. ([hasscc/catlink#56](https://github.com/hasscc/catlink/issues/56))
- If CatLink could not be reached when Home Assistant started, the integration came up without
  devices and never polled again. It now retries setup, and setup and options show "cannot
  connect" instead of an empty device list.
- Every login attempt opened a network session that was never closed.
- Warnings repeated every minute when the litter weight or the device log was empty, or the account
  had no cats. ([hasscc/catlink#63](https://github.com/hasscc/catlink/issues/63),
  [#73](https://github.com/hasscc/catlink/issues/73))
- None of the config flow text was shown, because `translations/en.json` was missing.

### Changed

- Every value now comes from the same API endpoint and field as the official CatLink app (checked
  against the Android app, version 4.4.2): run state, errors, actions, resets, modes, units, cat
  health status, day cards, birthday and gender.
- Entities follow Home Assistant's current rules: translated names and states, icons in
  `icons.json`, proper device classes, units and state classes, enum sensors, and diagnostic and
  configuration categories. Rarely needed extras are disabled by default.
- The device page shows the product name (for example SCOOPER SE 2), model ID, MAC address and
  firmware version.
- Cat weight and food units follow the unit set in the app.
- Project metadata, documentation and issue links now point to sibest19/hass-catlink.
- Devices are listed with the endpoint the current app uses, falling back to the old one.
  ([hasscc/catlink#74](https://github.com/hasscc/catlink/pull/74))

### Added

- Sign-in by email address, next to phone number. Setup starts by asking which one you use.
- Optional server region selector (automatic, Global, China, United States, Singapore). Picking
  your region turns a wrong password into one failed login instead of four.
- Italian translation of the setup and of all entity names and states.
- Scooper C1 waste bin status now also reports Almost full.
- A Docker Compose development stack with debug logging and a remote debugger.
- **Download diagnostics** (Settings → Devices & services → CatLink → ⋮) gives a redacted file
  with what the CatLink API returns for each device, to attach to device support issues.
- A repair notice appears when the account has a device type that is not supported yet, with a
  link to a pre-filled device support form.
- When CatLink refuses the saved password, Home Assistant asks for it again (re-authentication)
  instead of retrying forever.
- New devices are released first as betas (GitHub pre-releases). See "Help add or test your
  device" in the README to opt in.

### Removed

- `occupied` sensor. It was a guess based on litter weight changes, not a CatLink value.
- `online` text sensor (replaced by the Connectivity binary sensor).
- Cat sensors `toilet_weight_avg`, `diet_times` and `sport_active_duration`. The app does not show them.
- PurePro binary sensors `uv_active`, `heating` and `hair_cleaning`.
- Scooper Pro Ultra Mode and Action selects. The app controls this model over a different channel,
  so they never worked. The Pro Ultra is now read-only.

## 2.1.1 - 2026-02-06

### Added
- Open-X/C08 device support (thanks to this nice repo: https://github.com/eulemitkeule/pycatlink)
- Limited Scooper Pro Ultra support
- Reset litter and reset deodorant buttons for litterbox
- Config flow coverage for discovery, reauthentication, and options
- Test suite additions and GitHub Actions workflow for tests

### Fixed
- Device detail parsing fallback when API payloads are incomplete
- Home Assistant 2026.2.0 compatibility issues

### Changed
- Device and entity organization with new helpers and logs mixin
