class CommuteSentinelError(Exception):
    """Base domain/application error."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "internal_error",
        retryable: bool = False,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable
        self.details = details or {}


class ValidationError(CommuteSentinelError):
    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message, code="validation_error", retryable=False, details=details)


class NotFoundError(CommuteSentinelError):
    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message, code="not_found", retryable=False, details=details)


class SourceFetchError(CommuteSentinelError):
    def __init__(
        self, message: str, *, retryable: bool = True, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message, code="source_fetch_error", retryable=retryable, details=details)


class SchemaValidationError(CommuteSentinelError):
    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message, code="schema_validation_error", retryable=False, details=details)


class ConfigurationError(CommuteSentinelError):
    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message, code="configuration_error", retryable=False, details=details)


class AuthorizationError(CommuteSentinelError):
    def __init__(
        self, message: str = "Not authorized", *, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message, code="authorization_error", retryable=False, details=details)
