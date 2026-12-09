"""Tests for GitHub PR automation and credential handling."""

import base64
import json
import urllib.error
from email.message import Message
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from contracts.models import RouteDecision, ToolCall
from personas_tools_core.enforcer import ToolScopeEnforcer
from personas_tools_core.executor import ToolExecutor
from personas_tools_core.registry import ToolRegistry
from personas_tools_impl.echo_tool import (
    GitHubPRError,
    github_pr_handler,
    register_default_tools,
)
from safety_approval.manager import AutoApproveStub
from safety_risk_classifier.classifier import StubRiskClassifier

PR_ARGS = {
    "title": "Test PR",
    "patch": "Example proposed changes",
    "branch": "feat/test-pr",
    "surface": "telegram",
    "canonical_user_id": "test-user-123",
}


@pytest.fixture(autouse=True)
def clear_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests never use real credentials."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)


def mock_response(data: dict[str, Any]) -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps(data).encode("utf-8")
    response.__enter__.return_value = response
    return response


def test_missing_credentials() -> None:
    with patch("urllib.request.urlopen") as mocked:
        with pytest.raises(
            GitHubPRError,
            match="credentials are not configured",
        ):
            github_pr_handler(**PR_ARGS)

        mocked.assert_not_called()


def test_invalid_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    error = urllib.error.HTTPError(
        url="https://api.github.com",
        code=401,
        msg="Unauthorized",
        hdrs=Message(),
        fp=None,
    )

    with patch(
        "urllib.request.urlopen",
        side_effect=error,
    ):
        with pytest.raises(
            GitHubPRError,
            match="Invalid or expired",
        ):
            github_pr_handler(**PR_ARGS)


def test_successful_pr_creation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    responses = [
        mock_response({"object": {"sha": "base-sha"}}),
        mock_response({"ref": "refs/heads/feat/test-pr"}),
        mock_response({"commit": {"sha": "commit-sha"}}),
        mock_response(
            {
                "number": 123,
                "html_url": (
                    "https://github.com/TeamElabsWork/project-wing-aiml-chapter-1/pull/123"
                ),
            }
        ),
    ]

    with patch(
        "urllib.request.urlopen",
        side_effect=responses,
    ) as mocked:
        result = github_pr_handler(**PR_ARGS)

        assert result["pr_number"] == 123
        assert result["status"] == "opened"
        assert result["commit_sha"] == "commit-sha"
        assert mocked.call_count == 4

        requests = [call.args[0] for call in mocked.call_args_list]

        assert [req.get_method() for req in requests] == ["GET", "POST", "PUT", "POST"]

        assert requests[0].get_header("Authorization") == "Bearer fake-test-token"

        branch_data = json.loads(requests[1].data)

        assert branch_data["ref"] == ("refs/heads/feat/test-pr")

        assert branch_data["sha"] == "base-sha"

        commit_data = json.loads(requests[2].data)

        assert "telegram" in commit_data["message"]
        assert "test-user-123" in commit_data["message"]

        assert base64.b64decode(commit_data["content"]).decode("utf-8") == PR_ARGS["patch"]

        pr_data = json.loads(requests[3].data)

        assert "telegram" in pr_data["body"]
        assert "test-user-123" in pr_data["body"]
        assert pr_data["head"] == "feat/test-pr"
        assert pr_data["base"] == "main"


def test_missing_attribution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    args = {
        **PR_ARGS,
        "canonical_user_id": "",
    }

    with patch("urllib.request.urlopen") as mocked:
        with pytest.raises(
            GitHubPRError,
            match="Canonical user ID",
        ):
            github_pr_handler(**args)

        mocked.assert_not_called()


def test_network_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    with patch(
        "urllib.request.urlopen",
        side_effect=urllib.error.URLError("Mock network failure"),
    ):
        with pytest.raises(
            GitHubPRError,
            match="Unable to connect",
        ):
            github_pr_handler(**PR_ARGS)


def test_empty_patch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    args = {
        **PR_ARGS,
        "patch": "",
    }

    with patch("urllib.request.urlopen") as mocked:
        with pytest.raises(
            GitHubPRError,
            match="non-empty patch",
        ):
            github_pr_handler(**args)

        mocked.assert_not_called()


@pytest.mark.asyncio
async def test_executor_missing_credentials() -> None:
    ToolRegistry.reset()
    register_default_tools()

    try:
        executor = ToolExecutor(
            tool_scope_enforcer=ToolScopeEnforcer(),
            risk_classifier=StubRiskClassifier(),
            approval_manager=AutoApproveStub(),
        )

        decision = RouteDecision(
            persona="coder",
            tool_scope=["github_pr"],
            autonomy="full",
            confidence=1.0,
            reasoning="Testing credential handling",
        )

        call = ToolCall(
            call_id="test-github-001",
            tool_name="github_pr",
            arguments={
                "title": "Test PR",
                "patch": "Example patch",
            },
        )

        result = await executor.execute(
            tool_call=call,
            decision=decision,
            caller_persona="coder",
            surface="telegram",
            canonical_user_id="test-user-123",
        )

        assert result.ok is False
        assert "credentials" in (result.error or "")

    finally:
        ToolRegistry.reset()


@pytest.mark.asyncio
async def test_executor_invalid_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "fake-test-token")

    ToolRegistry.reset()
    register_default_tools()

    try:
        executor = ToolExecutor(
            tool_scope_enforcer=ToolScopeEnforcer(),
            risk_classifier=StubRiskClassifier(),
            approval_manager=AutoApproveStub(),
        )

        decision = RouteDecision(
            persona="coder",
            tool_scope=["github_pr"],
            autonomy="full",
            confidence=1.0,
            reasoning="Testing invalid credentials",
        )

        call = ToolCall(
            call_id="test-github-002",
            tool_name="github_pr",
            arguments={
                "title": "Test PR",
                "patch": "Example patch",
            },
        )

        error = urllib.error.HTTPError(
            url="https://api.github.com",
            code=401,
            msg="Unauthorized",
            hdrs=Message(),
            fp=None,
        )

        with patch(
            "urllib.request.urlopen",
            side_effect=error,
        ):
            result = await executor.execute(
                tool_call=call,
                decision=decision,
                caller_persona="coder",
                surface="telegram",
                canonical_user_id="test-user-123",
            )

        assert result.ok is False
        assert "Invalid or expired" in (result.error or "")

    finally:
        ToolRegistry.reset()
