"""
AviationStack API client for airports, airlines, and routes data ingestion.
"""

import os
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_BASE_URL = "https://api.aviationstack.com/v1"
DEFAULT_TIMEOUT = 30


class AviationstackClientError(Exception):
    """Raised when the AviationStack client encounters an error."""

    pass


class RoutesNotAvailableError(AviationstackClientError):
    """Raised when the routes endpoint returns 403 (not on current plan)."""

    pass


class AviationstackClient:
    """
    Client for the AviationStack API (airports, airlines, routes).

    Reads AVIATIONSTACK_API_KEY from the environment. Configure base URL
    and timeout via constructor arguments.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        """
        Initialize the client.

        Args:
            api_key: API key. If None, read from AVIATIONSTACK_API_KEY.
            base_url: API base URL (e.g. https://api.aviationstack.com/v1).
            timeout: Request timeout in seconds.
        """
        self._key = (api_key or os.environ.get("AVIATIONSTACK_API_KEY") or "").strip()
        if not self._key:
            raise AviationstackClientError(
                "AVIATIONSTACK_API_KEY is not set. Set it in the environment or pass api_key=."
            )
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def _request(self, endpoint: str, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """
        Perform a GET request and return the response payload as a list of dicts.

        Args:
            endpoint: Path segment (e.g. 'airports'), no leading slash.
            limit: Max results to return.
            offset: Pagination offset.

        Returns:
            Normalized list of records suitable for pandas DataFrame.
        """
        url = f"{self._base_url}/{endpoint}"
        params: dict[str, Any] = {
            "access_key": self._key,
            "limit": limit,
            "offset": offset,
        }
        try:
            resp = requests.get(url, params=params, timeout=self._timeout)
            if endpoint == "routes" and resp.status_code == 403:
                raise RoutesNotAvailableError(
                    "Routes endpoint is not available on the current Aviationstack subscription plan."
                )
            resp.raise_for_status()
        except RoutesNotAvailableError:
            raise
        except requests.RequestException as e:
            raise AviationstackClientError(f"Request failed: {e}") from e

        data = resp.json()
        if not isinstance(data, dict):
            raise AviationstackClientError("Unexpected response: not a JSON object")

        if "error" in data:
            err = data["error"]
            info = err.get("message", err) if isinstance(err, dict) else err
            raise AviationstackClientError(f"API error: {info}")

        records = data.get("data")
        if records is None:
            return []

        if not isinstance(records, list):
            raise AviationstackClientError("Unexpected response: 'data' is not a list")

        return [_normalize_record(r) for r in records if isinstance(r, dict)]

    def get_airports(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """
        Fetch airport data.

        Args:
            limit: Maximum number of results.
            offset: Pagination offset.

        Returns:
            List of airport records as dicts (suitable for pandas DataFrame).
        """
        return self._request("airports", limit=limit, offset=offset)

    def get_airlines(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """
        Fetch airline data.

        Args:
            limit: Maximum number of results.
            offset: Pagination offset.

        Returns:
            List of airline records as dicts (suitable for pandas DataFrame).
        """
        return self._request("airlines", limit=limit, offset=offset)

    def get_routes(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """
        Fetch route data (airline routes between airports).

        Returns an empty list and prints a message if the endpoint returns 403
        (not available on the current subscription plan). Other errors are raised.

        Args:
            limit: Maximum number of results.
            offset: Pagination offset.

        Returns:
            List of route records as dicts (suitable for pandas DataFrame).
        """
        try:
            return self._request("routes", limit=limit, offset=offset)
        except RoutesNotAvailableError:
            print("Routes endpoint is not available on the current Aviationstack subscription plan.")
            return []


def _normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    """Ensure each value is JSON-serializable and safe for DataFrame loading."""
    return {str(k): _safe_value(v) for k, v in record.items()}


def _safe_value(v: Any) -> Any:
    """Convert value to a type suitable for pandas (e.g. None for missing)."""
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return v
    return v


def main() -> None:
    """Test fetch: a few airports, airlines, and routes from the terminal."""
    client = AviationstackClient(base_url=DEFAULT_BASE_URL)
    limit = 3
    print("--- Airports ---")
    for r in client.get_airports(limit=limit):
        print(r.get("airport_name") or r.get("name"), r.get("iata_code"), r.get("city"))
    print("--- Airlines ---")
    for r in client.get_airlines(limit=limit):
        print(r.get("airline_name") or r.get("name"), r.get("iata_code"))
    print("--- Routes ---")
    try:
        routes = client.get_routes(limit=limit)
        for r in routes:
            print(r.get("departure_icao"), "->", r.get("arrival_icao"), r.get("airline_iata"))
    except AviationstackClientError:
        pass  # get_routes already printed the subscription message for 403


if __name__ == "__main__":
    main()
