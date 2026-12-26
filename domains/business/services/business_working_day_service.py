from django.db import transaction
from django.utils.translation import gettext as _

from domains.business.models import BusinessWorkingDay


class BusinessWorkingDayService:
    """Validates and persists one vendor's weekly opening hours.

    Working days belong to the vendor, not to a business profile, and a
    vendor has at most one row per weekday. The interval rule is shared by
    every write path so the admin and vendor serializers cannot drift.
    """

    class ValidationError(Exception):
        def __init__(self, errors):
            self.errors = errors
            super().__init__(str(errors))

    @staticmethod
    def list_for_vendor(vendor):
        return BusinessWorkingDay.objects.filter(vendor=vendor)

    @classmethod
    def validate_intervals(cls, values):
        """Check one working day's times, raising the panel's message."""
        first = (values.get("opens_at"), values.get("closes_at"))
        second = (values.get("second_opens_at"), values.get("second_closes_at"))
        if values.get("is_open") and (None in first or first[0] >= first[1]):
            raise cls.ValidationError(
                _("Open days require opens_at before closes_at.")
            )
        if not values.get("is_open") and any(first + second):
            raise cls.ValidationError(_("Closed days cannot have time intervals."))
        if (second[0] is None) != (second[1] is None):
            raise cls.ValidationError(_("Both second interval times are required."))
        if second[0] is not None and (
            second[0] >= second[1] or second[0] < first[1]
        ):
            raise cls.ValidationError(
                _("Second interval must be ordered and cannot overlap the first.")
            )
        return values

    @classmethod
    @transaction.atomic
    def upsert(cls, vendor, **values):
        """Create or replace the vendor's row for one weekday."""
        cls.validate_intervals(values)
        defaults = {
            "is_open": values.get("is_open", False),
            "opens_at": values.get("opens_at"),
            "closes_at": values.get("closes_at"),
            "second_opens_at": values.get("second_opens_at"),
            "second_closes_at": values.get("second_closes_at"),
            "description": values.get("description", ""),
        }
        day, created = BusinessWorkingDay.objects.select_for_update().get_or_create(
            vendor=vendor,
            weekday=values["weekday"],
            defaults=defaults,
        )
        if not created:
            for field, value in defaults.items():
                setattr(day, field, value)
            day.save()
        return day
