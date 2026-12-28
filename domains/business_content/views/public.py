from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from core.responses import api_response
from core.services import CacheService
from ..cache import landing_page_cache_key
from ..models import LandingPage
from ..serializers.landing_page_content_serializer import (
    LandingPageContentSerializer,
)
from ..services.landing_page_content_resolver import LandingPageContentResolver
from ..services.landing_page_service import LandingPageService


class PublicLandingPage(APIView):
    """Published landing page delivery, scoped to the resolved tenant.

    Without an `X-Tenant-Subdomain` header the request is platform-global and
    is served by the default business (`public_business_id()`), cached under
    the tenant-less key. With a header the resolved business owns the query
    and the cache entry, so one tenant's page is never served to another and
    a tenant without that slug is a 404 rather than a fallback to the default.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def resolve_business_id(request):
        """The tenant id, or ``None`` for the platform-global request."""
        business = getattr(request, "business", None)
        return business.id if business is not None else None

    def get_published_page(self, slug, business_id=None):
        try:
            page = LandingPageService().get_by_slug(slug, business_id=business_id)
        except LandingPage.DoesNotExist as exc:
            raise NotFound(_("Landing page not found.")) from exc
        if page.status != LandingPage.Status.PUBLISHED:
            raise NotFound(_("Landing page not found."))
        return page

    def resolve_payload(self, slug, business_id=None):
        page = self.get_published_page(slug, business_id=business_id)
        page.selected_content = LandingPageContentResolver().resolve(
            page.published_content
        )
        return LandingPageContentSerializer(page).data, page.cache_ttl

    def get(self, request, slug):
        business_id = self.resolve_business_id(request)
        key = landing_page_cache_key(slug, business_id)
        cache = CacheService()
        cached = cache.get_public(key)
        if cached is not None:
            return api_response(data=cached)
        data = cache.get_or_set_public(
            key, lambda: self.resolve_payload(slug, business_id=business_id)
        )
        return api_response(data=data)
