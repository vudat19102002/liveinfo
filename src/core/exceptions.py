from __future__ import annotations


class AppError(Exception):
    """Base application error with optional HTTP status mapping."""

    status_code: int = 400

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code


class ValidationError(AppError):
    status_code = 400


class ExternalAPIError(AppError):
    status_code = 502


class PersistenceError(AppError):
    status_code = 500


class DuplicateError(AppError):
    status_code = 409
