from __future__ import annotations

from abc import ABC, abstractmethod


class SearchProvider(ABC):
    name: str

    @abstractmethod
    def search(self, query: str, *, count: int = 10) -> list[str]:
        """Return result URLs."""
        raise NotImplementedError

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        raise NotImplementedError


class SearchNotConfiguredError(Exception):
    pass
