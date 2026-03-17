class IntegrationError(Exception):
    """Base integration error."""


class IntegrationAuthError(IntegrationError):
    """Authentication failure for external API."""


class IntegrationRequestError(IntegrationError):
    """Request failure for external API."""
