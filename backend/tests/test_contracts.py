import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from google.adk.models.anthropic_llm import AnthropicLlm
from pydantic import ValidationError

from app.agents import build_agents, check_deadline, parse_agent_json
from app.auth import AuthenticatedUser, require_google_user
from app.main import _run_agents, _stream_scan, app
from app.models import AuditedScholarship, AuditOutput, MatchOutput, ScanResult, StudentProfile
from app.web_search import _is_public_web_url, retry_with_backoff


class AgentContractTests(unittest.TestCase):
    def test_match_output_accepts_valid_json(self) -> None:
        output = parse_agent_json(
            """
            {
              "matches": [{
                "title": "Example Scholarship",
                "provider": "Example Foundation",
                "description": "Support for eligible undergraduate students.",
                "url": "https://example.org/scholarship",
                "deadline": "2027-01-31",
                "amount": "INR 50,000",
                "eligibility": ["Undergraduate student"],
                "fee_requested": false,
                "fee_evidence": null,
                "match_score": 92,
                "match_reason": "The source explicitly includes undergraduate students."
              }],
              "summary": "One opportunity matched the profile."
            }
            """,
            MatchOutput,
        )

        self.assertEqual(len(output.matches), 1)
        self.assertEqual(output.matches[0].match_score, 92)

    def test_match_output_accepts_fenced_json(self) -> None:
        output = parse_agent_json(
            '```json\n{"matches":[],"summary":"No verified matches were found."}\n```',
            MatchOutput,
        )

        self.assertEqual(output.matches, [])

    def test_match_output_rejects_malformed_agent_json(self) -> None:
        with self.assertRaises(ValidationError):
            parse_agent_json(
                '{"matches":[{"title":"incomplete"}],"summary":"No source"}',
                MatchOutput,
            )

    def test_match_output_rejects_non_json_response(self) -> None:
        with self.assertRaises(ValueError):
            parse_agent_json("Here is the result.", MatchOutput)

    def test_deadline_tool_checks_expired_and_unparseable_dates(self) -> None:
        self.assertEqual(check_deadline("2000-01-01")["status"], "expired")
        self.assertEqual(check_deadline("not-a-date")["status"], "unknown")

    def test_agents_are_built_in_the_requested_order(self) -> None:
        profile = StudentProfile(
            degree="B.Sc.",
            major="Mathematics",
            institution="Jadavpur University",
            year_of_study=2,
        )
        with patch.dict("os.environ", {"CLAUDE_API_KEY": "test-key"}):
            agents, source_payload = build_agents(profile, lambda *_: None)

        self.assertEqual([agent.name for agent in agents], ["Scavenger", "Auditor", "Matchmaker"])
        self.assertTrue(all(isinstance(agent.model, AnthropicLlm) for agent in agents))
        self.assertEqual(source_payload, {"searches": [], "sources": []})


class EmptyAuditTests(unittest.TestCase):
    def test_skips_matchmaker_when_audit_has_no_verified_scholarships(self) -> None:
        profile = StudentProfile(
            degree="MBBS",
            major="Medicine and Health Sciences",
            institution="Example Medical College",
            year_of_study=2,
        )

        class RunnerStub:
            calls: list[tuple[str, str, str, object]] = []

            def __init__(self, *, agent, app_name: str, session_service: object) -> None:
                self.agent = agent
                self.dependencies = (app_name, session_service)

            async def run_async(self, *, user_id: str, session_id: str, new_message: object):
                self.calls.append((self.agent.name, user_id, session_id, new_message))
                text = (
                    "Search complete."
                    if self.agent.name == "Scavenger"
                    else '{"scholarships":[],"rejected_count":1,"warnings":[]}'
                )
                yield SimpleNamespace(
                    author=self.agent.name,
                    is_final_response=lambda: True,
                    content=SimpleNamespace(parts=[SimpleNamespace(text=text)]),
                )

        agents = tuple(SimpleNamespace(name=name) for name in ("Scavenger", "Auditor", "Matchmaker"))
        source_payload = {"searches": ["test query"], "sources": [{"title": "Rejected source"}]}

        async def run_scan():
            return await _run_agents(profile, asyncio.Queue(), asyncio.get_running_loop())

        with patch("app.main.build_agents", return_value=(agents, source_payload)), patch(
            "app.main.Runner", RunnerStub
        ):
            audit, matches, searched_count = asyncio.run(run_scan())

        self.assertEqual([call[0] for call in RunnerStub.calls], ["Scavenger", "Auditor"])
        self.assertEqual(audit.rejected_count, 1)
        self.assertEqual(matches.matches, [])
        self.assertEqual(searched_count, 1)


