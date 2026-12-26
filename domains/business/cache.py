from core.services import CacheService

BUSINESS_CACHE_KEY = "business:data"


def invalidate_business_cache(business_id=None):
    """Drop the public business payload.

    The platform payload has no tenant id, and a tenant payload is keyed by
    the business it belongs to. With an explicit id only that tenant's entry
    is touched; without one every tenant entry is removed alongside the
    platform one.
    """
    cache = CacheService()
    cache.delete_public(BUSINESS_CACHE_KEY)
    if business_id:
        cache.delete_public(f"{BUSINESS_CACHE_KEY}:{business_id}")
    else:
        cache.delete_public_pattern(f"{BUSINESS_CACHE_KEY}:*")
