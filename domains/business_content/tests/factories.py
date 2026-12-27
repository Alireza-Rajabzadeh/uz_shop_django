from domains.business.enums import BusinessStatusEnum, BusinessSubdomainEnum
from domains.business.models import (
    BusinessProfile,
    BusinessStatus,
    BusinessSubdomain,
    BusinessSubdomainStatus,
)


def storefront_business():
    """The profile that the unauthenticated delivery routes resolve.

    `inventory.0022` seeds ``BusinessProfile`` id=1 with no vendor, and
    ``public_business_id()`` reads the lowest-pk row — so tests adopt that
    seeded profile as the storefront owner instead of creating a competing
    one. Creating a second profile here would silently make every public
    delivery test read a business that owns no content.
    """
    business = BusinessProfile.objects.first()
    if business is None:
        business = BusinessProfile.objects.create(
            business_name="Storefront",
            display_name="Storefront",
        )
    return business


def activate_subdomain(business, subdomain):
    """Give ``business`` an active storefront subdomain.

    Tenant resolution reads `X-Tenant-Subdomain` and only answers with a
    business whose subdomain is ACTIVE and whose lifecycle status is ACTIVE,
    so both reference rows are materialised here.
    """
    active = BusinessStatus.objects.get_or_create(
        id=BusinessStatusEnum.ACTIVE.value,
        defaults={"code": "active", "name": "Active", "title": "Active"},
    )[0]
    if business.status_id != active.id:
        business.status = active
        business.save()
    status = BusinessSubdomainStatus.objects.get_or_create(
        id=BusinessSubdomainEnum.ACTIVE.value,
        defaults={"code": "active", "name": "Active", "title": "Active"},
    )[0]
    existing = BusinessSubdomain.objects.filter(business=business).first()
    if existing is None:
        return BusinessSubdomain.objects.create(
            business=business,
            subdomain=subdomain,
            status=status,
        )
    # The seed already gives the storefront business a subdomain; rename it
    # rather than adding a second ACTIVE row, which the table forbids.
    existing.subdomain = subdomain
    existing.status = status
    existing.save()
    return existing
