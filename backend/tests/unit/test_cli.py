import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

import app.cli as cli_module
from app.models.user import User


class _SessionCtx:
    def __init__(self, session: AsyncMock) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncMock:
        return self._session

    async def __aexit__(self, *_args: object) -> None:
        return None


@pytest.mark.asyncio
async def test_create_initial_admin_success(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_db = AsyncMock()
    mock_db.scalar.return_value = 0
    mock_db.add = MagicMock()

    monkeypatch.setattr("builtins.input", lambda _prompt: "admin@vaultrag.io")
    passwords = iter(["StrongPass123!", "StrongPass123!"])
    monkeypatch.setattr(cli_module.getpass, "getpass", lambda _prompt: next(passwords))
    monkeypatch.setattr(cli_module, "AsyncSessionLocal", lambda: _SessionCtx(mock_db))

    exit_code = await cli_module.create_initial_admin()
    assert exit_code == 0
    mock_db.add.assert_called_once()
    added_user = mock_db.add.call_args.args[0]
    assert isinstance(added_user, User)
    assert added_user.email == "admin@vaultrag.io"
    assert added_user.role == "admin"
    mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_initial_admin_rejects_mismatch_invalid_and_nonempty_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "admin@vaultrag.io")
    passwords = iter(["StrongPass123!", "DifferentPass!"])
    monkeypatch.setattr(cli_module.getpass, "getpass", lambda _prompt: next(passwords))
    assert await cli_module.create_initial_admin() == 1

    passwords = iter(["short", "short"])
    monkeypatch.setattr(cli_module.getpass, "getpass", lambda _prompt: next(passwords))
    assert await cli_module.create_initial_admin() == 1

    mock_db = AsyncMock()
    mock_db.scalar.return_value = 1
    passwords = iter(["StrongPass123!", "StrongPass123!"])
    monkeypatch.setattr(cli_module.getpass, "getpass", lambda _prompt: next(passwords))
    monkeypatch.setattr(cli_module, "AsyncSessionLocal", lambda: _SessionCtx(mock_db))
    assert await cli_module.create_initial_admin() == 1


@pytest.mark.asyncio
async def test_cli_main_dispatch_and_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    close_mock = AsyncMock()
    monkeypatch.setattr(cli_module, "close_db", close_mock)

    monkeypatch.setattr(sys, "argv", ["app.cli", "unknown"])
    assert await cli_module.main() == 2

    create_mock = AsyncMock(return_value=0)
    monkeypatch.setattr(cli_module, "create_initial_admin", create_mock)
    monkeypatch.setattr(sys, "argv", ["app.cli", "create-admin"])
    assert await cli_module.main() == 0
    create_mock.assert_awaited_once()
    assert close_mock.await_count == 2
