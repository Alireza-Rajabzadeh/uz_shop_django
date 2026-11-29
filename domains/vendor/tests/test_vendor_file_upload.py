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
class VendorProductFileUploadTests(APITestCase):
    def setUp(self):
        PackagesSeeder().run()
        pro = Package.objects.get(code="pro")
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        self.vendor = Vendor.objects.create_user(
            phone="09128880001",
            password="pass1234",
            first_name="Product",
            last_name="Uploader",
            national_id="8880001111",
            status=vendor_status,
        )
        self.other_vendor = Vendor.objects.create_user(
            phone="09128880002",
            password="pass1234",
            first_name="Other",
            last_name="Uploader",
            national_id="8880002222",
            status=vendor_status,
        )
        self.business = BusinessProfile.objects.create(
            id=9971,
            vendor=self.vendor,
            package=pro,
            business_name="Uploader Shop",
            display_name="Uploader Shop",
        )
        self.other_business = BusinessProfile.objects.create(
            id=9972,
            vendor=self.other_vendor,
            package=pro,
            business_name="Other Shop",
            display_name="Other Shop",
        )

    def test_vendor_can_upload_product_media_with_polymorphic_creator_and_prefix(self):
        self.client.force_authenticate(self.vendor)
        response = self.client.post(
            "/api/vendor/files/upload",
            {
                "file": SimpleUploadedFile(
                    "product.jpg", b"jpeg-bytes", content_type="image/jpeg"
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
            file_obj.object_key.startswith(f"businesses/{self.business.id}/product/")
        )
        self.assertFalse(
            file_obj.object_key.startswith(f"businesses/{self.other_business.id}/")
        )
        self.assertEqual(
            response.data["data"]["url"], f"/test-media/{file_obj.object_key}"
        )

    def test_unauthenticated_request_is_rejected(self):
        response = self.client.post(
            "/api/vendor/files/upload",
            {
                "file": SimpleUploadedFile(
                    "product.jpg", b"jpeg-bytes", content_type="image/jpeg"
                ),
            },
            format="multipart",
        )
        self.assertIn(response.status_code, (401, 403))

    def test_vendor_without_business_receives_404(self):
        vendor_without_business = Vendor.objects.create_user(
            phone="09128880003",
            password="pass1234",
            first_name="NoBiz",
            last_name="Vendor",
            national_id="8880003333",
            status=self.vendor.status,
        )
        self.client.force_authenticate(vendor_without_business)
        response = self.client.post(
            "/api/vendor/files/upload",
            {
                "file": SimpleUploadedFile(
                    "product.jpg", b"jpeg-bytes", content_type="image/jpeg"
                ),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 404)
