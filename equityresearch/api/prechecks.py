from equityresearch.tracing import setup_tracing

def setup() -> None:
    """
    precheck and setup config before starting app server.
    Returns: None

    """
    setup_tracing()