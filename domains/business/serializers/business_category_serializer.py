from rest_framework import serializers

from domains.business.models import BusinessCategory
from domains.catalog.models import Category


class PublicBusinessCategorySerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="category.id", read_only=True)
    name = serializers.CharField(source="category.name", read_only=True)
    fa_name = serializers.CharField(source="category.fa_name", read_only=True)
    slug = serializers.CharField(source="category.slug", read_only=True)

    class Meta:
        model = BusinessCategory
        fields = ["id", "name", "fa_name", "slug"]


class BusinessCategorySerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_fa_name = serializers.CharField(source="category.fa_name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)

    class Meta:
        model = BusinessCategory
        fields = ["id", "category", "category_name", "category_fa_name", "category_slug", "created_at"]
        read_only_fields = ["id", "created_at"]


class BusinessCategoryUpsertSerializer(serializers.Serializer):
    category_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )

    def validate_category_ids(self, value):
        existing = set(Category.objects.filter(id__in=value).values_list("id", flat=True))
        missing = set(value) - existing
        if missing:
            raise serializers.ValidationError(f"Category IDs not found: {sorted(missing)}")

        non_roots = set(
            Category.objects.filter(id__in=value, parent__isnull=False)
            .values_list("id", flat=True)
        )
        if non_roots:
            raise serializers.ValidationError(
                f"Only root categories can be selected. Child category IDs: {sorted(non_roots)}"
            )
        return value


class CategoryBrowseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    fa_name = serializers.CharField(allow_null=True)
    slug = serializers.SlugField()
    has_children = serializers.BooleanField()
    selected = serializers.BooleanField()
