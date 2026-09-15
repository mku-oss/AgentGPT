from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pytest_mock import MockerFixture

from reworkd_platform.db.crud.agent import AgentCRUD
from reworkd_platform.settings import settings
from reworkd_platform.web.api.errors import MaxLoopsError, MultipleSummaryError

OWNED_USER_ID = "user-1"


def _user(mocker: MockerFixture, user_id: str = OWNED_USER_ID):
    user = mocker.MagicMock()
    user.id = user_id
    return user


@pytest.mark.asyncio
async def test_validate_task_count_no_error(mocker) -> None:
    mock_agent_run_exists(mocker, True)
    session = mock_session_with_run_count(mocker, 0)
    agent_crud: AgentCRUD = AgentCRUD(session, _user(mocker))

    # Doesn't throw an exception
    await agent_crud.validate_task_count("test", "summarize")


@pytest.mark.asyncio
async def test_validate_task_count_when_run_not_found(mocker: MockerFixture) -> None:
    mock_agent_run_exists(mocker, False)
    agent_crud: AgentCRUD = AgentCRUD(mocker.AsyncMock(), _user(mocker))

    with pytest.raises(HTTPException):
        await agent_crud.validate_task_count("test", "test")


@pytest.mark.asyncio
async def test_validate_task_count_rejects_unowned_run(mocker: MockerFixture) -> None:
    mock_agent_run_exists(mocker, True, user_id="other-user")
    session = mock_session_with_run_count(mocker, 0)
    agent_crud: AgentCRUD = AgentCRUD(session, _user(mocker, OWNED_USER_ID))

    with pytest.raises(HTTPException) as exc_info:
        await agent_crud.validate_task_count("test", "analyze")

    assert exc_info.value.status_code == 404
    session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_validate_task_count_max_loops_error(mocker: MockerFixture) -> None:
    mock_agent_run_exists(mocker, True)
    session = mock_session_with_run_count(mocker, settings.max_loops)
    agent_crud: AgentCRUD = AgentCRUD(session, _user(mocker))

    with pytest.raises(MaxLoopsError):
        await agent_crud.validate_task_count("test", "test")


@pytest.mark.asyncio
async def test_validate_task_count_multiple_summary_error(
    mocker: MockerFixture,
) -> None:
    mock_agent_run_exists(mocker, True)
    session = mock_session_with_run_count(mocker, 2)
    agent_crud: AgentCRUD = AgentCRUD(session, _user(mocker))

    with pytest.raises(MultipleSummaryError):
        await agent_crud.validate_task_count("test", "summarize")


def mock_agent_run_exists(
    mocker: MockerFixture, exists: bool, user_id: str = OWNED_USER_ID
) -> None:
    if not exists:
        mocker.patch("reworkd_platform.db.models.agent.AgentRun.get", return_value=None)
        return

    run = mocker.MagicMock()
    run.user_id = user_id
    mocker.patch("reworkd_platform.db.models.agent.AgentRun.get", return_value=run)


def mock_session_with_run_count(mocker: MockerFixture, run_count: int) -> AsyncMock:
    session = mocker.AsyncMock()
    scalar_mock = mocker.MagicMock()

    session.execute.return_value = scalar_mock
    scalar_mock.scalar_one.return_value = run_count
    return session
