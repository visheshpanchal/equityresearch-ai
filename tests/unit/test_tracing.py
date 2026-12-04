from collections.abc import Iterator
from typing import Any

import langfuse
import pytest
from langfuse import get_client
from langfuse._client.resource_manager import LangfuseResourceManager
from pydantic import ValidationError

from equityresearch.config import Settings
from equityresearch.tracing import setup_tracing

PUBLIC_KEY = "pk-lf-test"
SECRET_KEY = "sk-lf-test"
BASE_URL = "http://localhost:3000"


@pytest.fixture
def tracing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Env vars win over `.env`, so tests don't depend on the developer's file."""
    monkeypatch.setenv("TRACING", "true")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", PUBLIC_KEY)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET_KEY)
    monkeypatch.setenv("LANGFUSE_CALLBACK_URL", BASE_URL)


@pytest.fixture
def fake_langfuse(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replaces `langfuse.Langfuse` and records the kwargs it was built with."""
    calls: list[dict[str, Any]] = []

    def _fake(**kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(langfuse, "Langfuse", _fake)
    return calls


@pytest.fixture
def reset_langfuse() -> Iterator[None]:
    LangfuseResourceManager.reset()
    yield
    LangfuseResourceManager.reset()


def test_tracing_disabled_does_not_create_client(
    monkeypatch: pytest.MonkeyPatch, fake_langfuse: list[dict[str, Any]]
) -> None:
    monkeypatch.setenv("TRACING", "false")
    setup_tracing()
    assert fake_langfuse == []


def test_tracing_enabled_creates_client_with_plain_strings(
    tracing_env: None, fake_langfuse: list[dict[str, Any]]
) -> None:
    setup_tracing()
    assert fake_langfuse == [
        {"public_key": PUBLIC_KEY, "secret_key": SECRET_KEY, "base_url": BASE_URL}
    ]
    # Keys must be unwrapped, not SecretStr (which prints as "**********").
    assert all(isinstance(v, str) for v in fake_langfuse[0].values())


def test_tracing_enabled_registers_client_for_get_client(
    tracing_env: None, reset_langfuse: None, caplog: pytest.LogCaptureFixture
) -> None:
    """Regression: "No Langfuse client with public key ... has been initialized"."""
    setup_tracing()

    assert PUBLIC_KEY in LangfuseResourceManager._instances
    client = get_client(public_key=PUBLIC_KEY)
    assert client._tracing_enabled
    assert "has been initialized" not in caplog.text


def test_tracing_enabled_requires_langfuse_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, tracing=True)


def test_tracing_disabled_needs_no_langfuse_settings() -> None:
    s = Settings(_env_file=None, tracing=False)
    assert s.langfuse_public_key is None
