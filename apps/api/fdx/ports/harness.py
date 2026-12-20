from dataclasses import dataclass
from typing import Protocol


class HarnessUnavailable(Exception):
    pass


class HarnessFailure(Exception):
    pass


@dataclass(frozen=True)
class Receipt:
    session: str
    final: str
    events: int
    requests: list[dict]
    calls: list[dict]
    source: str
    elapsed_ms: int
    cost_usd: str | None = None


class Harness(Protocol):
    async def run(self, *, session: str, model: str, system: str, task: str, tools: list[str],
                  line_id: str | None, lookup_token: str) -> Receipt: ...
