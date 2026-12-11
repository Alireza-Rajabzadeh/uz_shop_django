from django.db import transaction
from django.db.models import Prefetch, Q

from domains.business.enums.BusinessStatusEnum import BusinessStatusEnum
from domains.business.models import (
    BusinessCategory,
    BusinessPhone,
    BusinessProfile,
    BusinessProfileServiceMode,
    BusinessSocialLink,
    BusinessWorkingDay,
    RecordStatus,
    Visibility,
)


class BusinessService:
    @staticmethod
    def get_active_by_slug(slug: str):
        """Resolve the active BusinessProfile by its subdomain, slug, or business_name.

        Prioritizes the authoritative `BusinessSubdomain` model (handling ACTIVE and
        REDIRECT historical subdomains), while gracefully falling back to
        case-insensitive `business_name`. Only active businesses are resolved.
        """
        if not slug or not slug.strip():
            return None

        slug = slug.strip().lower()
        active_status = BusinessStatusEnum.ACTIVE.value

        # 1. Authoritative lookup in BusinessSubdomain (ACTIVE or historical REDIRECT)
        from domains.business.models import BusinessSubdomain
        from domains.business.enums import BusinessSubdomainEnum

        subdomain_record = (
            BusinessSubdomain.objects.filter(subdomain__iexact=slug)
            .select_related("business", "status")
            .first()
        )
        if subdomain_record:
            if subdomain_record.status_id in (
                BusinessSubdomainEnum.ACTIVE.value,
                BusinessSubdomainEnum.REDIRECT.value,
            ):
                business = subdomain_record.business
                if business and business.status_id == active_status:
                    return business
            return None

        # 2. Fallback to business_name for backwards compatibility
        business = BusinessProfile.objects.filter(
            business_name__iexact=slug, status_id=active_status
        ).first()
        if business:
            return business

        if "-" in slug:
            business = BusinessProfile.objects.filter(
                business_name__iexact=slug.replace("-", " "), status_id=active_status
            ).first()
            if business:
                return business

        return None

    @staticmethod
    def public_data(business=None):
        profile = business if business is not None else BusinessProfile.objects.first()
        if profile is None:
            return {
                "profile": None,
                "phones": BusinessPhone.objects.none(),
                "social_links": BusinessSocialLink.objects.none(),
                "working_hours": BusinessWorkingDay.objects.none(),
                "categories": BusinessCategory.objects.none(),
            }
        working_hours = BusinessWorkingDay.objects.filter(vendor__isnull=True)
        if profile.vendor_id:
            working_hours = BusinessWorkingDay.objects.filter(
                Q(vendor=profile.vendor) | Q(vendor__isnull=True)
            )
        return {
            "profile": profile,
            "phones": BusinessPhone.objects.filter(
                Q(business=profile) | Q(business__isnull=True),
                status=RecordStatus.ACTIVE,
                visibility=Visibility.PUBLIC,
            ),
            "social_links": BusinessSocialLink.objects.filter(
                Q(business=profile) | Q(business__isnull=True),
                status=RecordStatus.ACTIVE,
                visibility=Visibility.PUBLIC,
            ).select_related("social_media", "icon__file__status"),
            "working_hours": working_hours,
            "categories": BusinessCategory.objects.filter(
                business=profile
            ).select_related("category"),
        }

    @staticmethod
    def profile_categories(business):
        """The catalog categories one business is registered under."""
        return BusinessCategory.objects.filter(business=business).select_related("category")

    @staticmethod
    def root_category(category):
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

    @staticmethod
    def public_service_mode_configurations():
        """The configurations a storefront may advertise.

        A configuration is public only while both the business selected it and
        the reference mode itself is still offered, so a mode retired by an
        administrator disappears from every card at once.
        """
        return (
            BusinessProfileServiceMode.objects.filter(
                is_active=True, service_mode__is_active=True
            )
            .select_related("service_mode")
            .order_by("service_mode_id")
        )

    @staticmethod
    def public_card_businesses():
        """Business rows ready for the public directory card.

        The public card serializes each business's service modes, so the
        prefetch is part of the card contract, not an optional tuning step.
        """
        return BusinessProfile.objects.select_related(
            "city", "light_logo__status", "dark_logo__status"
        ).prefetch_related(
            Prefetch(
                "service_modes",
                queryset=BusinessService.public_service_mode_configurations(),
                to_attr="public_service_modes",
            )
        )

    @staticmethod
    def public_service_modes(business):
        prefetched = getattr(business, "public_service_modes", None)
        if prefetched is not None:
            return prefetched
        return BusinessService.public_service_mode_configurations().filter(
            business_profile=business
        )

    @staticmethod
    def category_businesses(category, search=""):
        """Active businesses registered under a category's root."""
        root = BusinessService.root_category(category)
        queryset = BusinessService.public_card_businesses().filter(
            status_id=BusinessStatusEnum.ACTIVE.value,
            categories__category_id=root.id,
        )
        if search:
            queryset = queryset.filter(
                Q(display_name__icontains=search)
                | Q(business_name__icontains=search)
            )
        return root, queryset.distinct().order_by("display_name", "id")

    @staticmethod
    def root_category_ids(category_ids):
        """Resolve category ids to their roots, dropping duplicates.

        Registration is root-only: the vendor picker, the public browse query,
        and the storefront layout all compare against root ids. A child id can
        still reach a write through old data or the development fixtures that
        were built before the taxonomy grew parents, so resolve here instead of
        letting the row drift out of every root-level read.
        """
        from domains.catalog.models import Category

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

    @staticmethod
    @transaction.atomic
    def replace_profile_categories(business, category_ids):
        """Replace the whole registered-category set for one business.

        Only the difference is written, so a category that stays registered
        keeps its row and `created_at`.
        """
        existing_ids = set(
            BusinessCategory.objects.filter(business=business).values_list("category_id", flat=True)
        )
        new_ids = BusinessService.root_category_ids(category_ids)
        to_remove = existing_ids - new_ids
        to_add = new_ids - existing_ids

        if to_remove:
            BusinessCategory.objects.filter(business=business, category_id__in=to_remove).delete()

        if to_add:
            BusinessCategory.objects.bulk_create([
                BusinessCategory(business=business, category_id=category_id) for category_id in to_add
            ])

        return BusinessService.profile_categories(business)
