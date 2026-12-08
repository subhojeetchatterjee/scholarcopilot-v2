import os
from dataclasses import dataclass

import httpx
from fastapi import Header, HTTPException


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str


def _allowed_emails() -> frozenset[str] | None:
    """Return the approved emails from ALLOWED_EMAILS, or None when no allowlist is configured."""
    raw = os.getenv("ALLOWED_EMAILS", "")
    emails = frozenset(email.strip().casefold() for email in raw.split(",") if email.strip())
    return emails or None


def _auth_config() -> tuple[str, str]:
    supabase_url = os.getenv("SUPABASE_URL")
    anon_key = os.getenv("SUPABASE_ANON_KEY")
    if not supabase_url or not anon_key:
        raise HTTPException(status_code=503, detail="Supabase authentication is not configured.")
    return supabase_url.rstrip("/"), anon_key


async def verify_google_user(
    access_token: str,
    client: httpx.AsyncClient,
) -> AuthenticatedUser:
    supabase_url, anon_key = _auth_config()
    try:
        response = await client.get(
            f"{supabase_url}/auth/v1/user",
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {access_token}",
            },
        )
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Could not verify the sign-in session.") from error

    if response.status_code in {401, 403}:
        raise HTTPException(status_code=401, detail="Your sign-in session is invalid or expired.")
    if not response.is_success:
        raise HTTPException(status_code=502, detail="Could not verify the sign-in session.")

    try:
        user = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Supabase returned an invalid sign-in response.") from error
    if not isinstance(user, dict):
        raise HTTPException(status_code=401, detail="Your sign-in session is invalid.")

    email = user.get("email")
    app_metadata = user.get("app_metadata")
    identities = user.get("identities")
    if not isinstance(email, str) or not email.strip():
        raise HTTPException(status_code=403, detail="A verified Google email is required.")
    if not isinstance(app_metadata, dict):
        app_metadata = {}
    if not isinstance(identities, list):
        identities = []
    providers = app_metadata.get("providers")
    if not isinstance(providers, list):
        providers = []

    is_google_user = (
        app_metadata.get("provider") == "google"
        or "google" in providers
        or any(
            isinstance(identity, dict) and identity.get("provider") == "google"
            for identity in identities
        )
    )
    has_verified_google_email = False
    for identity in identities:
        if not isinstance(identity, dict) or identity.get("provider") != "google":
            continue
        identity_data = identity.get("identity_data")
        if not isinstance(identity_data, dict):
            continue
        identity_email = identity_data.get("email", email)
        if (
            identity_data.get("email_verified") is not False
            and isinstance(identity_email, str)
            and identity_email.casefold() == email.casefold()
        ):
            has_verified_google_email = True
            break
    if (
        not is_google_user
        or not has_verified_google_email
        or not (user.get("email_confirmed_at") or user.get("confirmed_at"))
    ):
        raise HTTPException(status_code=403, detail="Sign in with a Google account that has a verified email.")

    allowed = _allowed_emails()
    if allowed is not None and email.strip().casefold() not in allowed:
        raise HTTPException(status_code=403, detail="This account is not approved for ScholarCopilot.")

    user_id = user.get("id")
    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(status_code=401, detail="Your sign-in session is invalid.")
    return AuthenticatedUser(id=user_id, email=email)


async def require_google_user(
    authorization: str | None = Header(default=None),
) -> AuthenticatedUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Sign in with Google to continue.")

    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
        return await verify_google_user(authorization.removeprefix("Bearer ").strip(), client)


