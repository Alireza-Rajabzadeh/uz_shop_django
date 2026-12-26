from decimal import Decimal

from rest_framework import serializers

from domains.business.models import BusinessCharge
from domains.business.services.business_charge_service import (
    BusinessChargeService,
)


class BusinessChargeSerializer(serializers.ModelSerializer):
    """One business's charge configuration.

    ``business`` is intentionally absent: ownership comes from the
    authenticated vendor, never from the request body.
    """

    class Meta:
        model = BusinessCharge
        fields = [
            "id",
            "name",
            "type",
            "calculation_type",
            "amount",
            "is_active",
            "is_mandatory",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "amount": {"min_value": Decimal("0")},
        }

    def validate(self, attrs):
        calculation_type = attrs.get(
            "calculation_type", getattr(self.instance, "calculation_type", None)
        )
        amount = attrs.get("amount", getattr(self.instance, "amount", None))
        try:
            BusinessChargeService.validate_amount(calculation_type, amount)
        except BusinessChargeService.ValidationError as exc:
            raise serializers.ValidationError(exc.errors) from exc
        return attrs
