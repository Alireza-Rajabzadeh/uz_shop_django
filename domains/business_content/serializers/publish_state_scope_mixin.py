"""The published state is produced by the publish action, not by a payload."""

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers


class PublishStateScopeMixin:
    """Keep publishing a backend decision.

    `published_content` and `published_at` are written by
    `POST .../<id>/publish`, which also applies the publishing rules (promote
    the draft, honour `exclude_component_ids`). Accepting them on create or
    PATCH would let a caller publish around those rules, so both are read-only
    here and an explicit attempt is a 400 rather than a silent drop.

    `status` stays writable for `draft` and `archived` — pulling a page out of
    the storefront is an ordinary edit — but `published` is refused for the
    same reason: a bare flag flip would serve a draft that was never promoted
    through the endpoint that validates it.
    """

    #: Owned by the publish action; shared so both serializers stay in step.
    PUBLISH_OWNED_FIELDS = ("published_content", "published_at")

    def validate_status(self, value):
        model = getattr(getattr(self, "Meta", None), "model", None)
        published = getattr(getattr(model, "Status", None), "PUBLISHED", "published")
        if value == published:
            raise serializers.ValidationError(
                _("Publishing is done through the publish endpoint.")
            )
        return value

    def validate(self, attrs):
        rejected = {
            field: [str(_("This field is set by the publish endpoint."))]
            for field in self.PUBLISH_OWNED_FIELDS
            if isinstance(getattr(self, "initial_data", None), dict)
            and field in self.initial_data
        }
        if rejected:
            raise serializers.ValidationError(rejected)
        return super().validate(attrs)
