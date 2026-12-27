from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound, ValidationError

from core.responses import api_response
from ..models import Page
from ..serializers.page_content_serializer import PageContentSerializer
from ..serializers.page_detail_serializer import PageDetailSerializer
from ..serializers.page_serializer import PageSerializer
from ..services.landing_page_content_resolver import LandingPageContentResolver
from ..services.page_service import PageService
from .base import VendorContentBase


class VendorPageView(VendorContentBase):
    """Vendor authoring of the caller's own content pages."""

    model = Page
    not_found_message = _("Page not found.")
    ordering_fields = (
        "id",
        "title",
        "slug",
        "context",
        "status",
        "created_at",
        "updated_at",
    )

    def resolve_filtered_queryset(self, request, business):
        queryset = self.model.objects.filter(business=business)
        page_context = request.query_params.get("context", "").strip()
        if page_context:
            if page_context not in Page.Context.values:
                raise ValidationError({"context": _("Invalid page context.")})
            queryset = queryset.filter(context=page_context)
        return queryset.order_by(self.resolve_ordering(request))

    @staticmethod
    def resolve_exclude_component_ids(request):
        """The publish-time slot exclusion list, or ``None`` when absent.

        An explicit ``null`` means "exclude nothing"; anything other than a
        list of strings is a 400 rather than a silent full publish.
        """
        if not isinstance(request.data, dict) or "exclude_component_ids" not in request.data:
            return None
        raw = request.data.get("exclude_component_ids")
        if raw is None:
            return None
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
            raise ValidationError(
                {
                    "exclude_component_ids": [
                        _("exclude_component_ids must be a list of component IDs.")
                    ]
                }
            )
        return raw

    def get(self, request, resource_id=None, action=None):
        if action == "preview":
            instance = self.get_object(request, resource_id)
            if instance.status not in (Page.Status.DRAFT, Page.Status.PUBLISHED):
                raise NotFound(_("Page not found."))
            instance.selected_content = (
                LandingPageContentResolver.for_authoring().resolve(
                    instance.draft_content
                )
            )
            return api_response(data=PageContentSerializer(instance).data)

        if resource_id is not None:
            instance = self.get_object(request, resource_id)
            return api_response(data=PageDetailSerializer(instance).data)

        business = self.get_business(request)
        queryset = self.resolve_filtered_queryset(request, business)
        data = self.paginate_queryset(queryset, PageSerializer)
        return api_response(data=data)

    def post(self, request, resource_id=None, action=None):
        if action == "publish":
            instance = self.get_object(request, resource_id)
            exclude_ids = self.resolve_exclude_component_ids(request)
            PageService().publish_page(instance, exclude_component_ids=exclude_ids)
            return api_response(data=PageDetailSerializer(instance).data)

        business = self.get_business(request)
        serializer = PageSerializer(data=request.data, context={"business": business})
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(business=business)
        return api_response(
            data=PageDetailSerializer(instance).data, status_code=201
        )

    def patch(self, request, resource_id=None, action=None):
        business = self.get_business(request)
        instance = self.owned_object(business, resource_id)
        serializer = PageSerializer(
            instance, data=request.data, partial=True, context={"business": business}
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_response(data=PageDetailSerializer(instance).data)

    def delete(self, request, resource_id=None, action=None):
        instance = self.get_object(request, resource_id)
        PageService().delete_page(instance)
        return api_response(data=None)
