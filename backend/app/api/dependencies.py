from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status

from ..database.config import Settings, get_settings
from ..utils.rate_limit import RateLimiter


def require_debug_endpoints(settings: Settings = Depends(get_settings)) -> None:
    """Hides debug and metrics endpoints when ENABLE_DEBUG_ENDPOINTS is false."""
    if not settings.enable_debug_endpoints:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


@lru_cache(maxsize=1)
def get_search_limiter() -> RateLimiter:
    return RateLimiter(get_settings().search_rate_limit)


def limit_searches(request: Request, limiter: RateLimiter = Depends(get_search_limiter)) -> None:
    # The peer address: behind a reverse proxy run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>,
    # otherwise all users share the proxy's limit.
    client = request.client.host if request.client else "unknown"
    if not limiter.allow(client):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="too many searches",
                            headers={"Retry-After": "60"})
