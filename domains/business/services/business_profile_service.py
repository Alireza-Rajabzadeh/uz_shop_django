from django.db.models import Prefetch, Q
from django.utils.translation import gettext as _

from domains.business.enums import BusinessStatusEnum, BusinessSubdomainEnum
from domains.business.models import (
    BusinessCategory,
    BusinessPhone,
    BusinessProfile,
    BusinessProfileServiceMode,
    BusinessSocialLink,
    BusinessSubdomain,
    BusinessWorkingDay,
    RecordStatus,
    Visibility,
)


class BusinessProfileService:
    """Reads a business profile: the tenant row itself and its public payload.

    Ownership is resolved here for every caller: a vendor owns at most one
    business, and the request's resolved tenant must agree with it. Reads of
    the public views are separate from writes, which live in the focused
    services for categories, contacts, working days, and subdomains.
    """

    class TenantMismatch(Exception):
        """The vendor has no business, or it is not the resolved tenant."""

    @staticmethod
    def for_vendor(vendor, *, tenant=None):
        """The business owned by ``vendor``, or ``None`` when there is none.

        When a tenant was resolved for the request, the owned business must be
        that tenant; anything else is a mismatch rather than a missing row, so
        the caller can keep the two answers distinct.
        """
        business = BusinessProfile.objects.filter(vendor=vendor).first()
        if tenant is not None and (
            business is None or business.id != tenant.id
        ):
            raise BusinessProfileService.TenantMismatch(
                _("Business profile not found.")
            )
        return business

    @staticmethod
    def active_subdomain_prefetch():
        """Prefetch the active subdomains a public card reads for its slug."""
        return Prefetch(
            "subdomains",
            queryset=BusinessSubdomain.objects.filter(
                status_id=BusinessSubdomainEnum.ACTIVE.value
            ).select_related("status"),
            to_attr="active_subdomains",
        )

    @staticmethod
    def public_data(business=None):
        """The public storefront payload for one business, platform by default."""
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

    @classmethod
    def public_card_businesses(cls):
        """Active business rows ready for the public directory card.

        The public card serializes each business's service modes and slug, so
        both prefetches are part of the card contract, not optional tuning.
        """
        return (
            BusinessProfile.objects.filter(
                status_id=BusinessStatusEnum.ACTIVE.value
            )
            .select_related("city", "light_logo__status", "dark_logo__status")
            .prefetch_related(
                Prefetch(
                    "service_modes",
                    queryset=cls.public_service_mode_configurations(),
                    to_attr="public_service_modes",
                ),
                cls.active_subdomain_prefetch(),
            )
        )

    @classmethod
    def public_service_modes(cls, business):
        """The public service modes of one card, preferring the prefetch."""
        prefetched = getattr(business, "public_service_modes", None)
        if prefetched is not None:
            return prefetched
        return cls.public_service_mode_configurations().filter(
            business_profile=business
        )
