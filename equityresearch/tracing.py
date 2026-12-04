from equityresearch.config import get_settings


def setup_tracing() -> None:
    """
    Setup tracing config if mode is on.

    Returns: None
    """
    settings = get_settings()
    if settings.tracing:
        from langfuse import Langfuse
        Langfuse(
            public_key=settings.langfuse_public_key.get_secret_value(),
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            base_url=settings.langfuse_callback_url
        )
