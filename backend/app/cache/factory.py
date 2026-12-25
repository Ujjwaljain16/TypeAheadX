import logging
from .base import CacheInterface
from .memory_cache import InMemoryCache

logger = logging.getLogger(__name__)

class CacheFactory:
    _instance: CacheInterface = None

    @classmethod
    def get_cache(cls) -> CacheInterface:
        if cls._instance is not None:
            return cls._instance

        from ..database.config import get_settings
        
        settings = get_settings()
        provider_name = settings.cache_provider
        
        if provider_name == "redis":
            from .redis_cache import RedisCache
            logger.info("CacheFactory: Using Redis cache")
            cls._instance = RedisCache()
        elif provider_name == "distributed":
            from .distributed_cache import DistributedCache
            logger.info("CacheFactory: Using Distributed Redis cache")
            cls._instance = DistributedCache()
        else:
            logger.info("CacheFactory: Using in-memory cache")
            cls._instance = InMemoryCache(max_entries=settings.memory_cache_max_entries)
            
        return cls._instance
