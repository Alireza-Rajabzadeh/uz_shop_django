from collections.abc import Mapping

from django.core.validators import validate_unicode_slug
from rest_framework import serializers

from ..contracts import empty_draft_content
from ..models import Page
from .business_slug_scope_mixin import BusinessSlugScopeMixin
from .publish_state_scope_mixin import PublishStateScopeMixin


class PageSerializer(
    BusinessSlugScopeMixin, PublishStateScopeMixin, serializers.ModelSerializer
):
    slug = serializers.SlugField(
        max_length=50,
        allow_unicode=True,
        validators=[validate_unicode_slug],
    )
    draft_content = serializers.JSONField(
        required=False,
        default=empty_draft_content,
    )

    class Meta:
        model = Page
        validators = []
        fields = [
            "id",
            "business",
            "title",
            "slug",
            "context",
            "draft_content",
            "published_content",
            "status",
            "published_at",
            "cache_ttl",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "business",
            "published_content",
            "published_at",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        initial = getattr(self, "initial_data", None)
        context_provided = isinstance(initial, Mapping) and "context" in initial
        if (
            not context_provided
            and str(validated_data.get("slug", "")).strip().lower() == "footer"
        ):
            validated_data["context"] = Page.Context.SECTION
        return super().create(validated_data)