class StudentProfileChoiceTests(unittest.TestCase):
    def test_rejects_profile_choices_outside_the_form_options(self) -> None:
        profile = {
            "degree": "B.Sc.",
            "major": "Mathematics",
            "institution": "Example University",
            "year_of_study": 2,
        }
        invalid_values = (
            ("degree", "Unlisted degree"),
            ("major", "Unlisted field"),
            ("country", "Canada"),
            ("state_or_region", "Unlisted region"),
        )

        for field, value in invalid_values:
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    StudentProfile.model_validate({**profile, field: value})


class PublicSourceUrlTests(unittest.TestCase):
    def test_allows_public_http_sources(self) -> None:
        self.assertTrue(_is_public_web_url("https://example.org/award"))

    def test_rejects_non_web_and_local_sources(self) -> None:
        for url in (
            "file:///etc/passwd",
            "https://localhost/award",
            "http://127.0.0.1/award",
            "https://metadata.internal/latest",
            "https://singlelabel/award",
        ):
            with self.subTest(url=url):
                self.assertFalse(_is_public_web_url(url))


class FeeConsistencyTests(unittest.TestCase):
    @staticmethod
    def _scholarship(**overrides: object) -> dict[str, object]:
        base: dict[str, object] = {
            "title": "Example Scholarship",
            "provider": "Example Foundation",
            "description": "Support for eligible undergraduate students.",
            "url": "https://example.org/scholarship",
            "eligibility": ["Undergraduate student"],
            "fee_requested": False,
        }
        base.update(overrides)
        return base

    def test_fee_requested_without_evidence_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AuditedScholarship.model_validate(self._scholarship(fee_requested=True))

    def test_fee_requested_with_evidence_is_accepted(self) -> None:
        scholarship = AuditedScholarship.model_validate(
            self._scholarship(
                fee_requested=True,
                fee_evidence="Page requests an INR 500 processing fee.",
            )
        )
        self.assertTrue(scholarship.fee_requested)

    def test_no_fee_with_evidence_note_is_tolerated(self) -> None:
        scholarship = AuditedScholarship.model_validate(
            self._scholarship(
                fee_requested=False,
                fee_evidence="No fee is mentioned on the page.",
            )
        )
        self.assertFalse(scholarship.fee_requested)


class RetryBackoffTests(unittest.TestCase):
    def test_rejects_non_positive_retry_count(self) -> None:
        with self.assertRaises(ValueError):
            retry_with_backoff(lambda: "unused", max_retries=0)

    def test_returns_result_after_transient_failures(self) -> None:
        calls: list[int] = []

        def flaky() -> str:
            calls.append(len(calls))
            if len(calls) < 3:
                raise httpx.HTTPError("transient failure")
            return "ok"

        with patch("app.web_search.time.sleep"):
            self.assertEqual(retry_with_backoff(flaky, max_retries=3, base_delay=0), "ok")
        self.assertEqual(len(calls), 3)

    def test_raises_after_exhausting_retries(self) -> None:
        def always_fails() -> None:
            raise httpx.HTTPError("service down")

        with patch("app.web_search.time.sleep"):
            with self.assertRaises(httpx.HTTPError):
                retry_with_backoff(always_fails, max_retries=3, base_delay=0)


