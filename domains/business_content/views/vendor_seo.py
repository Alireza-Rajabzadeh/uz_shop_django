from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from core.responses import api_response
from domains.packages.permissions import RequiresContentLandingPage
from ..models import LandingPage, Page
from ..serializers.seo_record_serializer import SEORecordSerializer
from ..services.seo_service import SEOService
from .base import VendorContentBase


#: The two page-shaped resources this domain stores SEO for.
RESOURCE_CONFIG = {
    "landing_page": {
        "model": LandingPage,
        "not_found": _("Landing page not found."),
        "permission_classes": [IsAuthenticated, RequiresContentLandingPage],
    },
    "page": {
        "model": Page,
        "not_found": _("Page not found."),
        "permission_classes": [IsAuthenticated],
    },
}


class VendorSEOView(VendorContentBase):
    """The vendor's SEO record attached to one of its own pages.

    The landing-page SEO route is gated by the `content.landingpage`
    entitlement, the page route is not. The URLconf passes `resource_type`
    as a kwarg, so the permission list is chosen per request in
    `get_permissions()` rather than declared on the class.

    Known gap: `RequiresContentLandingPage` resolves the business without the
    tenant check, so a vendor whose tenant header points at another business
    can get a 402 before the 404 that `get_business()` would raise. Fixing it
    means changing `domains/packages/permissions.py`, which is out of scope
    for this domain.
    """

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        config = RESOURCE_CONFIG.get(self.kwargs.get("resource_type", ""))
        classes = config["permission_classes"] if config else self.permission_classes
        return [permission() for permission in classes]

    def resolve_resource(self, request, resource_type, resource_id):
        config = RESOURCE_CONFIG.get(resource_type)
        if not config:
            raise NotFound(_("SEO resource not found."))
        business = self.get_business(request)
        resource = config["model"].objects.filter(
            id=resource_id, business=business
        ).first()
        if resource is None:
            raise NotFound(config["not_found"])
        return resource

    def get(self, request, resource_id, resource_type):
        self.resolve_resource(request, resource_type, resource_id)
        record = SEOService.get_record(resource_type, resource_id)
        return api_response(
            data=SEORecordSerializer(record).data if record else None
        )

    def put(self, request, resource_id, resource_type):
        self.resolve_resource(request, resource_type, resource_id)
        record = SEOService.get_record(resource_type, resource_id)
        serializer = SEORecordSerializer(record, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        record = SEOService.save_record(
            resource_type, resource_id, serializer.validated_data
        )
        return api_response(data=SEORecordSerializer(record).data)

    def delete(self, request, resource_id, resource_type):
        self.resolve_resource(request, resource_type, resource_id)
        SEOService.delete_record(resource_type, resource_id)
        return api_response(data=None)
