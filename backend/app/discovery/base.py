from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from app.discovery.crawl.fetcher import HttpFetcher
from app.discovery.types import DiscoveryFinding, JobConfig


@dataclass
class SourceContext:
    fetcher: HttpFetcher
    cancel_check: Callable[[], bool]
    log: Callable[[str], None]


class DiscoverySource(ABC):
    source_type: str
    label: str

    @abstractmethod
    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        raise NotImplementedError

    def test_connection(self, config: JobConfig) -> tuple[bool, str]:
        return True, "Source available"
