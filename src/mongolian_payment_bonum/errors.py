"""Custom error classes for the Bonum PSP payment SDK."""

from typing import Any, Optional


class BonumError(Exception):
    """Error thrown by the Bonum PSP SDK when an API call fails.

    Includes the HTTP status code and raw response body when available.

    Attributes:
        message: Human-readable error description.
        status_code: HTTP status code, if available.
        response: Raw response body, if available.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = response
