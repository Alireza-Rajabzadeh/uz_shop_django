from rest_framework import serializers

from domains.business.models import BusinessProfile
from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.files.models import File
from domains.files.services import FileService

from .base import _active_subdomain


class BusinessProfileSerializer(serializers.ModelSerializer):
    light_logo_id = serializers.PrimaryKeyRelatedField(
        source="light_logo",
        queryset=File.objects.select_related("status"),
        required=False,
        allow_null=True,
        write_only=True,
    )
    light_logo = serializers.SerializerMethodField()
    dark_logo_id = serializers.PrimaryKeyRelatedField(
        source="dark_logo",
        queryset=File.objects.select_related("status"),
        required=False,
        allow_null=True,
        write_only=True,
    )
    dark_logo = serializers.SerializerMethodField()

    class Meta:
        model = BusinessProfile
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_light_logo_id(self, value):
        if value is not None and (
            value.status.name != FileService.STATUS_AVAILABLE or value.file_type != "image"
        ):
            raise serializers.ValidationError("Select an available image file.")
        return value

    def validate_dark_logo_id(self, value):
        if value is not None and (
            value.status.name != FileService.STATUS_AVAILABLE or value.file_type != "image"
        ):
            raise serializers.ValidationError("Select an available image file.")
        return value

    def _get_logo_info(self, file):
        if file is None:
            return None
        try:
            url = FileService().url(file)
        except FileService.Error:
            url = None
        return {
            "id": str(file.id),
            "original_name": file.original_name,
            "content_type": file.content_type,
            "file_type": file.file_type,
            "url": url,
        }

    def get_light_logo(self, obj):
        return self._get_logo_info(obj.light_logo)

    def get_dark_logo(self, obj):
        return self._get_logo_info(obj.dark_logo)


class PublicBusinessProfileSerializer(serializers.ModelSerializer):
    light_logo_url = serializers.SerializerMethodField()
    dark_logo_url = serializers.SerializerMethodField()
    subdomain = serializers.SerializerMethodField()

    class Meta:
        model = BusinessProfile
        # `package` is deliberately excluded: the storefront has no use for a
        # tier id, and this serializer also feeds the public Redis payload
        # under `business:data`.
        exclude = ["cache_ttl", "created_at", "updated_at", "package"]

    def _get_logo_url(self, file):
        if file is None:
            return None
        try:
            return FileService().url(file)
        except FileService.Error:
            return None

    def get_light_logo_url(self, obj):
        return self._get_logo_url(obj.light_logo)

    def get_dark_logo_url(self, obj):
        return self._get_logo_url(obj.dark_logo)

    def get_subdomain(self, obj):
        active = _active_subdomain(obj)
        if active:
            return active.subdomain
        return getattr(obj, "subdomain", None) or getattr(obj, "business_name", "")


class PublicBusinessCardSerializer(serializers.ModelSerializer):
    """The business fields a category directory may expose."""

    name = serializers.CharField(source="display_name", read_only=True)
    slug = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    logo_url = serializers.SerializerMethodField()
    service_modes = serializers.SerializerMethodField()

    class Meta:
        model = BusinessProfile
        fields = ["id", "name", "slug", "city", "logo_url", "availability_status", "service_modes"]

    def get_slug(self, obj):
        active = _active_subdomain(obj)
        if active:
            return active.subdomain
        for attr in ("subdomain", "slug", "business_name"):
            val = getattr(obj, attr, None)
            if val:
                return str(val).strip().lower().replace(" ", "-")
        return ""

    def get_city(self, obj):
        if obj.city_id is None:
            return None
        return obj.city.fa_title or obj.city.name

    def get_logo_url(self, obj):
        logo = obj.light_logo or obj.dark_logo
        if logo is None:
            return None
        try:
            return FileService().url(logo)
        except FileService.Error:
            return None

    def get_service_modes(self, obj):
        return [
            {"code": configuration.service_mode.code, "name": configuration.service_mode.name}
            for configuration in BusinessProfileService.public_service_modes(obj)
        ]