class SseFlowTests(unittest.TestCase):
    def test_stream_returns_status_then_typed_result(self) -> None:
        audit = AuditOutput(scholarships=[], rejected_count=2, warnings=["Fee warning"])
        matches = MatchOutput(matches=[], summary="No verified matches were found.")
        profile = StudentProfile(
            degree="B.Sc.",
            major="Mathematics",
            institution="Jadavpur University",
            year_of_study=2,
        )

        async def collect_events() -> list[str]:
            with patch(
                "app.main._run_agents",
                new=AsyncMock(return_value=(audit, matches, 4)),
            ), patch("app.main.complete_search", new=AsyncMock()) as save_result:
                events = [
                    event
                    async for event in _stream_scan(profile, "user-id", "search-id")
                ]
                save_result.assert_awaited_once()
                return events

        events = asyncio.run(collect_events())

        self.assertIn("event: status", events[0])
        self.assertIn('"agent": "Auditor"', events[1])
        self.assertIn('"level": "warning"', events[1])
        self.assertIn('"searched_count": 4', events[-1])
        self.assertIn('"rejected_count": 2', events[-1])
        self.assertIn("event: result", events[-1])

    def test_stream_failure_is_saved_as_failed_search(self) -> None:
        profile = StudentProfile(
            degree="B.Sc.",
            major="Mathematics",
            institution="Example University",
            year_of_study=2,
        )

        async def collect_events() -> list[str]:
            with patch(
                "app.main._run_agents",
                new=AsyncMock(side_effect=RuntimeError("agent failed")),
            ), patch("app.main.fail_search", new=AsyncMock()) as save_failure:
                events = [
                    event
                    async for event in _stream_scan(profile, "user-id", "search-id")
                ]
                save_failure.assert_awaited_once()
                return events

        events = asyncio.run(collect_events())
        self.assertIn("event: error", events[-1])


class AuthenticatedSearchEndpointTests(unittest.TestCase):
    profile = {
        "degree": "B.Sc.",
        "major": "Mathematics",
        "institution": "Example University",
        "year_of_study": 2,
    }

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_scan_requires_a_signed_in_google_user(self) -> None:
        response = TestClient(app).post("/scan", json=self.profile)
        self.assertEqual(response.status_code, 401)

    def test_multiple_attempts_are_allowed_for_the_same_user(self) -> None:
        user = AuthenticatedUser(id="user-123", email="student@example.com")
        app.dependency_overrides[require_google_user] = lambda: user
        audit = AuditOutput(scholarships=[], rejected_count=0, warnings=[])
        matches = MatchOutput(matches=[], summary="No verified opportunities were found.")
        with patch.dict(
            "os.environ",
            {
                "CLAUDE_API_KEY": "test-key",
                "TAVILY_API_KEY": "test-key",
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "service-test-key",
            },
        ), patch(
            "app.main.reserve_search",
            new=AsyncMock(side_effect=["search-1", "search-2"]),
        ) as reserve, patch(
            "app.main._run_agents",
            new=AsyncMock(return_value=(audit, matches, 0)),
        ), patch("app.main.complete_search", new=AsyncMock()) as save_result:
            client = TestClient(app)
            first_response = client.post("/scan", json=self.profile)
            second_response = client.post("/scan", json=self.profile)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(reserve.await_count, 2)
        self.assertEqual(save_result.await_count, 2)

    def test_first_search_is_reserved_and_completed_result_is_saved(self) -> None:
        user = AuthenticatedUser(id="user-123", email="student@example.com")
        app.dependency_overrides[require_google_user] = lambda: user
        audit = AuditOutput(scholarships=[], rejected_count=0, warnings=[])
        matches = MatchOutput(matches=[], summary="No verified opportunities were found.")
        expected_result = ScanResult(
            matches=[],
            searched_count=0,
            rejected_count=0,
            warnings=[],
            summary=matches.summary,
        ).model_dump(mode="json")

        with patch.dict(
            "os.environ",
            {
                "CLAUDE_API_KEY": "test-key",
                "TAVILY_API_KEY": "test-key",
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "service-test-key",
            },
        ), patch("app.main.reserve_search", new=AsyncMock(return_value="search-id")) as reserve, patch(
            "app.main._run_agents",
            new=AsyncMock(return_value=(audit, matches, 0)),
        ), patch("app.main.complete_search", new=AsyncMock()) as save_result:
            response = TestClient(app).post("/scan", json=self.profile)

        self.assertEqual(response.status_code, 200)
        self.assertIn("event: result", response.text)
        reserve.assert_awaited_once_with(user.id, StudentProfile.model_validate(self.profile).model_dump(mode="json"))
        save_result.assert_awaited_once_with(user.id, "search-id", expected_result)


if __name__ == "__main__":
    unittest.main()
