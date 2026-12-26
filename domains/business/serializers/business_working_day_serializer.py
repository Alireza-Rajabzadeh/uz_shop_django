from rest_framework import serializers

from domains.business.models import BusinessWorkingDay
from domains.business.services.business_working_day_service import (
    BusinessWorkingDayService,
)


class BusinessWorkingDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessWorkingDay
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        values = {name: attrs.get(name, getattr(self.instance, name, None)) for name in ("is_open", "opens_at", "closes_at", "second_opens_at", "second_closes_at")}
        try:
            BusinessWorkingDayService.validate_intervals(values)
        except BusinessWorkingDayService.ValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc
        return attrs


class PublicBusinessWorkingDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessWorkingDay
        exclude = ["created_at", "updated_at"]
