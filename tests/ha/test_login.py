"""Login: portal outages must not look like wrong credentials."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.schulportal_hessen.api import (
    SphAuthError,
    SphClient,
    SphConnectionError,
)
from custom_components.schulportal_hessen.config_flow import SphConfigFlow

REDIRECT = {"Location": "https://start.schulportal.hessen.de/x"}


def make_session(*responses: tuple[int, dict[str, str]], cookies: tuple[str, ...] = ()):
    """Session answering login's POST, HEAD, HEAD with the given (status, headers)."""
    contexts = []
    for status, headers in responses:
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=MagicMock(status=status, headers=headers))
        context.__aexit__ = AsyncMock(return_value=False)
        contexts.append(context)
    session = MagicMock()
    session.post.side_effect = contexts[:1]
    session.head.side_effect = contexts[1:]
    session.cookie_jar.filter_cookies.return_value = dict.fromkeys(cookies, "x")
    return session


@pytest.mark.parametrize(
    "responses",
    [
        [(503, {})],
        [(429, {})],
        [(200, {}), (503, {})],
        [(200, {}), (302, REDIRECT), (502, {})],
    ],
)
async def test_outage_during_login_is_a_connection_error(responses) -> None:
    with pytest.raises(SphConnectionError):
        await SphClient(make_session(*responses), "1", "u", "p").login()


@pytest.mark.parametrize(
    "responses", [[(200, {}), (200, {})], [(200, {}), (302, REDIRECT), (302, {})]]
)
async def test_rejected_login_is_an_auth_error(responses) -> None:
    with pytest.raises(SphAuthError):
        await SphClient(make_session(*responses), "1", "u", "p").login()


async def test_successful_login() -> None:
    session = make_session((302, {}), (302, REDIRECT), (302, {}), cookies=("sid",))
    await SphClient(session, "1", "u", "p").login()


async def test_outage_retries_setup_without_reauth(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    session = make_session((503, {}), (503, {}))
    with patch(
        "custom_components.schulportal_hessen.async_create_clientsession", return_value=session
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()


async def test_login_check_does_not_close_shared_session(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    flow = SphConfigFlow()
    flow.hass = hass
    with patch(
        "custom_components.schulportal_hessen.config_flow.SphClient", return_value=AsyncMock()
    ):
        assert await flow._check_login("1", "u", "p") is None
    assert "closes the Home Assistant aiohttp session" not in caplog.text
