"""Tests for CatLink Account module."""

from datetime import timedelta
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant.const import CONF_DEVICES, CONF_EMAIL, CONF_PASSWORD, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.catlink.const import (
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
    SCAN_INTERVAL,
)
from custom_components.catlink.modules.account import Account


@pytest.fixture
def account_config():
    """Sample account config."""
    return {
        CONF_PHONE_IAC: "86",
        CONF_PHONE: "13812345678",
        CONF_PASSWORD: "testpass",
        CONF_TOKEN: "existing-token",
    }


@pytest.fixture
def mock_http_session():
    """Mock aiohttp client session."""
    with patch(
        "custom_components.catlink.modules.account.aiohttp_client.async_get_clientsession"
    ) as mock_create:
        session = MagicMock()
        mock_create.return_value = session
        yield session


@pytest.fixture
def account(hass, account_config, mock_http_session):
    """Create Account instance with mocked HTTP."""
    return Account(hass, account_config)


class TestAccountProperties:
    """Tests for Account properties."""

    def test_phone(self, account) -> None:
        """Test phone property."""
        assert account.phone == "13812345678"

    def test_uid(self, account) -> None:
        """Test uid property."""
        assert account.uid == "86-13812345678"

    def test_token(self, account) -> None:
        """Test token property."""
        assert account.token == "existing-token"

    def test_token_empty_when_missing(self, hass, mock_http_session) -> None:
        """Test token returns empty string when not in config."""
        config = {CONF_PHONE_IAC: "86", CONF_PHONE: "13812345678", CONF_PASSWORD: "pwd"}
        acc = Account(hass, config)
        assert acc.token == ""

    async def test_uses_shared_http_session(self, hass, account_config) -> None:
        """Test accounts share Home Assistant's session instead of leaking one each."""
        assert Account(hass, account_config).http is async_get_clientsession(hass)


class TestAccountGetConfig:
    """Tests for Account get_config."""

    def test_get_config_from_account(self, account) -> None:
        """Test get_config returns value from account config."""
        assert account.get_config(CONF_PHONE) == "13812345678"

    def test_get_config_from_global(self, hass, mock_http_session) -> None:
        """Test get_config falls back to global config."""
        hass.data[DOMAIN] = {"config": {CONF_LANGUAGE: "en_US"}}
        config = {CONF_PHONE_IAC: "86", CONF_PHONE: "13812345678", CONF_PASSWORD: "pwd"}
        acc = Account(hass, config)
        assert acc.get_config(CONF_LANGUAGE) == "en_US"

    def test_get_config_default(self, account) -> None:
        """Test get_config returns default when key missing."""
        assert account.get_config("missing_key", "default") == "default"


class TestAccountUpdateInterval:
    """Tests for Account update_interval."""

    def test_update_interval_from_config(self, hass, mock_http_session) -> None:
        """Test update_interval from account config."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "pwd",
            CONF_UPDATE_INTERVAL: 120,
        }
        acc = Account(hass, config)
        assert acc.update_interval == timedelta(seconds=120)

    def test_update_interval_from_global(self, hass, mock_http_session) -> None:
        """Test update_interval falls back to global config."""
        hass.data[DOMAIN] = {"config": {CONF_UPDATE_INTERVAL: 90}}
        config = {CONF_PHONE_IAC: "86", CONF_PHONE: "13812345678", CONF_PASSWORD: "pwd"}
        acc = Account(hass, config)
        assert acc.update_interval == timedelta(seconds=90)

    def test_update_interval_default(self, account) -> None:
        """Test update_interval defaults to SCAN_INTERVAL."""
        assert account.update_interval == SCAN_INTERVAL


class TestAccountApiUrl:
    """Tests for Account api_url."""

    def test_api_url_relative_path(self, account) -> None:
        """Test api_url builds URL from base and path."""
        url = account.api_url("token/device/list")
        assert url == f"{DEFAULT_API_BASE.rstrip('/')}/token/device/list"

    def test_api_url_absolute_catlink_https(self, account) -> None:
        """Test api_url returns an https CatLink URL as-is."""
        url = "https://app-usa.catlinks.cn/api/token/device/info"
        assert account.api_url(url) == url

    @pytest.mark.parametrize(
        "url",
        [
            "https://other.api/endpoint",
            "http://app.catlinks.cn/api/endpoint",
            "https://catlinks.cn.evil.com/endpoint",
        ],
    )
    def test_api_url_rejects_foreign_url(self, account, url) -> None:
        """Test api_url refuses URLs the token must not be sent to."""
        with pytest.raises(ValueError):
            account.api_url(url)

    def test_api_url_custom_base(self, hass, mock_http_session) -> None:
        """Test api_url uses custom API base from config."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "pwd",
            CONF_API_BASE: "https://custom.api/v1/",
        }
        acc = Account(hass, config)
        url = acc.api_url("login")
        assert url == "https://custom.api/v1/login"


