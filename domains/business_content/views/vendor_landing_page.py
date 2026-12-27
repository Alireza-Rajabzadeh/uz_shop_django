from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from core.responses import api_response
from domains.packages.permissions import RequiresContentLandingPage
from ..models import LandingPage
from ..serializers.landing_page_content_serializer import (
    LandingPageContentSerializer,
)
from ..serializers.landing_page_detail_serializer import (
    LandingPageDetailSerializer,
)
from ..serializers.landing_page_serializer import LandingPageSerializer
from ..services.landing_page_content_resolver import LandingPageContentResolver
from ..services.landing_page_service import LandingPageService
from .base import VendorContentBase


class VendorLandingPageView(VendorContentBase):
    """Vendor authoring of the caller's own landing pages."""

    permission_classes = [IsAuthenticated, RequiresContentLandingPage]

    model = LandingPage
    not_found_message = _("Landing page not found.")

    def get(self, request, resource_id=None, action=None):
        if action == "preview":
            instance = self.get_object(request, resource_id)
            if instance.status not in (
                LandingPage.Status.DRAFT,
                LandingPage.Status.PUBLISHED,
            ):
                raise NotFound(_("Landing page not found."))
            instance.selected_content = (
                LandingPageContentResolver.for_authoring().resolve(
                    instance.draft_content
                )
            )
            return api_response(data=LandingPageContentSerializer(instance).data)

        if resource_id is not None:
            instance = self.get_object(request, resource_id)
            return api_response(data=LandingPageDetailSerializer(instance).data)

        business = self.get_business(request)
        queryset = self.model.objects.filter(business=business).order_by(
            self.resolve_ordering(request)
        )
        data = self.paginate_queryset(queryset, LandingPageSerializer)
        return api_response(data=data)

    def post(self, request, resource_id=None, action=None):
        if action == "publish":
            instance = self.get_object(request, resource_id)
            LandingPageService().publish_page(instance)
            return api_response(data=LandingPageDetailSerializer(instance).data)

        business = self.get_business(request)
        serializer = LandingPageSerializer(
            data=request.data, context={"business": business}
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(business=business)
        return api_response(
            data=LandingPageDetailSerializer(instance).data, status_code=201
        )

    def patch(self, request, resource_id=None, action=None):
        business = self.get_business(request)
        instance = self.owned_object(business, resource_id)
        serializer = LandingPageSerializer(
            instance, data=request.data, partial=True, context={"business": business}
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_response(data=LandingPageDetailSerializer(instance).data)

    def delete(self, request, resource_id=None, action=None):
        instance = self.get_object(request, resource_id)
        LandingPageService().delete_page(instance)
        return api_response(data=None)
