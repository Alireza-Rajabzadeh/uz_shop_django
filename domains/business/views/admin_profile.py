from django.shortcuts import get_object_or_404
from rest_framework.views import APIView

from core.permissions import AdminModelPermissions
from core.responses import api_response
from domains.business.serializers import (
    BusinessCategorySerializer,
    BusinessCategoryUpsertSerializer,
    BusinessProfileSerializer,
)
from domains.business.models import BusinessCategory, BusinessProfile
from domains.business.services.business_category_service import (
    BusinessCategoryService,
)
from domains.users.auth import AdminJWTAuthentication

from .base import AdminBusinessDetail, AdminBusinessListCreate


class ProfileList(AdminBusinessListCreate):
    model, serializer_class = BusinessProfile, BusinessProfileSerializer
    search_fields = ("business_name", "display_name", "legal_name", "email")


class ProfileDetail(AdminBusinessDetail, ProfileList):
    """A business profile is never deleted: it is the vendor's business.

    Ban or retire a business by moving its status instead.
    """


class AdminBusinessProfileCategoryView(APIView):
    """The catalog categories one business profile is registered under.

    Only root categories may be registered, and PUT replaces the whole set.
    The rows always belonged to a profile; the route names the one to read or
    replace instead of assuming the first profile in the table.
    """

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [AdminModelPermissions]
    model = BusinessCategory

    def get(self, request, pk):
        business = get_object_or_404(BusinessProfile, pk=pk)
        return api_response(
            data=BusinessCategorySerializer(BusinessCategoryService.profile_categories(business), many=True).data
        )

    def put(self, request, pk):
        business = get_object_or_404(BusinessProfile, pk=pk)
        serializer = BusinessCategoryUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        categories = BusinessCategoryService.replace_profile_categories(
            business, serializer.validated_data["category_ids"]
        )
        return api_response(data=BusinessCategorySerializer(categories, many=True).data)
