from rest_framework import serializers

from domains.business.models import BusinessSocialLink, SocialMedia, SocialMediaIcon
from domains.files.services import FileService

from .base import ImmutableKeySerializer
from .social_media_serializer import PublicSocialMediaSerializer


class BusinessSocialLinkSerializer(ImmutableKeySerializer):
    social_media_id = serializers.PrimaryKeyRelatedField(
        source="social_media",
        queryset=SocialMedia.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )
    social_media = PublicSocialMediaSerializer(read_only=True)
    icon_id = serializers.PrimaryKeyRelatedField(
        source="icon",
        queryset=SocialMediaIcon.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )
    icon = serializers.SerializerMethodField()

    class Meta:
        model = BusinessSocialLink
        fields = [
            "id", "business", "key", "title", "social_media_id", "social_media",
            "url", "icon_id", "icon", "visibility", "status",
            "position", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_icon(self, obj):
        if obj.icon is None:
            return None
        try:
            url = FileService().url(obj.icon.file)
        except FileService.Error:
            url = None
        return {
            "id": obj.icon.id,
            "label": obj.icon.label,
            "url": url,
        }


class PublicBusinessSocialLinkSerializer(serializers.ModelSerializer):
    social_media = PublicSocialMediaSerializer(read_only=True)
    icon_url = serializers.SerializerMethodField()

    class Meta:
        model = BusinessSocialLink
        fields = ["key", "title", "social_media", "url", "icon_url", "position"]

    def get_icon_url(self, obj):
        if obj.icon is None:
            return None
        try:
            return FileService().url(obj.icon.file)
        except FileService.Error:
            return None
