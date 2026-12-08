import asyncio
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app.auth import AuthenticatedUser, verify_google_user


class SupabaseGoogleAuthTests(unittest.TestCase):
    def test_accepts_confirmed_google_identity_with_any_email_domain(self) -> None:
        payload = {
            "id": "user-123",
            "email": "student@university.example",
            "email_confirmed_at": "2026-12-06T00:00:00Z",
            "app_metadata": {"provider": "google", "providers": ["google"]},
            "identities": [
                {
                    "provider": "google",
                    "identity_data": {
                        "email": "student@university.example",
                        "email_verified": True,
                    },
                }
            ],
        }

        async def verify() -> AuthenticatedUser:
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
            ) as client:
                with patch.dict(
                    "os.environ",
                    {
                        "SUPABASE_URL": "https://project.supabase.co",
                        "SUPABASE_ANON_KEY": "public-test-key",
                        "ALLOWED_EMAILS": "",
                    },
                ):
                    return await verify_google_user("access-token", client)

        user = asyncio.run(verify())
        self.assertEqual(user.id, "user-123")
        self.assertEqual(user.email, "student@university.example")

    def _verify_with_allowlist(self, email: str, allowlist: str) -> AuthenticatedUser:
        payload = {
            "id": "user-123",
            "email": email,
            "email_confirmed_at": "2026-12-06T00:00:00Z",
            "app_metadata": {"provider": "google", "providers": ["google"]},
            "identities": [
                {"provider": "google", "identity_data": {"email": email, "email_verified": True}}
            ],
        }

        async def verify() -> AuthenticatedUser:
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
            ) as client:
                with patch.dict(
                    "os.environ",
                    {
                        "SUPABASE_URL": "https://project.supabase.co",
                        "SUPABASE_ANON_KEY": "public-test-key",
                        "ALLOWED_EMAILS": allowlist,
                    },
                ):
                    return await verify_google_user("access-token", client)

        return asyncio.run(verify())

    def test_allowlist_accepts_listed_email_case_insensitively(self) -> None:
        user = self._verify_with_allowlist("Owner@Gmail.com", " owner@gmail.com , friend@gmail.com ")
        self.assertEqual(user.id, "user-123")

    def test_allowlist_rejects_unlisted_google_account(self) -> None:
        with self.assertRaises(HTTPException) as caught:
            self._verify_with_allowlist("stranger@gmail.com", "owner@gmail.com")
        self.assertEqual(caught.exception.status_code, 403)
        self.assertIn("not approved", caught.exception.detail)

    def test_rejects_unverified_google_email(self) -> None:
        payload = {
            "id": "user-123",
            "email": "student@example.com",
            "email_confirmed_at": "2026-12-06T00:00:00Z",
            "app_metadata": {"provider": "google"},
            "identities": [
                {
                    "provider": "google",
                    "identity_data": {
                        "email": "student@example.com",
                        "email_verified": False,
                    },
                }
            ],
        }

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
            ) as client:
                with patch.dict(
                    "os.environ",
                    {
                        "SUPABASE_URL": "https://project.supabase.co",
                        "SUPABASE_ANON_KEY": "public-test-key",
                    },
                ):
                    await verify_google_user("access-token", client)

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(verify())
        self.assertEqual(raised.exception.status_code, 403)

    def test_rejects_non_google_provider_even_if_email_is_confirmed(self) -> None:
        payload = {
            "id": "user-123",
            "email": "student@example.com",
            "email_confirmed_at": "2026-12-06T00:00:00Z",
            "app_metadata": {"provider": "email"},
            "identities": [{"provider": "email", "identity_data": {"email": "student@example.com"}}],
        }

        async def verify() -> None:
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
            ) as client:
                with patch.dict(
                    "os.environ",
                    {
                        "SUPABASE_URL": "https://project.supabase.co",
                        "SUPABASE_ANON_KEY": "public-test-key",
                    },
                ):
                    await verify_google_user("access-token", client)

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(verify())
        self.assertEqual(raised.exception.status_code, 403)
