"""Account module for CatLink."""

from asyncio import Lock, TimeoutError
import base64
import datetime
import hashlib
import time
from urllib.parse import urlparse

from aiohttp import ClientError
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICES, CONF_EMAIL, CONF_PASSWORD, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import aiohttp_client
from homeassistant.helpers.storage import Store

from ..const import (
    _LOGGER,
    CONF_API_BASE,
    CONF_LANGUAGE,
    CONF_PHONE,
    CONF_PHONE_IAC,
    CONF_SCAN_INTERVAL,
    CONF_UPDATE_INTERVAL,
    DEFAULT_API_BASE,
    DOMAIN,
    LOGIN_API_EMAIL,
    LOGIN_API_PHONE,
    RSA_PUBLIC_KEY,
    SCAN_INTERVAL,
    SIGN_KEY,
)
from ..helpers import Helper


class Account:
    """Account class for CatLink integration."""

    # CatLink answered a login and refused it: the stored credentials are
    # wrong, as opposed to the server being unreachable.
    login_rejected = False

    def __init__(self, hass: HomeAssistant, config: dict) -> None:
        """Initialize the account."""
        self._config = config
        self.hass = hass
        self.http = aiohttp_client.async_get_clientsession(hass)
        self._login_lock = Lock()

    def get_config(self, key, default=None) -> str:
        """Return the config of the account."""
        val = self._config.get(key)
        if val is not None:
            return val
        domain_data = self.hass.data.get(DOMAIN) or {}
        global_config = domain_data.get("config") or {}
        return global_config.get(key, default)

    @property
    def phone(self) -> str:
        """Return the phone of the account."""
        return self._config.get(CONF_PHONE)

    @property
    def email(self) -> str:
        """Return the email of the account, empty when signing in by phone."""
        return self._config.get(CONF_EMAIL) or ""

    @property
    def identifier(self) -> str:
        """Return a human-readable account identifier, for log messages."""
        if self.email:
            return self.email
        return f"+{self._config.get(CONF_PHONE_IAC)}{self.phone}"

    @property
    def password(self) -> str:
        """Return the password of the account."""
        pwd = self._config.get(CONF_PASSWORD)
        # Keep a value that is already the RSA output: 1024-bit key, 128 bytes.
        if len(pwd) == 172:
            try:
                if len(base64.b64decode(pwd, validate=True)) == 128:
                    return pwd
            except ValueError:
                pass
        return self.encrypt_password(pwd)

    @property
    def uid(self):
        """Return the unique id of the account.

        The phone form is unchanged so existing config entries keep matching
        their unique_id across upgrades.
        """
        if self.email:
            return f"email-{self.email}"
        return f"{self._config.get(CONF_PHONE_IAC)}-{self.phone}"

    @property
    def token(self) -> str:
        """Return the token of the account."""
        return self._config.get(CONF_TOKEN) or ""

    @property
    def update_interval(self) -> datetime.timedelta:
        """Return the update interval of the account. Default is 1 minute."""
        interval = (
            self.get_config(CONF_UPDATE_INTERVAL)
            or self.get_config(CONF_SCAN_INTERVAL)
            or SCAN_INTERVAL
        )
        return Helper.calculate_update_interval(interval)

    def api_url(self, api="") -> str:
        """Return the full url of the api."""
        url = urlparse(api)
        if url.scheme:
            # The token goes with every request: only CatLink servers get it.
            host = url.hostname or ""
            if url.scheme != "https" or not (
                host == "catlinks.cn" or host.endswith(".catlinks.cn")
            ):
                raise ValueError(f"Not a CatLink API URL: {api}")
            return api
        bas = self.get_config(CONF_API_BASE) or DEFAULT_API_BASE
        return f"{bas.rstrip('/')}/{api.lstrip('/')}"

    async def request(self, api, pms=None, method="GET", **kwargs) -> dict:
        """Request the api."""
        method = method.upper()
        url = self.api_url(api)
        retried = kwargs.pop("_retried", False)
        request_token = self.token
        kws = {
            "timeout": 60,
            "headers": {
                "language": self.get_config(CONF_LANGUAGE, "en_US"),
                "User-Agent": "CATLINK/4.1.5 (iPhone; iOS 26.2.1; Scale/3.00)",
                "app_version": "4.1.5",
                "system_version": "26.2.1",
                "token": request_token,
            },
        }
        kws.update(kwargs)
        # Keep the unsigned params: a re-login retry must sign them afresh.
        # Booleans go out as "true"/"false", as the official app sends them.
        unsigned = {
            k: str(v).lower() if isinstance(v, bool) else v
            for k, v in (pms or {}).items()
        }
        pms = dict(unsigned)
        pms["noncestr"] = int(time.time() * 1000)
        if request_token:
            pms[CONF_TOKEN] = request_token
        pms["sign"] = self.params_sign(pms)
        if method in ["GET", "POST_GET"]:
            kws["params"] = pms
        else:
            kws["data"] = pms
        http_method = "POST" if method == "POST_GET" else method
        try:
            req = await self.http.request(http_method, url, **kws)
            result = await req.json() or {}
            if not isinstance(result, dict):
                _LOGGER.warning("Invalid API response for %s: expected an object", api)
                return {}
            if api in (LOGIN_API_EMAIL, LOGIN_API_PHONE):
                # The login reply carries the session token and account details.
                _LOGGER.debug(
                    "API response %s %s: returnCode=%s msg=%s",
                    method,
                    api,
                    result.get("returnCode"),
                    result.get("msg"),
                )
            else:
                _LOGGER.debug(
                    "API response %s %s: %s",
                    method,
                    api,
                    async_redact_data(result, {CONF_TOKEN}),
                )

            # Handle token expiration (1002: Illegal token)
            if result.get("returnCode") == 1002 and not retried:
                _LOGGER.info(
                    "Token expired (1002), attempting re-login for %s", self.identifier
                )
                # Supplemental device and cat requests run concurrently. Only
                # renew the token if another request has not already done it.
                async with self._login_lock:
                    renewed = bool(self.token) and self.token != request_token
                    if not renewed:
                        renewed = await self.async_login()
                if renewed:
                    return await self.request(
                        api, unsigned, method, _retried=True, **kwargs
                    )

            return result
        except (ClientError, TimeoutError, ValueError) as exc:  # noqa: UP041
            _LOGGER.error("Request api failed: %s", [method, url, exc])
        return {}

    async def async_login(self) -> bool:
        """Login the account, by email or by phone depending on the config."""
        if self.email:
            api = LOGIN_API_EMAIL
            pms = {
                "platform": "ANDROID",
                "email": self.email,
                "password": self.password,
            }
        else:
            api = LOGIN_API_PHONE
            pms = {
                "platform": "ANDROID",
                "internationalCode": self._config.get(CONF_PHONE_IAC),
                "mobile": str(self.phone),
                "password": self.password,
            }
        self._config.update(
            {
                CONF_TOKEN: None,
            }
        )
        # _retried: a 1002 here must not trigger another login, recursively.
        rsp = await self.request(api, pms, "POST", _retried=True)
        tok = (rsp.get("data") or {}).get("token")
        self.login_rejected = bool(rsp) and not tok
        if not tok:
            # Never log pms here: it carries the encrypted password.
            _LOGGER.error("Login %s failed: %s", self.identifier, rsp)
            return False
        self._config.update(
            {
                CONF_TOKEN: tok,
            }
        )
        await self.async_check_auth(True)
        return True

    async def async_check_auth(self, save=False) -> dict:
        """Check the auth of the account."""
        fnm = f"{DOMAIN}/auth-{self.uid}.json"
        sto = Store(self.hass, 1, fnm)
        old = await sto.async_load() or {}
        if save:
            cfg = {
                CONF_PHONE: self.phone,
                CONF_TOKEN: self.token,
            }
            if cfg.get(CONF_TOKEN) == old.get(CONF_TOKEN):
                cfg["update_at"] = old.get("update_at")
            else:
                cfg["update_at"] = f"{datetime.datetime.today()}"
            await sto.async_save(cfg)
            return cfg
        if old.get(CONF_TOKEN):
            self._config.update(
                {
                    CONF_TOKEN: old.get(CONF_TOKEN),
                }
            )
        else:
            await self.async_login()
        return old

    async def get_devices(self) -> list | None:
        """Get the devices of the account, or None when they cannot be listed."""
        if not self.token:
            if not await self.async_login():
                return None
        # The current app lists devices with sortedListV2: data is a plain list.
        rsp = await self.request("token/device/union/sortedListV2")
        if rsp.get("returnCode") == 0 and isinstance(rsp.get("data"), list):
            return rsp["data"]
        api = "token/device/union/list/sorted"
        rsp = await self.request(api, {"type": "NONE"})
        if rsp.get("returnCode") != 0:
            _LOGGER.warning("Got devices for %s failed: %s", self.identifier, rsp)
            return None
        return (rsp.get("data") or {}).get(CONF_DEVICES) or []

    async def get_cats(self, timezone_id: str | None = None) -> list:
        """Get the cats of the account."""
        if not self.token:
            if not await self.async_login():
                return []
        api = "token/pet/health/v3/cats"
        params: dict[str, str] = {}
        if timezone_id:
            params["timezoneId"] = timezone_id
        rsp = await self.request(api, params)
        cats = (rsp.get("data") or {}).get("cats") or []
        if not cats:
            # A shared account may have no cats: not worth a warning every poll.
            log = _LOGGER.debug if rsp.get("returnCode") == 0 else _LOGGER.warning
            log("Got no cats for %s: %s", self.identifier, rsp)
        return cats

    async def get_cat_summary_simple(
        self, pet_id: str, date: str, timezone_id: str | None
    ) -> dict:
        """Get the day cards (weight, toilet, drink, diet) of the app's cat page."""
        if not self.token:
            if not await self.async_login():
                return {}
        # The server answers 1000 without lastRequestTime, which the app always sends.
        params = {"petId": pet_id, "date": date, "lastRequestTime": ""}
        if timezone_id:
            params["timezoneId"] = timezone_id
        rsp = await self.request("token/pet/data/chart/summarySimple", params)
        return (rsp.get("data") or {}).get("petSummarySimpleVO") or {}

    async def get_pet_info(self, pet_id: str) -> dict:
        """Get the pet profile, as the app's cat edit page shows it."""
        if not self.token:
            if not await self.async_login():
                return {}
        rsp = await self.request("token/pet/info", {"petId": pet_id})
        return (rsp.get("data") or {}).get("pet") or {}

    async def get_cat_health_status(
        self, pet_id: str, date: str, timezone_id: str | None
    ) -> dict:
        """Get the overall cat health status, as the app's cat page shows it."""
        if not self.token:
            if not await self.async_login():
                return {}
        params = {"petId": pet_id, "date": date}
        if timezone_id:
            params["timezoneId"] = timezone_id
        rsp = await self.request("token/pet/data/chart/healthStatus", params)
        return rsp.get("data") or {}

    @staticmethod
    def params_sign(pms: dict) -> str:
        """Sign the params."""
        lst = list(pms.items())
        lst.sort()
        pms = [f"{k}={v}" for k, v in lst]
        pms.append(f"key={SIGN_KEY}")
        pms = "&".join(pms)
        return hashlib.md5(pms.encode()).hexdigest().upper()

    @staticmethod
    def encrypt_password(pwd) -> str:
        """Encrypt the password."""
        pwd = f"{pwd}"
        md5 = hashlib.md5(pwd.encode()).hexdigest().lower()
        sha = hashlib.sha1(md5.encode()).hexdigest().upper()
        pub = serialization.load_der_public_key(
            base64.b64decode(RSA_PUBLIC_KEY), default_backend()
        )
        pad = padding.PKCS1v15()
        return base64.b64encode(pub.encrypt(sha.encode(), pad)).decode()
