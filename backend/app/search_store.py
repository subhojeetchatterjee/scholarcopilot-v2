import os
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx


class SearchStoreError(Exception):
    """Raised when the saved search cannot be read or updated."""


def _settings() -> tuple[str, str]:
    supabase_url = os.getenv("SUPABASE_URL")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise SearchStoreError("Supabase search storage is not configured.")
    return supabase_url.rstrip("/"), service_key


async def _request(
    method: str,
    path: str,
    *,
    params: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
) -> Any:
    supabase_url, service_key = _settings()
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0)) as client:
            response = await client.request(
                method,
                f"{supabase_url}/rest/v1/{path}",
                headers=headers,
                params=params,
                json=payload,
            )
    except httpx.RequestError as error:
        raise SearchStoreError("Could not reach Supabase search storage.") from error

    if response.status_code == 409:
        raise SearchStoreError("Supabase rejected the search because of a database conflict.")
    if not response.is_success:
        raise SearchStoreError(
            f"Supabase search storage returned HTTP {response.status_code}."
        )
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as error:
        raise SearchStoreError("Supabase returned an invalid search-storage response.") from error


async def reserve_search(user_id: str, profile: dict[str, Any]) -> str:
    data = await _request(
        "POST",
        "scholarship_searches",
        payload={
            "user_id": user_id,
            "profile": profile,
            "status": "in_progress",
        },
    )
    if (
        not isinstance(data, list)
        or not data
        or not isinstance(data[0], dict)
        or not isinstance(data[0].get("id"), str)
    ):
        raise SearchStoreError("Supabase did not return the reserved search ID.")
    return data[0]["id"]


async def complete_search(user_id: str, search_id: str, result: dict[str, Any]) -> None:
    data = await _request(
        "PATCH",
        "scholarship_searches",
        params={
            "id": f"eq.{quote(search_id, safe='')}",
            "user_id": f"eq.{quote(user_id, safe='')}",
        },
        payload={
            "status": "completed",
            "result": result,
            "failure_message": None,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if not isinstance(data, list) or not data:
        raise SearchStoreError("The reserved search could not be marked completed.")


async def fail_search(user_id: str, search_id: str, message: str) -> None:
    data = await _request(
        "PATCH",
        "scholarship_searches",
        params={
            "id": f"eq.{quote(search_id, safe='')}",
            "user_id": f"eq.{quote(user_id, safe='')}",
        },
        payload={
            "status": "failed",
            "failure_message": message,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if not isinstance(data, list) or not data:
        raise SearchStoreError("The reserved search could not be marked failed.")
