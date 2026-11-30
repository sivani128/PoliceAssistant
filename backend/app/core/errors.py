class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str, details: dict | list | None = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFound(DomainError):
    status_code = 404


class Forbidden(DomainError):
    status_code = 403


class Conflict(DomainError):
    """Lifecycle gate not satisfied (wrong status, unresolved flags, etc.)."""
    status_code = 409


class Unprocessable(DomainError):
    status_code = 422
