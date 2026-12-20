from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from domains.business.models import BusinessCategory, BusinessProfile
from domains.catalog.models import (
    Category,
    CategoryStatus,
    Product,
    ProductStatus,
    ProductVariantStatus,
    ProductVariants,
)
from domains.inventory.models import (
    Inventory,
    InventorySupply,
    InventoryUnit,
    Warehouse,
    WarehouseStatus,
)
from domains.location.models import City, Country, State
from domains.marketplace.models import BusinessOffer, OfferPriceHistory
from domains.vendor.enums.VendorStatusEnum import VendorStatusEnum
from domains.vendor.models import Vendor, VendorStatus
from domains.vendor.views.inventory import (
    VendorInventoryOverviewView,
    VendorVariantPricingHistoryView,
    VendorVariantPricingView,
)
from domains.vendor.views.products import VendorProductVariantDetailView


class VendorInventoryPricingTests(TestCase):
    """Regression coverage for vendor inventory write/read defects.

    The overview endpoint used InventoryPricingService.calculate_discounted_price,
    which does not exist, so listing inventory raised AttributeError (HTTP 500).
    The catalog variant write serializer omitted min_stock, so the threshold the
    vendor panel submits was silently dropped instead of persisted.

    The class also covers the pricing-configuration split: saving a cost
    strategy must work without a marketplace offer, and calculating a price
    must work without any saved configuration at all.
    """

    def setUp(self):
        self.factory = APIRequestFactory()

        self.vendor_status = VendorStatus.objects.create(
            id=VendorStatusEnum.ACTIVE.value, name="active", title="Active"
        )
        self.vendor = Vendor.objects.create_user(
            phone="09123334455",
            password="pass1234",
            first_name="Inventory",
            last_name="Vendor",
            national_id="1122334455",
            status=self.vendor_status,
        )

        # Exactly one default warehouse, as required by get_default_warehouse().
        # Warehouse defaults are unique per business, so the business must exist
        # before the warehouse does.
        category_status = CategoryStatus.objects.create(name="active")
        self.category = Category.objects.create(name="Overview Phones", status=category_status)
        self.business = BusinessProfile.objects.create(
            id=9999,
            vendor=self.vendor,
            business_name="Overview Business",
            display_name="Overview Business",
        )
        BusinessCategory.objects.create(business=self.business, category=self.category)

        country = Country.objects.create(name="Overview Country", code="OC", phone_code="+1")
        state = State.objects.create(name="Overview State", country=country)
        city = City.objects.create(name="Overview City", state=state)
        self.warehouse_status = WarehouseStatus.objects.create(name="available-for-tests")
        self.warehouse = Warehouse.objects.create(
            code="WH-OVERVIEW",
            name="Overview Warehouse",
            business=self.business,
            city=city,
            address="Test address",
            lat="0",
            lng="0",
            is_default=True,
            status=self.warehouse_status,
        )

        product_status = ProductStatus.objects.create(name="active")
        self.product = Product.objects.create(name="Overview Product", status=product_status)
        self.product.categories.add(self.category)
        self.variant_status = ProductVariantStatus.objects.create(name="active")
        self.variant = ProductVariants.objects.create(
            product=self.product,
            status=self.variant_status,
            sku="OVW-SKU-1",
            combination_key="BLK-128",
        )

    def _stock(self, *, variant=None, quantity=10, sellable=10, reserved=0):
        """An Inventory row, which is what puts a variant in a scope's list."""
        return Inventory.objects.create(
            business=self.business,
            warehouse=self.warehouse,
            variant=variant or self.variant,
            inventory_type_id=1,
            quantity=quantity,
            sellable=sellable,
            reserved=reserved,
            min_stock=0,
        )

    def test_inventory_overview_reports_discounted_price(self):
        """GET /vendor/overview must price the row instead of raising."""
        self._stock()
        BusinessOffer.objects.create(
            business=self.business,
            variant=self.variant,
            price=Decimal("100.00"),
            discount_type="fixed",
            discount_value=Decimal("10.00"),
        )

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        rows = response.data["data"]["results"]
        self.assertEqual(len(rows), 1)

        row = rows[0]
        self.assertEqual(row["price"], "100.00")
        self.assertIsNotNone(row["discounted_price"])
        self.assertEqual(Decimal(row["discounted_price"]), Decimal("90.00"))

    def test_inventory_overview_survives_variant_without_offer(self):
        """No offer means no discount, not an exception."""
        self._stock()

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        row = response.data["data"]["results"][0]
        self.assertIsNone(row["price"])
        self.assertIsNone(row["discounted_price"])

    @override_settings(
        STORAGES={
            "default": {
                "BACKEND": "django.core.files.storage.InMemoryStorage",
                "OPTIONS": {"base_url": "/test-media/"},
            },
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
            },
        },
        FILE_STORAGE_ALIASES=["default"],
    )
    def test_inventory_overview_includes_product_image(self):
        """GET /vendor/inventory/overview returns the product's primary image URL."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        from domains.catalog.models import ProductFile
        from domains.files.services.file_service import FileService

        self._stock()
        file_service = FileService()
        uploaded = file_service.upload(
            SimpleUploadedFile("thumb.jpg", b"image-data", content_type="image/jpeg"),
        )
        ProductFile.objects.create(
            product=self.product,
            file=uploaded,
            role="gallery",
            is_primary=True,
        )

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        row = response.data["data"]["results"][0]
        self.assertIsNotNone(row["image"])
        self.assertTrue(row["image"].startswith("/test-media/"))

    def test_inventory_overview_lists_only_stocked_variants(self):
        """A variant with no Inventory row stays out of the list.

        The overview is the business's inventory records, not the catalog: a
        variant enters it only once it has been stocked. A second variant in the
        same business category proves the row is filtered by records, not by the
        category scope alone.
        """
        self._stock()
        unstocked = ProductVariants.objects.create(
            product=self.product,
            status=self.variant_status,
            sku="OVW-SKU-2",
            combination_key="WHT-128",
        )

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [row["id"] for row in response.data["data"]["results"]],
            [self.variant.id],
        )
        self.assertNotEqual(unstocked.id, self.variant.id)

    def test_inventory_overview_ignores_unowned_default_warehouse(self):
        """Defaults are unique per business, so an unrelated default must not
        make the lookup ambiguous and fail the whole listing."""
        self._stock()
        other_business = BusinessProfile.objects.create(
            business_name="Other Overview Business",
            display_name="Other Overview Business",
        )
        Warehouse.objects.create(
            code="WH-ORPHAN",
            name="Unowned Warehouse",
            business=other_business,
            city=self.warehouse.city,
            address="Orphan address",
            lat="0",
            lng="0",
            is_default=True,
            status=self.warehouse_status,
        )

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["data"]["results"]), 1)

    def test_inventory_overview_tolerates_missing_default_warehouse(self):
        """A business with no warehouse reads as empty, not as a 400.

        The list is records-only, so a business that has not been stocked has no
        rows; the default warehouse a row reports is informational, so its
        absence must not fail the read.
        """
        self.warehouse.delete()

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["results"], [])

    def _variant(self, sku, product=None):
        return ProductVariants.objects.create(
            product=product or self.product,
            status=self.variant_status,
            sku=sku,
            combination_key=f"KEY-{sku}",
        )

    def _overview(self, **params):
        request = self.factory.get("/vendor/inventory/overview", params)
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["data"]

    def test_inventory_overview_filters_by_product_name(self):
        self._stock()
        other_product = Product.objects.create(
            name="Second Overview Product", status=self.product.status
        )
        other_product.categories.add(self.category)
        other = self._variant("OVW-SKU-2", product=other_product)
        self._stock(variant=other)

        data = self._overview(product_name="second overview")

        self.assertEqual([row["id"] for row in data["results"]], [other.id])

    def test_inventory_overview_filters_by_sku(self):
        self._stock()

        data = self._overview(sku="skU-1")

        self.assertEqual([row["id"] for row in data["results"]], [self.variant.id])

    def test_inventory_overview_filters_by_stock_state(self):
        in_stock = self.variant
        self._stock()
        low = self._variant("OVW-SKU-LOW")
        self._stock(variant=low, quantity=3, sellable=3)
        out = self._variant("OVW-SKU-OUT")
        self._stock(variant=out, quantity=0, sellable=0)

        self.assertEqual(
            [row["id"] for row in self._overview(stock_state="in_stock")["results"]],
            [in_stock.id],
        )
        self.assertEqual(
            [row["id"] for row in self._overview(stock_state="low_stock")["results"]],
            [low.id],
        )
        self.assertEqual(
            [row["id"] for row in self._overview(stock_state="out_of_stock")["results"]],
            [out.id],
        )

    def test_inventory_overview_filters_by_availability(self):
        self._stock()
        unavailable = self._variant("OVW-SKU-RESERVED")
        self._stock(
            variant=unavailable, quantity=10, sellable=10, reserved=10
        )

        self.assertEqual(
            [row["id"] for row in self._overview(availability="available")["results"]],
            [self.variant.id],
        )
        self.assertEqual(
            [row["id"] for row in self._overview(availability="unavailable")["results"]],
            [unavailable.id],
        )

    def test_inventory_overview_filters_by_reservation(self):
        self._stock()
        reserved = self._variant("OVW-SKU-RESERVED")
        self._stock(variant=reserved, quantity=10, sellable=10, reserved=4)

        self.assertEqual(
            [row["id"] for row in self._overview(has_reserved="true")["results"]],
            [reserved.id],
        )
        self.assertEqual(
            [row["id"] for row in self._overview(has_reserved="false")["results"]],
            [self.variant.id],
        )

    def test_inventory_overview_filters_by_strategy(self):
        self._stock()
        serialized = self._variant("OVW-SKU-SERIALIZED")
        serialized_inventory = self._stock(variant=serialized)
        serialized_inventory.inventory_type_id = 2
        serialized_inventory.save(update_fields=["inventory_type"])
        InventoryUnit.objects.create(
            inventory=serialized_inventory,
            state="in_stock",
        )

        self.assertEqual(
            [row["id"] for row in self._overview(strategy="normal")["results"]],
            [self.variant.id],
        )
        self.assertEqual(
            [row["id"] for row in self._overview(strategy="serialized")["results"]],
            [serialized.id],
        )

    def test_inventory_overview_query_count_is_constant_as_rows_grow(self):
        self._stock()
        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        with CaptureQueriesContext(connection) as single_query:
            response = VendorInventoryOverviewView.as_view()(request)
        self.assertEqual(response.status_code, 200, response.data)

        for index in range(5):
            variant = self._variant(f"OVW-SKU-GROW-{index}")
            self._stock(variant=variant)

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        with CaptureQueriesContext(connection) as many_queries:
            response = VendorInventoryOverviewView.as_view()(request)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["count"], 6)
        self.assertEqual(len(many_queries), len(single_query))
        self.assertLessEqual(len(many_queries), 20)

    def test_inventory_overview_summary_counts_the_filtered_set(self):
        self._stock()
        out = self._variant("OVW-SKU-OUT")
        self._stock(variant=out, quantity=0, sellable=0)

        data = self._overview(stock_state="out_of_stock")

        self.assertEqual(data["count"], 1)
        self.assertEqual(data["summary"]["total_stock"], 0)
        self.assertEqual(data["summary"]["out_of_stock"], 1)
        self.assertEqual(data["summary"]["low_stock"], 0)

    def test_inventory_overview_includes_child_category_products(self):
        child = Category.objects.create(
            name="Overview Child Phones",
            parent=self.category,
            status=self.category.status,
        )
        child_product = Product.objects.create(
            name="Overview Child Product", status=self.product.status
        )
        child_product.categories.add(child)
        child_variant = self._variant("OVW-SKU-CHILD", product=child_product)
        self._stock(variant=child_variant)

        data = self._overview()

        self.assertIn(child_variant.id, [row["id"] for row in data["results"]])

    def test_inventory_overview_paginates_and_summarizes_whole_set(self):
        """The overview pages rows while summary totals span every page."""
        self._stock()
        second = ProductVariants.objects.create(
            product=self.product,
            status=self.variant_status,
            sku="OVW-SKU-2",
            combination_key="WHT-128",
        )
        self._stock(variant=second)

        first_request = self.factory.get(
            "/vendor/inventory/overview", {"page": 1, "page_size": 1}
        )
        force_authenticate(first_request, user=self.vendor)
        first = VendorInventoryOverviewView.as_view()(first_request).data["data"]

        second_request = self.factory.get(
            "/vendor/inventory/overview", {"page": 2, "page_size": 1}
        )
        force_authenticate(second_request, user=self.vendor)
        second_page = VendorInventoryOverviewView.as_view()(second_request).data["data"]

        self.assertEqual(first["count"], 2)
        self.assertEqual(len(first["results"]), 1)
        self.assertIsNotNone(first["next"])
        self.assertIsNone(first["previous"])

        self.assertEqual(len(second_page["results"]), 1)
        self.assertIsNone(second_page["next"])
        self.assertIsNotNone(second_page["previous"])

        # Totals describe the filtered set, not the current page.
        self.assertEqual(first["summary"]["total_stock"], 20)
        self.assertEqual(first["summary"]["out_of_stock"], 0)
        self.assertEqual(second_page["summary"], first["summary"])

    def test_inventory_overview_reports_storefront_gates(self):
        """Each row names the product, variant, and offer states the storefront
        checks, and why the row is hidden when one of them is not satisfied."""
        self._stock()

        row = self._overview()["results"][0]

        self.assertEqual(row["product_status"], "active")
        self.assertEqual(row["variant_status"], "active")
        self.assertEqual(row["offer_status"], "none")
        self.assertFalse(row["storefront_visible"])
        self.assertEqual(row["storefront_blockers"], ["offer_missing"])

    def test_inventory_overview_marks_listed_variant_visible(self):
        self._stock()
        BusinessOffer.objects.create(
            business=self.business,
            variant=self.variant,
            price=Decimal("100.00"),
        )

        row = self._overview()["results"][0]

        self.assertEqual(row["offer_status"], "active")
        self.assertTrue(row["storefront_visible"])
        self.assertEqual(row["storefront_blockers"], [])

    def test_inventory_overview_explains_every_blocker(self):
        self._stock()
        BusinessOffer.objects.create(
            business=self.business,
            variant=self.variant,
            price=Decimal("100.00"),
            is_active=False,
        )
        pending, _ = ProductStatus.objects.get_or_create(name="pending")
        self.product.status = pending
        self.product.save(update_fields=["status"])
        inactive, _ = ProductVariantStatus.objects.get_or_create(name="inactive")
        self.variant.status = inactive
        self.variant.save(update_fields=["status"])

        row = self._overview()["results"][0]

        self.assertEqual(row["product_status"], "pending")
        self.assertEqual(row["variant_status"], "inactive")
        self.assertEqual(row["offer_status"], "inactive")
        self.assertFalse(row["storefront_visible"])
        self.assertEqual(
            row["storefront_blockers"],
            ["product_not_active", "variant_not_active", "offer_inactive"],
        )

    def test_variant_patch_persists_min_stock(self):
        """PATCH /vendor/variants/:id stores the submitted min_stock threshold."""
        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}",
            {
                "inventory": {
                    "quantity": 10,
                    "sellable": 8,
                    "min_stock": 5,
                }
            },
            format="json",
        )
        force_authenticate(request, user=self.vendor)
        response = VendorProductVariantDetailView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)

        stock = Inventory.objects.get(variant=self.variant, warehouse=self.warehouse)
        self.assertEqual(stock.quantity, 10)
        self.assertEqual(stock.sellable, 8)
        self.assertEqual(stock.min_stock, 5)

    def test_variant_patch_without_min_stock_keeps_existing_threshold(self):
        """An omitted min_stock keeps the stored value instead of resetting to 0."""
        Inventory.objects.create(
            business=self.business,
            warehouse=self.warehouse,
            variant=self.variant,
            inventory_type_id=1,
            quantity=4,
            sellable=4,
            reserved=0,
            min_stock=7,
        )

        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}",
            {"inventory": {"quantity": 4, "sellable": 3}},
            format="json",
        )
        force_authenticate(request, user=self.vendor)
        response = VendorProductVariantDetailView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)
        stock = Inventory.objects.get(variant=self.variant, warehouse=self.warehouse)
        self.assertEqual(stock.sellable, 3)
        self.assertEqual(stock.min_stock, 7)

    # ─────────────────── pricing configuration vs. offers ───────────────────

    def _supply(self, *, unit_buy_price="100.00", quantity=10):
        """A fully received supply batch so cost calculation has input."""
        supplied_at = timezone.now() - timedelta(hours=1)
        return InventorySupply.objects.create(
            business=self.business,
            warehouse=self.warehouse,
            variant=self.variant,
            quantity=quantity,
            remaining_quantity=quantity,
            unit_buy_price=Decimal(unit_buy_price),
            supplied_at=supplied_at,
            received_at=supplied_at,
        )

    def _patch_pricing(self, payload):
        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}/pricing", payload, format="json"
        )
        force_authenticate(request, user=self.vendor)
        return VendorVariantPricingView.as_view()(
            request, variant_id=self.variant.id
        )

    def _get_pricing(self, query=None):
        request = self.factory.get(
            f"/vendor/variants/{self.variant.id}/pricing", query or {}
        )
        force_authenticate(request, user=self.vendor)
        return VendorVariantPricingView.as_view()(
            request, variant_id=self.variant.id
        )

    def test_saving_strategy_without_offer_creates_inactive_draft(self):
        """Saving strategy must not demand a marketplace offer first."""
        response = self._patch_pricing({
            "cost_strategy": "weighted_average",
            "expected_profit_percentage": "25",
        })

        self.assertEqual(response.status_code, 200, response.data)
        offer = BusinessOffer.objects.get(variant=self.variant)
        self.assertEqual(offer.business, self.business)
        # Creating config must never publish the variant.
        self.assertFalse(offer.is_active)
        self.assertEqual(str(offer.price), "0.00")
        self.assertEqual(offer.cost_strategy.code, "weighted_average")
        self.assertEqual(offer.expected_profit_percentage, Decimal("25.00"))

        data = response.data["data"]
        self.assertEqual(data["cost_strategy"], "weighted_average")
        self.assertEqual(data["expected_profit_percentage"], "25.00")

    def test_saving_strategy_twice_updates_the_same_draft(self):
        """The draft is a normal config row: repeated saves must not fork it."""
        first = self._patch_pricing({
            "cost_strategy": "fifo_next",
            "expected_profit_percentage": "10",
        })
        self.assertEqual(first.status_code, 200, first.data)

        second = self._patch_pricing({"expected_profit_percentage": "20"})
        self.assertEqual(second.status_code, 200, second.data)

        offers = BusinessOffer.objects.filter(variant=self.variant)
        self.assertEqual(offers.count(), 1)
        offer = offers.get()
        self.assertEqual(offer.cost_strategy.code, "fifo_next")
        self.assertEqual(offer.expected_profit_percentage, Decimal("20.00"))
        self.assertFalse(offer.is_active)

    def test_pricing_overview_derives_costs_from_supplies_without_config(self):
        """Cost cards are supply-derived, so they render with no offer."""
        self._supply(unit_buy_price="100.00", quantity=10)

        response = self._get_pricing()

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertIsNone(data["cost_strategy"])
        self.assertIsNone(data["cost_basis"])
        self.assertIsNone(data["suggested_price"])
        self.assertEqual(data["latest_cost"], "100.00")
        self.assertEqual(data["weighted_average_cost"], "100.00")
        self.assertEqual(data["fifo_next_cost"], "100.00")
        self.assertEqual(data["total_remaining_supply_quantity"], 10)
        # A read must never create an offer.
        self.assertFalse(BusinessOffer.objects.filter(variant=self.variant).exists())

    def test_pricing_overview_calculates_with_unsaved_strategy(self):
        """Query params are unsaved overrides for the calculate action."""
        self._supply(unit_buy_price="100.00", quantity=10)

        response = self._get_pricing({
            "cost_strategy": "latest",
            "expected_profit_percentage": "25",
        })

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual(data["cost_strategy"], "latest")
        self.assertEqual(data["cost_basis"], "100.00")
        self.assertEqual(data["suggested_price"], "125.00")
        self.assertFalse(BusinessOffer.objects.filter(variant=self.variant).exists())

    def test_pricing_overview_rejects_unknown_strategy(self):
        response = self._get_pricing({"cost_strategy": "not-a-strategy"})

        self.assertEqual(response.status_code, 400)

    def test_pricing_overview_ignores_injected_business_id(self):
        """The panel appends business_id to every query; the read must accept it."""
        response = self._get_pricing({"business_id": self.business.id})

        self.assertEqual(response.status_code, 200, response.data)

    def test_pricing_patch_ignores_injected_business_id(self):
        """The panel appends business_id to JSON bodies too; the write must accept it."""
        response = self._patch_pricing({
            "expected_profit_percentage": "25",
            "business_id": self.business.id,
        })

        self.assertEqual(response.status_code, 200, response.data)
        offer = BusinessOffer.objects.get(variant=self.variant)
        self.assertEqual(offer.expected_profit_percentage, Decimal("25.00"))

    def test_variant_patch_price_creates_draft_offer_and_stores_strategy(self):
        """Applying a price persists price + strategy together, still unlisted."""
        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}",
            {
                "price": "150.00",
                "cost_strategy": "fifo_next",
                "expected_profit_percentage": "20",
            },
            format="json",
        )
        force_authenticate(request, user=self.vendor)
        response = VendorProductVariantDetailView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)
        offer = BusinessOffer.objects.get(business=self.business, variant=self.variant)
        self.assertEqual(str(offer.price), "150.00")
        self.assertEqual(offer.cost_strategy.code, "fifo_next")
        self.assertEqual(offer.expected_profit_percentage, Decimal("20.00"))
        # Pricing the variant is not a listing decision.
        self.assertFalse(offer.is_active)

        detail_request = self.factory.get(f"/vendor/variants/{self.variant.id}")
        force_authenticate(detail_request, user=self.vendor)
        detail = VendorProductVariantDetailView.as_view()(
            detail_request, variant_id=self.variant.id
        )
        self.assertEqual(
            detail.data["data"]["marketplace_offer_status"], "inactive"
        )

    def test_variant_patch_updates_the_draft_created_by_a_strategy_save(self):
        """Price + strategy must land on the existing draft, not a second row."""
        created = self._patch_pricing({
            "cost_strategy": "latest",
            "expected_profit_percentage": "10",
        })
        self.assertEqual(created.status_code, 200, created.data)

        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}",
            {"price": "250.00", "expected_profit_percentage": "15"},
            format="json",
        )
        force_authenticate(request, user=self.vendor)
        response = VendorProductVariantDetailView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)
        offers = BusinessOffer.objects.filter(variant=self.variant)
        self.assertEqual(offers.count(), 1)
        offer = offers.get()
        self.assertEqual(str(offer.price), "250.00")
        self.assertEqual(offer.cost_strategy.code, "latest")
        self.assertEqual(offer.expected_profit_percentage, Decimal("15.00"))
        self.assertFalse(offer.is_active)

    def test_blank_strategy_fields_leave_the_stored_config_alone(self):
        """The NOT NULL config columns must not be cleared by a blank value."""
        self._patch_pricing({
            "cost_strategy": "fifo_next",
            "expected_profit_percentage": "10",
        })

        request = self.factory.patch(
            f"/vendor/variants/{self.variant.id}",
            {"price": "300.00", "cost_strategy": "", "expected_profit_percentage": ""},
            format="json",
        )
        force_authenticate(request, user=self.vendor)
        response = VendorProductVariantDetailView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)
        offer = BusinessOffer.objects.get(variant=self.variant)
        self.assertEqual(str(offer.price), "300.00")
        self.assertEqual(offer.cost_strategy.code, "fifo_next")
        self.assertEqual(offer.expected_profit_percentage, Decimal("10.00"))

    def test_inventory_overview_includes_variant_selections_and_title(self):
        """GET /vendor/inventory/overview returns selections and variant title."""
        from domains.catalog.models import (
            ProductVariantSelection,
            VariantAttribute,
            VariantOption,
        )

        attr = VariantAttribute.objects.create(name="Color", fa_name="رنگ")
        opt = VariantOption.objects.create(
            attribute=attr,
            name="Red",
            fa_name="قرمز",
            info="#FF0000",
            sku_code="RD",
        )
        ProductVariantSelection.objects.create(
            variant=self.variant,
            attribute=attr,
            option=opt,
        )
        self._stock()

        request = self.factory.get("/vendor/inventory/overview")
        force_authenticate(request, user=self.vendor)
        response = VendorInventoryOverviewView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        row = response.data["data"]["results"][0]
        self.assertEqual(row["title"], "قرمز")
        self.assertEqual(row["variant_title"], "قرمز")
        self.assertEqual(len(row["selections"]), 1)
        self.assertEqual(row["selections"][0]["attribute_name"], "رنگ")
        self.assertEqual(row["selections"][0]["option_name"], "قرمز")
        self.assertEqual(row["selections"][0]["info"], "#FF0000")

    def test_pricing_history_filters_by_date_range(self):
        """The history endpoint only returns rows inside the requested window."""
        offer = BusinessOffer.objects.create(
            business=self.business,
            variant=self.variant,
            price=Decimal("500.00"),
        )
        now = timezone.now()
        rows = []
        for days_ago, price in ((40, "100.00"), (10, "200.00"), (1, "300.00")):
            row = OfferPriceHistory.objects.create(
                offer=offer,
                business=self.business,
                variant=self.variant,
                old_price=Decimal("0.00"),
                new_price=Decimal(price),
            )
            OfferPriceHistory.objects.filter(pk=row.pk).update(
                created_at=now - timedelta(days=days_ago)
            )
            rows.append(row)

        start_date = (now - timedelta(days=30)).date().isoformat()
        end_date = now.date().isoformat()
        request = self.factory.get(
            f"/vendor/variants/{self.variant.id}/pricing/history"
            f"?start_date={start_date}&end_date={end_date}"
        )
        force_authenticate(request, user=self.vendor)
        response = VendorVariantPricingHistoryView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 200, response.data)
        returned_ids = {item["id"] for item in response.data["data"]}
        self.assertEqual(returned_ids, {rows[1].id, rows[2].id})

    def test_pricing_history_rejects_reversed_date_range(self):
        offer = BusinessOffer.objects.create(
            business=self.business,
            variant=self.variant,
            price=Decimal("500.00"),
        )
        request = self.factory.get(
            f"/vendor/variants/{self.variant.id}/pricing/history"
            "?start_date=2026-12-20&end_date=2026-12-01"
        )
        force_authenticate(request, user=self.vendor)
        response = VendorVariantPricingHistoryView.as_view()(
            request, variant_id=self.variant.id
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("end_date", response.data["errors"])