class TestAccountParamsSign:
    """Tests for Account.params_sign static method."""

    def test_params_sign_deterministic(self) -> None:
        """Test params_sign produces consistent output."""
        pms = {"a": "1", "b": "2"}
        sig1 = Account.params_sign(pms)
        sig2 = Account.params_sign(pms)
        assert sig1 == sig2
        assert len(sig1) == 32
        assert sig1.isupper()

    def test_params_sign_different_inputs_different_output(self) -> None:
        """Test params_sign differs for different params."""
        sig1 = Account.params_sign({"a": "1"})
        sig2 = Account.params_sign({"a": "2"})
        assert sig1 != sig2


class TestAccountEncryptPassword:
    """Tests for Account.encrypt_password static method."""

    def test_encrypt_password_returns_base64(self) -> None:
        """Test encrypt_password returns base64 string."""
        result = Account.encrypt_password("short")
        assert isinstance(result, str)
        assert len(result) > 0
        try:
            import base64

            base64.b64decode(result)
        except Exception:
            pytest.fail("Result should be valid base64")

    def test_encrypt_password_same_length_for_same_input(self) -> None:
        """Test encrypt_password produces consistent output length for same input."""
        r1 = Account.encrypt_password("test123")
        r2 = Account.encrypt_password("test123")
        assert len(r1) == len(r2)
        assert len(r1) > 50


class TestAccountPassword:
    """Tests for Account password property (encryption of short passwords)."""

    def test_short_password_gets_encrypted(self, hass, mock_http_session) -> None:
        """Test password <= 16 chars is encrypted."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "short",
        }
        acc = Account(hass, config)
        pwd = acc.password
        assert pwd != "short"
        assert len(pwd) > 16

    def test_long_password_gets_encrypted(self, hass, mock_http_session) -> None:
        """Test a plain password longer than 16 chars is encrypted too (#60)."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "a" * 20,
        }
        acc = Account(hass, config)
        assert len(acc.password) == 172

    def test_encrypted_password_unchanged(self, hass, mock_http_session) -> None:
        """Test a stored value that is already the RSA output is sent as-is."""
        encrypted = Account.encrypt_password("secret")
        config = {CONF_EMAIL: "user@example.com", CONF_PASSWORD: encrypted}
        acc = Account(hass, config)
        assert acc.password == encrypted


class TestAccountRequest:
    """Tests for Account request method."""

    async def test_parallel_expired_requests_share_one_login(self, account) -> None:
        """Requests sent with the same expired token must not invalidate each other."""
        arrived = 0
        all_arrived = asyncio.Event()

        async def mock_request(method, url, **kwargs):
            nonlocal arrived
            old = kwargs["params"][CONF_TOKEN] == "existing-token"
            if old:
                arrived += 1
                if arrived == 6:
                    all_arrived.set()
                await all_arrived.wait()
            response = MagicMock()
            response.json = AsyncMock(return_value={"returnCode": 1002 if old else 0})
            return response

        async def login():
            await asyncio.sleep(0)
            account._config[CONF_TOKEN] = "new-token"
            return True

        account.http.request = mock_request
        with patch.object(account, "async_login", side_effect=login) as mock_login:
            results = await asyncio.gather(*(account.request("api") for _ in range(6)))
        assert results == [{"returnCode": 0}] * 6
        mock_login.assert_awaited_once()

    @pytest.mark.parametrize("payload", [[], ["bad"], "unavailable"])
    async def test_non_object_response_is_a_request_failure(self, account, payload):
        """A proxy or malformed server reply must not crash the polling loop."""
        response = MagicMock()
        response.json = AsyncMock(return_value=payload)
        account.http.request = AsyncMock(return_value=response)
        assert await account.request("api") == {}

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_get_returns_json(self, account) -> None:
        """Test request GET returns parsed JSON."""
        request_kwargs = {}

        async def mock_request(method, url, **kwargs):
            request_kwargs.clear()
            request_kwargs.update(kwargs)
            resp = MagicMock()
            resp.json = AsyncMock(return_value={"returnCode": 0, "data": {}})
            return resp

        account.http.request = mock_request

        result = await account.request("token/device/list", {"type": "NONE"})

        assert result == {"returnCode": 0, "data": {}}
        params = request_kwargs.get("params") or {}
        assert "noncestr" in params

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_includes_token_in_params(self, account) -> None:
        """Test request includes token in params when present."""
        call_params = {}

        async def mock_request(method, url, **kwargs):
            call_params.update(kwargs)
            resp = MagicMock()
            resp.json = AsyncMock(return_value={})
            return resp

        account.http.request = mock_request
        await account.request("api", {"key": "val"})

        params = call_params.get("params") or call_params.get("data") or {}
        assert CONF_TOKEN in params
        assert params[CONF_TOKEN] == "existing-token"

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_sends_booleans_lowercase(self, account) -> None:
        """Test booleans go out as "true"/"false", like the official app sends."""
        call_params = {}

        async def mock_request(method, url, **kwargs):
            call_params.update(kwargs)
            resp = MagicMock()
            resp.json = AsyncMock(return_value={})
            return resp

        account.http.request = mock_request
        await account.request("api", {"on": True, "off": False}, "POST")

        assert call_params["data"]["on"] == "true"
        assert call_params["data"]["off"] == "false"

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_relogs_in_and_retries_on_expired_token(
        self, account
    ) -> None:
        """Test a 1002 response re-logs in and retries once with a fresh signature."""
        calls = []

        async def mock_request(method, url, **kwargs):
            calls.append(kwargs)
            resp = MagicMock()
            code = 1002 if len(calls) == 1 else 0
            resp.json = AsyncMock(return_value={"returnCode": code})
            return resp

        async def mock_login():
            account._config[CONF_TOKEN] = "new-token"
            return True

        account.http.request = mock_request
        with patch.object(account, "async_login", side_effect=mock_login):
            result = await account.request("api", {"key": "val"}, "POST_GET")

        assert result == {"returnCode": 0}
        retry = calls[1]["params"]
        assert retry[CONF_TOKEN] == "new-token"
        unsigned = {k: v for k, v in retry.items() if k != "sign"}
        assert retry["sign"] == account.params_sign(unsigned)


