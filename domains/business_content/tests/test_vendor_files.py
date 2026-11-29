from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from core.management.seeders.configs.packages import PackagesSeeder
from domains.business.models import BusinessProfile
from domains.files.models import File
from domains.packages.models import Package
from domains.vendor.enums.VendorStatusEnum import VendorStatusEnum
from domains.vendor.models import Vendor, VendorStatus


TEST_STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.InMemoryStorage",
        "OPTIONS": {"base_url": "/test-media/"},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


@override_settings(STORAGES=TEST_STORAGES, FILE_STORAGE_ALIASES=["default"])
class BusinessContentFileUploadTests(APITestCase):
    ENDPOINT = "/api/business-content/vendor/files/upload"

    def setUp(self):
        PackagesSeeder().run()
        free_pkg = Package.objects.get(code="free")
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        self.vendor = Vendor.objects.create_user(
            phone="09129990001",
            password="pass1234",
            first_name="Banner",
            last_name="Vendor",
            national_id="9990001111",
            status=vendor_status,
        )
        self.other_vendor = Vendor.objects.create_user(
            phone="09129990002",
            password="pass1234",
            first_name="Other",
            last_name="Vendor",
            national_id="9990002222",
            status=vendor_status,
        )
        # Put caller on `free` tier (without `shop.products`) to verify content
        # uploads are independent of product-specific permissions.
        self.business = BusinessProfile.objects.create(
            id=9981,
            vendor=self.vendor,
            package=free_pkg,
            business_name="Banner Shop",
            display_name="Banner Shop",
        )
        self.other_business = BusinessProfile.objects.create(
            id=9982,
            vendor=self.other_vendor,
            package=free_pkg,
            business_name="Other Banner Shop",
            display_name="Other Banner Shop",
        )

    def test_vendor_can_upload_banner_without_product_permissions(self):
        self.client.force_authenticate(self.vendor)
        response = self.client.post(
            self.ENDPOINT,
            {
                "file": SimpleUploadedFile(
                    "banner.png", b"png-bytes", content_type="image/png"
                ),
                "business_id": str(self.other_business.id),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201, response.data)
        file_id = response.data["data"]["id"]
        file_obj = File.objects.get(pk=file_id)

        self.assertEqual(file_obj.creator, self.vendor)
        self.assertEqual(file_obj.creator_model, "vendor.vendor")
        self.assertEqual(file_obj.creator_id, self.vendor.pk)
        self.assertTrue(
            file_obj.object_key.startswith(f"businesses/{self.business.id}/banner/")
        )
        self.assertFalse(
            file_obj.object_key.startswith(f"businesses/{self.other_business.id}/")
        )
        self.assertEqual(
            response.data["data"]["url"], f"/test-media/{file_obj.object_key}"
        )

    def test_unauthenticated_user_cannot_upload(self):
        response = self.client.post(
            self.ENDPOINT,
            {
                "file": SimpleUploadedFile(
                    "banner.png", b"png-bytes", content_type="image/png"
                ),
            },
            format="multipart",
        )
        self.assertIn(response.status_code, (401, 403))

    def test_vendor_without_business_receives_404(self):
        vendor_without_business = Vendor.objects.create_user(
            phone="09129990003",
            password="pass1234",
            first_name="Orphan",
            last_name="Vendor",
            national_id="9990003333",
            status=self.vendor.status,
        )
        self.client.force_authenticate(vendor_without_business)
        response = self.client.post(
            self.ENDPOINT,
            {
                "file": SimpleUploadedFile(
                    "banner.png", b"png-bytes", content_type="image/png"
                ),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 404)
