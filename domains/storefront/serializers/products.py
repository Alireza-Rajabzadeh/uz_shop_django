import re

from rest_framework import serializers

from domains.business.models import BusinessProfile
from domains.catalog.models import (
    Brand,
    Category,
    CategoryDetailOption,
    VariantOption,
)
from domains.storefront.search.contracts import FacetSelection, ProductSearchCriteria


FACET_PARAMETER = re.compile(r"^(detail|variant)\[(\d+)]$")


class FacetSelectionSerializer(serializers.Serializer):
    field_id = serializers.IntegerField(min_value=1)
    value_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )

    def validate_value_ids(self, value_ids):
        return list(dict.fromkeys(value_ids))


class StorefrontProductSearchQuerySerializer(serializers.Serializer):
    """Query surface of ``GET /storefront/products``.

    ``include_unavailable`` returns the requested ``ids`` even when the current
    tenant has no active offer for them, so a caller can render an "unavailable"
    card instead of silently dropping the product. It requires ``ids`` and, in
    that mode, ``in_stock``/``on_sale``/``price_min``/``price_max`` listing
    filters are ignored; ``business_id`` (or its legacy alias ``business``)
    only narrows (and prices) the offers.
    """

    q = serializers.CharField(
        required=False, allow_blank=True, max_length=200, trim_whitespace=True
    )
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        default=list,
        max_length=100,
    )
    category_ids = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    brand_ids = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    detail_filters = FacetSelectionSerializer(many=True, required=False, default=list)
    variant_filters = FacetSelectionSerializer(many=True, required=False, default=list)
    # `business_id` is the canonical scoping parameter (matching
    # BusinessAwareSerializer and the vendor panel's automatic injection).
    # `business` is kept as a backward-compatible alias for existing callers.
    business_id = serializers.IntegerField(min_value=1, required=False)
    business = serializers.IntegerField(min_value=1, required=False)
    price_min = serializers.DecimalField(
        max_digits=15, decimal_places=2, min_value=0, required=False
    )
    price_max = serializers.DecimalField(
        max_digits=15, decimal_places=2, min_value=0, required=False
    )
    in_stock = serializers.BooleanField(required=False, allow_null=True)
    on_sale = serializers.BooleanField(required=False, allow_null=True)
    ordering = serializers.ChoiceField(
        choices=["relevance", "price_asc", "price_desc", "name"],
        required=False,
        default="relevance",
    )
    page = serializers.IntegerField(min_value=1, required=False, default=1)
    page_size = serializers.IntegerField(
        min_value=1, max_value=100, required=False, default=24
    )
    include_facets = serializers.BooleanField(required=False, default=True)
    include_unavailable = serializers.BooleanField(required=False, default=False)

    @classmethod
    def from_query_params(cls, query_params):
        scalar_fields = (
            "q",
            "business",
            "business_id",
            "price_min",
            "price_max",
            "in_stock",
            "on_sale",
            "ordering",
            "page",
            "page_size",
            "include_facets",
            "include_unavailable",
        )
        payload = {
            field: query_params.get(field)
            for field in scalar_fields
            if field in query_params
        }
        payload["ids"] = query_params.getlist("ids")
        payload["category_ids"] = query_params.getlist("category")
        payload["brand_ids"] = query_params.getlist("brand")
        detail_filters = []
        variant_filters = []
        for key in query_params:
            match = FACET_PARAMETER.match(key)
            if not match:
                continue
            selection = {
                "field_id": match.group(2),
                "value_ids": query_params.getlist(key),
            }
            target = detail_filters if match.group(1) == "detail" else variant_filters
            target.append(selection)
        payload["detail_filters"] = detail_filters
        payload["variant_filters"] = variant_filters
        return cls(data=payload)

    def validate(self, attrs):
        if attrs.get("price_min") is not None and attrs.get("price_max") is not None:
            if attrs["price_min"] > attrs["price_max"]:
                raise serializers.ValidationError({
                    "price_max": "Maximum price must not be below minimum price."
                })
        attrs["ids"] = list(dict.fromkeys(attrs.get("ids") or []))
        if attrs.get("include_unavailable") and not attrs["ids"]:
            raise serializers.ValidationError({
                "include_unavailable": "Select products with `ids` to include unavailable ones."
            })
        attrs["category_ids"] = self._resolve_ids(
            Category, attrs["category_ids"], "category"
        )
        attrs["brand_ids"] = self._resolve_ids(Brand, attrs["brand_ids"], "brand")
        # `business_id` wins over the legacy `business` alias so the stored
        # seller scope injected by the panel cannot be overridden by a caller.
        business_id = attrs.get("business_id")
        if business_id is None:
            business_id = attrs.get("business")
        if business_id is not None and not BusinessProfile.objects.filter(
            id=business_id
        ).exists():
            raise serializers.ValidationError({
                "business_id": "Selected seller does not exist."
            })
        attrs["business_id"] = business_id
        self._validate_facet_options(attrs["detail_filters"], detail=True)
        self._validate_facet_options(attrs["variant_filters"], detail=False)
        return attrs

    @staticmethod
    def _resolve_ids(model, tokens, field):
        ids = []
        slugs = []
        for token in tokens:
            value = str(token).strip()
            if value.isdigit():
                ids.append(int(value))
            else:
                slugs.append(value.lower())
        if slugs:
            resolved = dict(
                model.objects.filter(slug__in=slugs).values_list("slug", "id")
            )
            for slug in slugs:
                if slug not in resolved:
                    raise serializers.ValidationError({
                        field: "One or more selected values do not exist."
                    })
                ids.append(resolved[slug])
        found = set(model.objects.filter(id__in=ids).values_list("id", flat=True))
        if found != set(ids):
            raise serializers.ValidationError({
                field: "One or more selected values do not exist."
            })
        return ids

    @staticmethod
    def _validate_facet_options(selections, *, detail):
        option_model = CategoryDetailOption if detail else VariantOption
        relation_field = "detail_id" if detail else "attribute_id"
        error_field = "detail" if detail else "variant"
        for selection in selections:
            filters = {
                "id__in": selection["value_ids"],
                relation_field: selection["field_id"],
            }
            if detail:
                filters["detail__filterable"] = True
            found = set(
                option_model.objects.filter(**filters).values_list("id", flat=True)
            )
            if found != set(selection["value_ids"]):
                raise serializers.ValidationError({
                    error_field: (
                        "One or more selected options do not belong to this filter."
                    )
                })

    def to_criteria(self, business=None):
        data = self.validated_data
        business_id = data.get("business_id")
        if business_id is None:
            business_id = data.get("business")
        if business_id is None and business is not None:
            business_id = getattr(business, "id", business)
        return ProductSearchCriteria(
            query=data.get("q", ""),
            product_ids=tuple(data["ids"]),
            category_ids=tuple(dict.fromkeys(data["category_ids"])),
            brand_ids=tuple(dict.fromkeys(data["brand_ids"])),
            detail_filters=tuple(
                FacetSelection(item["field_id"], tuple(item["value_ids"]))
                for item in data["detail_filters"]
            ),
            variant_filters=tuple(
                FacetSelection(item["field_id"], tuple(item["value_ids"]))
                for item in data["variant_filters"]
            ),
            business_id=business_id,
            minimum_price=data.get("price_min"),
            maximum_price=data.get("price_max"),
            in_stock=data.get("in_stock"),
            on_sale=data.get("on_sale"),
            ordering=data["ordering"],
            page=data["page"],
            page_size=data["page_size"],
            include_facets=data["include_facets"],
            include_unavailable=data["include_unavailable"],
        )


class StorefrontOfferQuerySerializer(serializers.Serializer):
    page = serializers.IntegerField(min_value=1, required=False, default=1)
    page_size = serializers.IntegerField(
        min_value=1, max_value=100, required=False, default=20
    )