class TestAccountRequestLogging:
    """Tests that API replies are logged without secrets."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_tokens_are_not_logged(self, account, caplog) -> None:
        """Test login replies log only their code and other replies redact tokens."""

        async def mock_request(method, url, **kwargs):
            resp = MagicMock()
            resp.json = AsyncMock(
                return_value={"returnCode": 0, "data": {"token": "secret-tok"}}
            )
            return resp

        account.http.request = mock_request
        caplog.set_level("DEBUG", logger="custom_components.catlink")
        await account.request(LOGIN_API_EMAIL, {}, "POST")
        await account.request("token/device/info", {"deviceId": "1"})

        assert "secret-tok" not in caplog.text
        assert "returnCode=0" in caplog.text
        assert "**REDACTED**" in caplog.text


class TestAccountAsyncLogin:
    """Tests for Account async_login."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_success(self, account) -> None:
        """Test async_login succeeds with valid token in response."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            with patch.object(
                account, "async_check_auth", new_callable=AsyncMock
            ) as mock_check:
                mock_request.return_value = {
                    "data": {"token": "new-token"},
                    "returnCode": 0,
                }
                result = await account.async_login()

                assert result is True
                assert account.token == "new-token"
                mock_check.assert_called_once_with(True)

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_answered_with_1002_does_not_recurse(self, account) -> None:
        """Test a login answered with 1002 fails once instead of re-logging in."""
        calls = []

        async def mock_request(method, url, **kwargs):
            calls.append(url)
            resp = MagicMock()
            resp.json = AsyncMock(return_value={"returnCode": 1002})
            return resp

        account.http.request = mock_request

        assert await account.async_login() is False
        assert len(calls) == 1

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_fails_no_token(self, account) -> None:
        """Test async_login returns False when no token in response."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"data": {}, "returnCode": 0}
            result = await account.async_login()

            assert result is False
            assert account.token == ""

    @pytest.mark.parametrize(
        ("reply", "rejected"),
        [
            ({"returnCode": 1001, "msg": "Wrong password", "data": None}, True),
            ({}, False),  # no answer: network error, not the credentials
        ],
    )
    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_rejected_only_when_catlink_answers(
        self, account, reply, rejected
    ) -> None:
        """Test a refused login is told apart from an unreachable server."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = reply
            assert await account.async_login() is False

        assert account.login_rejected is rejected

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_by_phone_uses_phone_endpoint(self, account) -> None:
        """Test a phone account posts mobile + internationalCode."""
        with (
            patch.object(account, "request", new_callable=AsyncMock) as mock_request,
            patch.object(account, "async_check_auth", new_callable=AsyncMock),
        ):
            mock_request.return_value = {"data": {"token": "tok"}}
            await account.async_login()

            api, pms, method = mock_request.call_args[0]
            assert api == LOGIN_API_PHONE
            assert method == "POST"
            assert pms["mobile"] == "13812345678"
            assert pms["internationalCode"] == "86"
            assert "email" not in pms

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_login_by_email_uses_email_endpoint(
        self, hass, mock_http_session
    ) -> None:
        """Test an email account posts to login/email with the address."""
        acc = Account(hass, {CONF_EMAIL: "user@example.com", CONF_PASSWORD: "testpass"})
        with (
            patch.object(acc, "request", new_callable=AsyncMock) as mock_request,
            patch.object(acc, "async_check_auth", new_callable=AsyncMock),
        ):
            mock_request.return_value = {"data": {"token": "tok"}}
            result = await acc.async_login()

            assert result is True
            api, pms, method = mock_request.call_args[0]
            assert api == LOGIN_API_EMAIL
            assert method == "POST"
            assert pms["email"] == "user@example.com"
            assert pms["platform"] == "ANDROID"
            assert "mobile" not in pms
            assert "internationalCode" not in pms


class TestAccountIdentity:
    """Tests for how an account identifies itself by email or phone."""

    @pytest.fixture
    def email_account(self, hass, mock_http_session):
        """Create an email-based Account."""
        return Account(
            hass, {CONF_EMAIL: "user@example.com", CONF_PASSWORD: "testpass"}
        )

    def test_email_account_properties(self, email_account) -> None:
        """Test an email account exposes its address and derived uid."""
        assert email_account.email == "user@example.com"
        assert email_account.uid == "email-user@example.com"
        assert email_account.identifier == "user@example.com"

    def test_phone_account_properties(self, account) -> None:
        """Test a phone account reports no email and keeps its legacy uid."""
        assert account.email == ""
        assert account.uid == "86-13812345678"
        assert account.identifier == "+8613812345678"

    def test_phone_uid_format_is_unchanged(self, account) -> None:
        """Test the phone uid keeps its old shape so entries keep matching."""
        assert account.uid == f"{account._config[CONF_PHONE_IAC]}-{account.phone}"


class TestAccountGetDevices:
    """Tests for Account get_devices."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_devices_returns_list(self, account) -> None:
        """Test get_devices returns the plain list sortedListV2 answers with."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {
                "returnCode": 0,
                "data": [{"id": "dev1", "deviceName": "Litter Box"}],
            }
            devices = await account.get_devices()

            assert devices == [{"id": "dev1", "deviceName": "Litter Box"}]
            mock_request.assert_called_once_with("token/device/union/sortedListV2")

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_devices_falls_back_to_old_list(self, account) -> None:
        """Test get_devices uses union/list/sorted when sortedListV2 fails."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.side_effect = [
                {"returnCode": 1000, "msg": "error"},
                {"returnCode": 0, "data": {CONF_DEVICES: [{"id": "dev1"}]}},
            ]
            assert await account.get_devices() == [{"id": "dev1"}]
            assert mock_request.call_args.args[0] == "token/device/union/list/sorted"

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [
            ({"returnCode": 0, "data": {CONF_DEVICES: []}}, []),
            ({"returnCode": 1000, "msg": "error"}, None),
            ({}, None),
        ],
    )
    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_devices_tells_empty_from_failed(
        self, account, reply, expected
    ) -> None:
        """Test an empty account gives [] and a failed listing gives None."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = reply
            assert await account.get_devices() == expected

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_devices_login_when_no_token(
        self, hass, mock_http_session
    ) -> None:
        """Test get_devices calls async_login when token is empty."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "short",
        }
        acc = Account(hass, config)
        acc._config[CONF_TOKEN] = None

        with patch.object(acc, "async_login", new_callable=AsyncMock) as mock_login:
            mock_login.return_value = False
            devices = await acc.get_devices()

            assert devices is None
            mock_login.assert_called_once()


