import structlog

from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def set(self, name: str, value: str, ex: int | None = None, nx: bool = False):
        if nx and name in self.store:
            return None
        self.store[name] = value
        return True


def test_acquire_once_allows_first_and_blocks_second():
    client = FakeRedis()
    assert acquire_once("job:1", ttl_seconds=10, client=client) is True
    assert acquire_once("job:1", ttl_seconds=10, client=client) is False


def test_bind_context_sets_fields():
    structlog.contextvars.clear_contextvars()
    bind_context(package_id=1, raw_article_id=2, processed_article_id=3, task_id="abc")
    ctx = structlog.contextvars.get_contextvars()
    assert ctx["package_id"] == 1
    assert ctx["raw_article_id"] == 2
    assert ctx["processed_article_id"] == 3
    assert ctx["task_id"] == "abc"
