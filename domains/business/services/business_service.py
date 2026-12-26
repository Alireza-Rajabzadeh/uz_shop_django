"""Compatibility facade for the business services.

The public read surface used to live on one class. It is kept under the same
name while the focused services — profile, category, contact, working day,
and subdomain — own the actual operations. New code should call those
services directly; this class only forwards.
"""

from domains.business.services.business_category_service import (
    BusinessCategoryService,
)
from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.business.services.business_subdomain_service import (
    BusinessSubdomainService,
)


class BusinessService:
    """The business domain's public read entry points, delegating to services."""

    @staticmethod
    def get_active_by_slug(slug: str):
        """Resolve an active business by subdomain, historical redirect, or name."""
        return BusinessSubdomainService.resolve_business(slug)

    @staticmethod
    def public_data(business=None):
        """The public storefront payload for one business, platform by default."""
        return BusinessProfileService.public_data(business=business)

    @staticmethod
    def public_service_mode_configurations():
        """The service-mode configurations a storefront may advertise."""
        return BusinessProfileService.public_service_mode_configurations()

    @staticmethod
    def public_card_businesses():
        """Active business rows ready for the public directory card."""
        return BusinessProfileService.public_card_businesses()

    @staticmethod
    def public_service_modes(business):
        """The public service modes of one business card."""
        return BusinessProfileService.public_service_modes(business)

    @staticmethod
    def profile_categories(business):
        """The catalog categories one business is registered under."""
        return BusinessCategoryService.profile_categories(business)

    @staticmethod
    def replace_profile_categories(business, category_ids):
        """Replace the whole registered-category set for one business."""
        return BusinessCategoryService.replace_profile_categories(
            business, category_ids
        )

    @staticmethod
    def root_category(category):
        """The top-level category a business registration belongs to."""
        return BusinessCategoryService.root_category(category)

    @staticmethod
    def root_category_ids(category_ids):
        """Resolve category ids to their roots, dropping duplicates."""
        return BusinessCategoryService.root_category_ids(category_ids)

    @staticmethod
    def category_businesses(category, search=""):
        """Active businesses registered under a category's root."""
        return BusinessCategoryService.category_businesses(category, search)