class TestAccountGetCats:
    """Tests for Account get_cats."""

    async def test_null_data_does_not_crash(self, account):
        """CatLink error replies can include an explicit null data field."""
        with patch.object(
            account, "request", return_value={"returnCode": 1000, "data": None}
        ):
            assert await account.get_cats() == []

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_cats_returns_list(self, account) -> None:
        """Test get_cats returns cats list from API."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {
                "returnCode": 0,
                "data": {"cats": [{"id": "cat1", "petName": "Zulu"}]},
            }
            cats = await account.get_cats("Europe/Belgrade")

            assert cats == [{"id": "cat1", "petName": "Zulu"}]
            mock_request.assert_called_once()

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_cats_login_when_no_token(self, hass, mock_http_session) -> None:
        """Test get_cats calls async_login when token is empty."""
        config = {
            CONF_PHONE_IAC: "86",
            CONF_PHONE: "13812345678",
            CONF_PASSWORD: "short",
        }
        acc = Account(hass, config)
        acc._config[CONF_TOKEN] = None

        with patch.object(acc, "async_login", new_callable=AsyncMock) as mock_login:
            mock_login.return_value = False
            cats = await acc.get_cats("Europe/Belgrade")

            assert cats == []
            mock_login.assert_called_once()

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_cats_no_warning_when_account_has_none(
        self, account, caplog
    ) -> None:
        """Test an account without cats is not reported as a failure."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"returnCode": 0, "data": {"cats": []}}
            assert await account.get_cats() == []
        assert "WARNING" not in caplog.text


