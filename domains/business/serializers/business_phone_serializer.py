from rest_framework import serializers

from domains.business.models import BusinessPhone

from .base import ImmutableKeySerializer


class BusinessPhoneSerializer(ImmutableKeySerializer):
    class Meta:
        model = BusinessPhone
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class PublicBusinessPhoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessPhone
        fields = ["key", "title", "number", "extension", "position"]
