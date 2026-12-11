"""The profile tab's one-read business overview.

The tab summarises the profile, contact rows, schedule, and the configuration a
customer can actually pick. Four things have to hold: one request answers every
group, only the caller's rows are included, a seller with no profile gets a
create-form cue rather than an error, and the storefront block names the current
subdomain.
"""

from domains.business.models import (
    BusinessPhone,
    BusinessSocialLink,
    BusinessWorkingDay,
)
from domains.business.services.business_subdomain_service import (
    BusinessSubdomainService,
)
from domains.vendor.models import Vendor, VendorStatus

from .test_vendor_orders import VendorOrderApiFixture

OVERVIEW = "/api/vendor/business/overview"


class VendorBusinessOverviewTests(VendorOrderApiFixture):
    def overview(self):
        response = self.client.get(OVERVIEW)
        self.assertEqual(response.status_code, 200)
        return response.data["data"]

    def test_the_overview_needs_a_seller(self):
        self.as_anonymous()

        response = self.client.get(OVERVIEW)

        self.assertIn(response.status_code, (401, 403))

    def test_one_read_carries_every_section(self):
        phone = BusinessPhone.objects.create(
            business=self.business,
            key="office",
            title="Office",
            number="02100000000",
        )
        link = BusinessSocialLink.objects.create(
            business=self.business,
            key="telegram",
            title="Telegram",
            url="https://t.me/example",
        )
        BusinessWorkingDay.objects.create(
            vendor=self.vendor,
            weekday=0,
            is_open=True,
            opens_at="08:00",
            closes_at="16:00",
        )
        BusinessSubdomainService.ensure_initial_subdomain(self.business)

        data = self.overview()

        self.assertEqual(
            sorted(data),
            [
                "categories",
                "charges",
                "phones",
                "profile",
                "service_modes",
                "shipments",
                "social_links",
                "subdomain",
                "working_days",
            ],
        )
        self.assertEqual(data["profile"]["id"], self.business.id)
        self.assertEqual([row["id"] for row in data["phones"]], [phone.id])
        self.assertEqual([row["id"] for row in data["social_links"]], [link.id])
        self.assertEqual([row["weekday"] for row in data["working_days"]], [0])
        active = BusinessSubdomainService.get_active_subdomain(self.business)
        self.assertEqual(data["subdomain"]["current_subdomain"], active.subdomain)
        self.assertEqual(data["subdomain"]["status"], "active")

    def test_another_sellers_contact_rows_are_absent(self):
        mine = BusinessPhone.objects.create(
            business=self.business,
            key="mine",
            title="Mine",
            number="02100000001",
        )
        BusinessPhone.objects.create(
            business=self.other_business,
            key="theirs",
            title="Theirs",
            number="02100000002",
        )
        my_link = BusinessSocialLink.objects.create(
            business=self.business,
            key="mine",
            title="Mine",
            url="https://example.com/mine",
        )
        BusinessSocialLink.objects.create(
            business=self.other_business,
            key="theirs",
            title="Theirs",
            url="https://example.com/theirs",
        )

        data = self.overview()

        self.assertEqual([row["id"] for row in data["phones"]], [mine.id])
        self.assertEqual([row["id"] for row in data["social_links"]], [my_link.id])

    def test_no_business_answers_none_instead_of_failing(self):
        homeless = Vendor.objects.create(
            phone="+9990000098",
            first_name="No",
            last_name="Business",
            national_id="0000000098",
            vendor_code="VEN-OVR-001",
            status=VendorStatus.objects.get(name="active"),
        )
        self.as_vendor(homeless)

        response = self.client.get(OVERVIEW)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["data"])