class TestAccountGetCatSummarySimple:
    """Tests for Account get_cat_summary_simple."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_get_cat_summary_simple_returns_data(self, account) -> None:
        """Test get_cat_summary_simple calls the app's chart endpoint."""
        with patch.object(account, "request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {
                "returnCode": 0,
                "data": {"petSummarySimpleVO": {"drinkInfo": {"drinkCount": 2}}},
            }
            summary = await account.get_cat_summary_simple(
                "169004", "2026-02-06", "Europe/Belgrade"
            )

            assert summary == {"drinkInfo": {"drinkCount": 2}}
            mock_request.assert_called_once_with(
                "token/pet/data/chart/summarySimple",
                {
                    "petId": "169004",
                    "date": "2026-02-06",
                    "lastRequestTime": "",
                    "timezoneId": "Europe/Belgrade",
                },
            )


class TestAccountAsyncCheckAuth:
    """Tests for Account async_check_auth."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_check_auth_save_stores_token(self, account) -> None:
        """Test async_check_auth with save=True stores token to Store."""
        with patch("custom_components.catlink.modules.account.Store") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.async_load = AsyncMock(return_value={})
            mock_store.async_save = AsyncMock()
            mock_store_cls.return_value = mock_store

            result = await account.async_check_auth(save=True)

            assert result[CONF_PHONE] == "13812345678"
            assert result[CONF_TOKEN] == "existing-token"
            mock_store.async_save.assert_called_once()
            saved = mock_store.async_save.call_args[0][0]
            assert saved[CONF_TOKEN] == "existing-token"

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_check_auth_load_restores_token_from_store(self, account) -> None:
        """Test async_check_auth loads token from Store when present."""
        with patch("custom_components.catlink.modules.account.Store") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.async_load = AsyncMock(
                return_value={CONF_PHONE: "13812345678", CONF_TOKEN: "stored-token"}
            )
            mock_store_cls.return_value = mock_store

            with patch.object(
                account, "async_login", new_callable=AsyncMock
            ) as mock_login:
                result = await account.async_check_auth(save=False)

                assert account.token == "stored-token"
                mock_login.assert_not_called()
                assert result[CONF_TOKEN] == "stored-token"

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_check_auth_calls_login_when_store_empty(self, account) -> None:
        """Test async_check_auth calls async_login when Store has no token."""
        with patch("custom_components.catlink.modules.account.Store") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.async_load = AsyncMock(return_value={})
            mock_store_cls.return_value = mock_store

            with patch.object(
                account, "async_login", new_callable=AsyncMock
            ) as mock_login:
                mock_login.return_value = True
                await account.async_check_auth(save=False)

                mock_login.assert_called_once()


class TestAccountRequestErrors:
    """Tests for Account request error handling."""

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_returns_empty_on_connector_error(self, account) -> None:
        """Test request returns empty dict on ClientConnectorError."""
        from aiohttp import ClientConnectorError

        async def mock_request_fail(*args, **kwargs):
            raise ClientConnectorError(MagicMock(), OSError("Connection refused"))

        account.http.request = mock_request_fail

        result = await account.request("token/device/list")

        assert result == {}

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_returns_empty_on_timeout(self, account) -> None:
        """Test request returns empty dict on TimeoutError."""

        async def mock_request_timeout(*args, **kwargs):
            raise TimeoutError("Request timed out")

        account.http.request = mock_request_timeout

        result = await account.request("token/device/list")

        assert result == {}

    @pytest.mark.usefixtures("enable_custom_integrations")
    async def test_request_returns_empty_when_json_is_none(self, account) -> None:
        """Test request returns empty dict when response json is None."""

        async def mock_request_json_none(*args, **kwargs):
            resp = MagicMock()
            resp.json = AsyncMock(return_value=None)
            return resp

        account.http.request = mock_request_json_none

        result = await account.request("token/device/list")

        assert result == {}
