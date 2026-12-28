from core.services import CacheService


HOME_CACHE_KEY = "business-content:home"


def home_cache_key(business_id=None):
    if business_id is not None:
        return f"business-content:home:{business_id}"
    return HOME_CACHE_KEY


def landing_page_cache_key(slug, business_id=None):
    if business_id is not None:
        return f"business-content:landing-pages:{slug}:{business_id}"
    return f"business-content:landing-pages:{slug}"


def invalidate_landing_page(slug, business_id=None):
    """Drop the tenant-less entry and, when known, the tenant's own entry."""
    cache = CacheService()
    cache.delete_public(landing_page_cache_key(slug))
    if business_id is not None:
        cache.delete_public(landing_page_cache_key(slug, business_id))
