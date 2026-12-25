from app.utils.rate_limit import RateLimiter


def test_limit_applies_per_client_and_resets_with_the_window():
    now = [0.0]
    limiter = RateLimiter(2, window_seconds=60, clock=lambda: now[0])
    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]
    assert limiter.allow("b")
    now[0] = 60.0
    assert limiter.allow("a")


def test_memory_is_bounded():
    limiter = RateLimiter(5, max_clients=2, clock=lambda: 0.0)
    assert [limiter.allow(c) for c in "abc"] == [True, True, False]
    assert limiter.allow("a")
