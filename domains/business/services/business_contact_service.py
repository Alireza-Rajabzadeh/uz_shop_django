from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from domains.business.models import BusinessPhone, BusinessSocialLink


class BusinessContactService:
    """Orders the contact rows that hang off one business.

    Phones and social links share the same ordering contract: a reorder names
    every row of the business exactly once and assigns positions in that
    order. Each model owns its own message so the panel can say which list
    the submission did not match.
    """

    class ValidationError(Exception):
        def __init__(self, errors):
            self.errors = errors
            super().__init__(str(errors))

    ORDERING_MESSAGES = {
        BusinessPhone: _("Provide every phone exactly once."),
        BusinessSocialLink: _("Provide every social link exactly once."),
    }

    @classmethod
    @transaction.atomic
    def reorder(cls, model, business, ordered_ids):
        """Apply a complete ordering, or raise when it does not name every row."""
        rows = list(
            model.objects.select_for_update(of=("self",))
            .filter(business=business)
            .order_by("position", "id")
        )
        existing_ids = {row.id for row in rows}
        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != existing_ids:
            raise cls.ValidationError(cls.ORDERING_MESSAGES[model])

        by_id = {row.id: row for row in rows}
        ordered = [by_id[row_id] for row_id in ordered_ids]
        updated_at = timezone.now()
        for position, row in enumerate(ordered):
            row.position = position
            row.updated_at = updated_at
        model.objects.bulk_update(ordered, ["position", "updated_at"])
        return ordered
