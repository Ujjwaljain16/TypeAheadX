from app.cache.memory_cache import InMemoryCache


def test_the_least_recently_used_entry_is_evicted():
    c = InMemoryCache(max_entries=2)
    c.set("a", 1, 60)
    c.set("b", 2, 60)
    assert c.get("a") == 1
    c.set("c", 3, 60)
    assert (c.get("a"), c.get("b"), c.get("c")) == (1, None, 3)


def test_expired_entries_are_misses_and_are_removed():
    c = InMemoryCache()
    c.set("a", 1, -1)
    assert c.get_ttl("a") == -2
    assert c.get("a") is None and not c.is_available()


def test_ttl_and_delete():
    c = InMemoryCache()
    c.set("a", 1, 60)
    assert 58 <= c.get_ttl("a") <= 60
    c.delete("a")
    assert c.get("a") is None
