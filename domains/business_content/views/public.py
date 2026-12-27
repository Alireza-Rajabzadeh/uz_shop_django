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
    """Published landing page delivery for the storefront business."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_published_page(self, slug):
        try:
            page = LandingPageService().get_by_slug(slug)
        except LandingPage.DoesNotExist as exc:
            raise NotFound(_("Landing page not found.")) from exc
        if page.status != LandingPage.Status.PUBLISHED:
            raise NotFound(_("Landing page not found."))
        return page

    def resolve_payload(self, slug):
        page = self.get_published_page(slug)
        page.selected_content = LandingPageContentResolver().resolve(
            page.published_content
        )
        return LandingPageContentSerializer(page).data, page.cache_ttl

    def get(self, request, slug):
        key = landing_page_cache_key(slug)
        cache = CacheService()
        cached = cache.get_public(key)
        if cached is not None:
            return api_response(data=cached)
        data = cache.get_or_set_public(key, lambda: self.resolve_payload(slug))
        return api_response(data=data)
