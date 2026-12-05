from rest_framework.test import APITestCase

from core.management.seeders.configs.packages import PackagesSeeder
from domains.business.models import BusinessCategory, BusinessProfile
from domains.catalog.models import Category, CategoryStatus, Product, ProductStatus
from domains.packages.models import Package
from domains.vendor.enums.VendorStatusEnum import VendorStatusEnum
from domains.vendor.models import Vendor, VendorStatus


class VendorProductListTests(APITestCase):
    endpoint = "/api/vendor/products"

    def setUp(self):
        PackagesSeeder().run()
        self.package = Package.objects.get(code="free")
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        self.vendor = Vendor.objects.create_user(
            phone="09125550001",
            password="pass1234",
            first_name="List",
            last_name="Vendor",
            national_id="5550001111",
            status=vendor_status,
        )
        category_status, _ = CategoryStatus.objects.get_or_create(name="active")
        product_status, _ = ProductStatus.objects.get_or_create(name="active")
        self.product_status = product_status
        self.category, _ = Category.objects.get_or_create(
            name="List Phones", defaults={"status": category_status}
        )
        self.other_category, _ = Category.objects.get_or_create(
            name="List Kitchen", defaults={"status": category_status}
        )
        self.business = BusinessProfile.objects.create(
            vendor=self.vendor,
            package=self.package,
            business_name="List Shop",
            display_name="List Shop",
        )
        BusinessCategory.objects.create(
            business=self.business, category=self.category
        )
        self.client.force_authenticate(self.vendor)

    def make_product(self, name, category=None):
        product = Product.objects.create(name=name, status=self.product_status)
        product.categories.add(category or self.category)
        return product

    def test_ids_filter_returns_only_requested_products(self):
        first = self.make_product("List First Phone")
        second = self.make_product("List Second Phone")
        self.make_product("List Third Phone")

        response = self.client.get(
            self.endpoint, {"ids": [first.id, second.id]}
        )

        self.assertEqual(response.status_code, 200, response.data)
        ids = {row["id"] for row in response.data["data"]["results"]}
        self.assertEqual(ids, {first.id, second.id})

    def test_ids_filter_stays_within_the_vendors_categories(self):
        in_scope = self.make_product("List Scoped Phone")
        out_of_scope = self.make_product(
            "List Out Of Scope", category=self.other_category
        )

        response = self.client.get(
            self.endpoint, {"ids": [in_scope.id, out_of_scope.id]}
        )

        self.assertEqual(response.status_code, 200, response.data)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertEqual(ids, [in_scope.id])

    def test_ids_filter_ignores_non_numeric_values(self):
        product = self.make_product("List Parsed Phone")

        response = self.client.get(
            self.endpoint, {"ids": ["not-an-id", product.id]}
        )

        self.assertEqual(response.status_code, 200, response.data)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertEqual(ids, [product.id])

    def make_child_category(self, name):
        return Category.objects.create(
            name=name,
            parent=self.category,
            status=self.category.status,
        )

    def test_child_category_products_are_in_scope(self):
        child = self.make_child_category("List Child Phones")
        product = self.make_product("List Child Product", category=child)

        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 200, response.data)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertIn(product.id, ids)

    def test_parent_category_filter_includes_descendant_products(self):
        child = self.make_child_category("List Child Phones")
        product = self.make_product("List Child Product", category=child)

        response = self.client.get(
            self.endpoint, {"category_id": self.category.id}
        )

        self.assertEqual(response.status_code, 200, response.data)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertEqual(ids, [product.id])

    def test_child_category_filter_narrows_to_that_child(self):
        first_child = self.make_child_category("List Child A")
        second_child = self.make_child_category("List Child B")
        first = self.make_product("List Child A Product", category=first_child)
        self.make_product("List Child B Product", category=second_child)

        response = self.client.get(
            self.endpoint, {"category_id": first_child.id}
        )

        self.assertEqual(response.status_code, 200, response.data)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertEqual(ids, [first.id])

    def test_filter_options_include_descendants_with_paths(self):
        child = self.make_child_category("List Child Phones")

        response = self.client.get("/api/vendor/product-filter-options")

        self.assertEqual(response.status_code, 200, response.data)
        categories = {
            row["id"]: row
            for row in response.data["data"]["categories"]
        }
        self.assertIn(self.category.id, categories)
        self.assertIn(child.id, categories)
        self.assertEqual(
            categories[child.id]["path"],
            f"{self.category.name} / {child.name}",
        )
