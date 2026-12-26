from django.db import transaction
from django.db.models import Exists, OuterRef, Q

from domains.business.models import BusinessCategory
from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.catalog.models import Category


class BusinessCategoryService:
    """The catalog categories one business registers under.

    Registration is root-only: the picker, the public browse query, and the
    storefront layout all compare against root ids, so every write folds a
    child id to its root instead of letting the row drift below it.
    """

    @staticmethod
    def profile_categories(business):
        """The catalog categories one business is registered under."""
        return BusinessCategory.objects.filter(business=business).select_related("category")

    @staticmethod
    def registered_category_ids(business):
        """The category ids one business is registered under."""
        if business is None:
            return set()
        return set(
            BusinessCategory.objects.filter(business=business).values_list(
                "category_id", flat=True
            )
        )

    @classmethod
    def root_category(cls, category):
        """The top-level category a business registration belongs to.

        Only root categories can be registered against a business, so a
        child slug is resolved to its root before filtering.
        """
        seen = set()
        current = category
        while current.parent_id is not None and current.id not in seen:
            seen.add(current.id)
            current = current.parent
        return current

    @classmethod
    def root_category_ids(cls, category_ids):
        """Resolve category ids to their roots, dropping duplicates.

        A child id can still reach a write through old data or development
        fixtures built before the taxonomy grew parents, so resolve here
        rather than letting the row drift out of every root-level read.
        """
        parent_by_id = dict(Category.objects.values_list("id", "parent_id"))
        resolved = {}

        def root_of(category_id):
            if category_id in resolved:
                return resolved[category_id]
            seen = set()
            current = category_id
            while (
                current in parent_by_id
                and parent_by_id[current] is not None
                and current not in seen
            ):
                seen.add(current)
                current = parent_by_id[current]
            resolved[category_id] = current
            return current

        return {root_of(category_id) for category_id in category_ids}

    @classmethod
    @transaction.atomic
    def replace_profile_categories(cls, business, category_ids):
        """Replace the whole registered-category set for one business.

        Only the difference is written, so a category that stays registered
        keeps its row and `created_at`.
        """
        existing_ids = cls.registered_category_ids(business)
        new_ids = cls.root_category_ids(category_ids)
        to_remove = existing_ids - new_ids
        to_add = new_ids - existing_ids

        if to_remove:
            BusinessCategory.objects.filter(
                business=business, category_id__in=to_remove
            ).delete()

        if to_add:
            BusinessCategory.objects.bulk_create([
                BusinessCategory(business=business, category_id=category_id)
                for category_id in to_add
            ])

        return cls.profile_categories(business)

    @classmethod
    def category_businesses(cls, category, search=""):
        """Active businesses registered under a category's root."""
        root = cls.root_category(category)
        queryset = BusinessProfileService.public_card_businesses().filter(
            categories__category_id=root.id,
        )
        if search:
            queryset = queryset.filter(
                Q(display_name__icontains=search)
                | Q(business_name__icontains=search)
            )
        return root, queryset.distinct().order_by("display_name", "id")

    @classmethod
    def browse(cls, business, *, parent_id=None):
        """One level of the category picker in the shape the panel reads."""
        queryset = (
            Category.objects.annotate(
                has_children=Exists(
                    Category.objects.filter(parent_id=OuterRef("pk"))
                )
            )
            .order_by("name")
        )
        if parent_id is None:
            queryset = queryset.filter(parent__isnull=True)
        else:
            queryset = queryset.filter(parent_id=parent_id)

        selected_ids = cls.registered_category_ids(business)
        return [
            {
                "id": category.id,
                "name": category.name,
                "fa_name": category.fa_name,
                "slug": category.slug,
                "has_children": category.has_children,
                "selected": category.id in selected_ids,
            }
            for category in queryset
        ]

    @classmethod
    def shop_categories(cls, business):
        """The categories this shop sells under, in the shop's own browse shape.

        Registrations are always root categories, so `selected` is the whole
        answer here and the browse list never has to be walked to build it.
        """
        configurations = (
            cls.profile_categories(business)
            .annotate(
                category_has_children=Exists(
                    Category.objects.filter(parent_id=OuterRef("category_id"))
                )
            )
            .order_by("category__name")
        )
        return [
            {
                "id": configuration.category_id,
                "name": configuration.category.name,
                "fa_name": configuration.category.fa_name,
                "slug": configuration.category.slug,
                "has_children": configuration.category_has_children,
                "selected": True,
            }
            for configuration in configurations
        ]
