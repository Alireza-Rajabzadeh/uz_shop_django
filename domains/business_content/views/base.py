from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.vendor.auth import VendorJWTAuthentication


class VendorContentBase(APIView):
    """Base for the vendor authoring views.

    Every row in this domain belongs to a business, and a caller only ever
    sees its own. Ownership is resolved once, here, through
    `BusinessProfileService.for_vendor`, so a request whose resolved tenant is
    not the vendor's own business answers 404 exactly like a missing profile
    instead of silently operating on the vendor's rows.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    model = None
    #: Subclasses set the message for a missing row; there is no generic
    #: default because every route names its own resource.
    not_found_message = None
    ordering_fields = ("id", "title", "slug", "status", "created_at", "updated_at")
    default_ordering = "-updated_at"

    @staticmethod
    def get_business(request):
        try:
            business = BusinessProfileService.for_vendor(
                request.user, tenant=getattr(request, "business", None)
            )
        except BusinessProfileService.TenantMismatch as exc:
            raise NotFound(str(exc)) from exc
        if business is None:
            raise NotFound(_("Business profile not found."))
        return business

    def owned_object(self, business, resource_id):
        """One of ``business``'s rows, or 404 when it does not own that id."""
        instance = self.model.objects.filter(id=resource_id, business=business).first()
        if instance is None:
            raise NotFound(self.not_found_message)
        return instance

    def get_object(self, request, resource_id):
        return self.owned_object(self.get_business(request), resource_id)

    def resolve_ordering(self, request):
        """The requested ordering when the allowlist permits it, else the default."""
        ordering = request.query_params.get("ordering", self.default_ordering)
        if ordering.removeprefix("-") not in self.ordering_fields:
            return self.default_ordering
        return ordering

    def paginate_queryset(self, queryset, serializer=None):
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(queryset, self.request, view=self)
        data = serializer(page, many=True).data if serializer else page
        return paginator.get_paginated_response(data).data
