from rest_framework import serializers

from domains.business.models import SocialMedia, SocialMediaIcon
from domains.files.models import File
from domains.files.services import FileService


class SocialMediaIconSerializer(serializers.ModelSerializer):
    file_id = serializers.PrimaryKeyRelatedField(
        source="file",
        queryset=File.objects.select_related("status"),
        write_only=True,
    )
    file = serializers.SerializerMethodField()

    class Meta:
        model = SocialMediaIcon
        fields = ["id", "file_id", "file", "label", "position", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_file_id(self, value):
        if value.status.name != FileService.STATUS_AVAILABLE or value.file_type != "image":
            raise serializers.ValidationError("Select an available image file.")
        return value

    def get_file(self, obj):
        file = obj.file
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


class SocialMediaSerializer(serializers.ModelSerializer):
    icons = SocialMediaIconSerializer(many=True, read_only=True)

    class Meta:
        model = SocialMedia
        fields = ["id", "name", "fa_name", "slug", "is_active", "position", "icons", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class PublicSocialMediaSerializer(serializers.ModelSerializer):
    icons = serializers.SerializerMethodField()

    class Meta:
        model = SocialMedia
        fields = ["id", "name", "fa_name", "slug", "position", "icons"]

    def get_icons(self, obj):
        icons = obj.icons.all()
        result = []
        for icon in icons:
            try:
                url = FileService().url(icon.file)
            except FileService.Error:
                url = None
            result.append({
                "id": icon.id,
                "label": icon.label,
                "url": url,
                "position": icon.position,
            })
        return result
