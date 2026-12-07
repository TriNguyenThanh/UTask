"""Shared in-memory external-boundary fakes for UTask Core Service tests."""

from tests.fixtures.integration import FakeIntegration, FixtureIntegration
from tests.fixtures.storage import FixtureStorage, InMemoryStorage

__all__ = [
    "FakeIntegration",
    "FixtureIntegration",
    "FixtureStorage",
    "InMemoryStorage",
]
