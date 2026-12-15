class AppError(Exception):
    """Base class for errors the API maps to a consistent HTTP response."""
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationFailedError(AppError):
    status_code = 422
    code = "validation_failed"


class ExecutionNotAllowedError(ConflictError):
    code = "execution_not_allowed"


class InsufficientStockError(AppError):
    status_code = 409
    code = "insufficient_stock"
