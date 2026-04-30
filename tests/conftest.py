"""Pytest configuration and fixture registration for qml_spix tests."""


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers",
        "spix(app, port, mock, args): configure Spix test fixtures",
    )
    config.addinivalue_line(
        "markers",
        "spix_inprocess(create_app, app_kwargs): configure in-process Spix fixture",
    )


# Re-export fixtures so they're discoverable by pytest
from qml_spix.fixtures import spix_app, spix_client, spix_inprocess  # noqa: F401, E402
