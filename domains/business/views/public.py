from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from core.responses import api_response
from core.services import CacheService
from domains.business.serializers import (
    PublicBusinessCardSerializer,
    PublicBusinessCategorySerializer,
    PublicBusinessPhoneSerializer,
    PublicBusinessProfileSerializer,
    PublicBusinessSocialLinkSerializer,
    PublicBusinessWorkingDaySerializer,
    PublicSocialMediaSerializer,
)
from domains.business.cache import BUSINESS_CACHE_KEY
from domains.business.models import SocialMedia
from domains.business.services.business_category_service import (
    BusinessCategoryService,
)
from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.catalog.models import Category


class PublicBusinessView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def resolve_payload(self):
        """Return the public business payload and its cache TTL.

        A business without a profile is still a valid response, but there
        is no `cache_ttl` to honour, so nothing is stored.
        """
        objects = BusinessProfileService.public_data(
            business=getattr(self.request, "business", None)
        )
        profile = objects["profile"]
        data = {
            "profile": PublicBusinessProfileSerializer(profile).data if profile else None,
            "phones": PublicBusinessPhoneSerializer(objects["phones"], many=True).data,
            "social_links": PublicBusinessSocialLinkSerializer(objects["social_links"], many=True).data,
            "working_hours": PublicBusinessWorkingDaySerializer(objects["working_hours"], many=True).data,
            "categories": PublicBusinessCategorySerializer(objects["categories"], many=True).data,
        }
        return data, (profile.cache_ttl if profile else None)

    def get(self, request):
        cache = CacheService()
        business = getattr(request, "business", None)
        # The tenant middleware sets `request.business`, not `request.business_id`,
        # so a tenant payload must be keyed off the business it belongs to.
        cache_key = (
            f"{BUSINESS_CACHE_KEY}:{business.id}"
            if business is not None
            else BUSINESS_CACHE_KEY
        )
        cached = cache.get_public(cache_key)
        if cached is not None:
            return api_response(data=cached)
        data = cache.get_or_set_public(cache_key, self.resolve_payload)
        return api_response(data=data)


class PublicSocialMediaListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        social_medias = SocialMedia.objects.filter(is_active=True).prefetch_related("icons__file__status")
        return api_response(data=PublicSocialMediaSerializer(social_medias, many=True).data)


class PublicBusinessDetailView(APIView):
    """The public directory card for one active business."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, pk):
        business = get_object_or_404(
            BusinessProfileService.public_card_businesses(), pk=pk
        )
        return api_response(data=PublicBusinessCardSerializer(business).data)


class PublicBusinessByCategoryView(APIView):
    """Active businesses registered under one catalog category.

    The slug may name a child category: only root categories can be
    registered against a business, so the query is resolved to the root.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        category = get_object_or_404(Category, slug=slug)
        root, queryset = BusinessCategoryService.category_businesses(
            category, request.query_params.get("q", "").strip()
        )
        if root.status.name.casefold() != "active":
            raise NotFound("Category not found.")

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return api_response(
            data=paginator.get_paginated_response(
                PublicBusinessCardSerializer(page, many=True).data
            ).data
        )
