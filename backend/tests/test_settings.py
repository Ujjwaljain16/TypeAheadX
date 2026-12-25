import pytest
from pydantic import ValidationError

from app.database.config import Settings


@pytest.mark.parametrize("bad", [{"CACHE_TTL_SECONDS": 0}, {"SUGGESTION_LIMIT": -1}, {"CACHE_PROVIDER": "distribted"},
                                 {"DB_MAX_CONCURRENCY": 0}, {"MAX_QUERY_LENGTH": 5000}, {"SEARCH_RATE_LIMIT": 0}])
def test_values_that_would_break_at_runtime_are_rejected_at_startup(bad):
    with pytest.raises(ValidationError):
        Settings(**bad)


def test_provider_is_case_insensitive():
    assert Settings(CACHE_PROVIDER="Distributed").cache_provider == "distributed"
