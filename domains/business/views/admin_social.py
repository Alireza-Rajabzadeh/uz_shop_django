from django.shortcuts import get_object_or_404
from rest_framework.views import APIView

from core.permissions import AdminModelPermissions
from core.responses import api_response
from domains.business.serializers import (
    SocialMediaIconSerializer,
    SocialMediaSerializer,
)
from domains.business.models import SocialMedia, SocialMediaIcon
from domains.users.auth import AdminJWTAuthentication

from .base import (
    AdminBusinessBase,
    AdminBusinessDetailDeletable,
    AdminBusinessListCreate,
)


class SocialMediaList(AdminBusinessListCreate):
    model, serializer_class = SocialMedia, SocialMediaSerializer
    search_fields = ("name", "fa_name", "slug")
    filter_fields = ("is_active",)
    ordering_fields = AdminBusinessBase.ordering_fields + ("position", "name", "slug")

    def queryset(self, request):
        queryset = super().queryset(request)
        return queryset.prefetch_related("icons__file__status")


class SocialMediaDetail(AdminBusinessDetailDeletable, SocialMediaList):
    pass


class SocialMediaIconList(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [AdminModelPermissions]
    model = SocialMediaIcon

    def post(self, request, pk):
        social_media = get_object_or_404(SocialMedia, pk=pk)
        serializer = SocialMediaIconSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(social_media=social_media)
        return api_response(data=serializer.data, status_code=201)


class SocialMediaIconDetail(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [AdminModelPermissions]
    model = SocialMediaIcon

    def delete(self, request, pk, icon_pk):
        icon = get_object_or_404(SocialMediaIcon, pk=icon_pk, social_media_id=pk)
        icon.delete()
        return api_response()
