class ApplicationError(Exception):
    """Base class for all domain and application exceptions."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class ValidationError(ApplicationError):
    pass


class NotFoundError(ApplicationError):
    pass


class ConflictError(ApplicationError):
    pass


class UnprocessableEntityError(ApplicationError):
    pass


class ExternalServiceError(ApplicationError):
    pass


class RepositoryError(ApplicationError):
    pass


class DependencyError(ApplicationError):
    pass


class JobError(ApplicationError):
    pass


class LLMParseError(ApplicationError):
    """Raised when LLM response cannot be parsed into the expected schema."""
    pass


class LLMUnavailableError(ApplicationError):
    """Raised when the LLM service is unavailable or circuit breaker is open."""
    pass

