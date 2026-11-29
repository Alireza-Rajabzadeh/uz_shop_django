import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import InMemoryStorage, storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APITestCase

from domains.business.models import BusinessProfile
from domains.files.models import File, FileStatus
from domains.files.services import FileService
from domains.payments.models import PaymentChannel
from domains.vendor.enums.VendorStatusEnum import VendorStatusEnum
from domains.vendor.models import Vendor, VendorStatus


IN_MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "secondary": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

FAILING_STORAGES = {
    **IN_MEMORY_STORAGES,
    "default": {"BACKEND": "domains.files.tests.test_files.FailingStorage"},
}


class FailingStorage(InMemoryStorage):
    def _save(self, name, content):
        super()._save(name, content)
        raise OSError("storage unavailable")


@override_settings(
    STORAGES=IN_MEMORY_STORAGES,
    FILE_STORAGE_ALIASES=["default", "secondary"],
)
class FileServiceTests(TestCase):
    def setUp(self):
        self.service = FileService()

    def upload(self, content=b"file contents", name="photo.JPG", content_type="image/jpeg"):
        return self.service.upload(
            SimpleUploadedFile(name, content, content_type=content_type),
            metadata={"alt": "Example"},
        )

    def test_upload_hashes_classifies_and_stores_under_file_uuid(self):
        file = self.upload()

        self.assertEqual(file.status.name, "available")
        self.assertEqual(file.file_type, "image")
        self.assertEqual(file.extension, "jpg")
        self.assertEqual(file.size, len(b"file contents"))
        self.assertEqual(file.checksum, hashlib.sha256(b"file contents").hexdigest())
        self.assertEqual(file.object_key, f"files/{file.id}.jpg")
        self.assertTrue(self.service.exists(file))
        self.assertTrue(self.service.url(file))

    def test_verify_marks_corrupt_object_failed_then_valid_object_available(self):
        file = self.upload()
        storage = storages["default"]
        storage.delete(file.object_key)
        storage.save(file.object_key, SimpleUploadedFile("bad", b"wrong"))

        self.service.verify(file)
        self.assertEqual(file.status.name, "failed")

        storage.delete(file.object_key)
        storage.save(file.object_key, SimpleUploadedFile("good", b"file contents"))
        self.service.verify(file)
        self.assertEqual(file.status.name, "available")

    def test_delete_removes_object_and_retains_deleted_record(self):
        file = self.upload()

        self.service.delete(file)

        file.refresh_from_db()
        self.assertEqual(file.status.name, "deleted")
        self.assertIsNotNone(file.deleted_at)
        self.assertFalse(storages["default"].exists(file.object_key))

    def test_orphans_returns_only_unreferenced_available_files_without_catalog_dependency(self):
        available = self.upload(name="available.txt", content_type="text/plain")
        failed = self.upload(name="failed.txt", content_type="text/plain")
        failed.status = FileStatus.objects.get(name="failed")
        failed.save(update_fields=["status"])

        self.assertEqual(list(self.service.orphans()), [available])

    def test_payment_channel_logo_is_not_an_orphan(self):
        logo = self.upload()
        PaymentChannel.objects.create(
            code="file-test-channel",
            name="File test channel",
            logo_file=logo,
        )

        self.assertNotIn(logo, self.service.orphans())

    def test_delete_detaches_payment_channel_logo(self):
        logo = self.upload()
        channel = PaymentChannel.objects.create(
            code="deleted-logo-channel",
            name="Deleted logo channel",
            logo_file=logo,
        )

        self.service.delete(logo)

        channel.refresh_from_db()
        self.assertIsNone(channel.logo_file)

    def test_migrate_to_alias_copies_verifies_switches_and_removes_source(self):
        file = self.upload()
        old_key = file.object_key

        self.service.migrate_to_alias(file, "secondary")

        self.assertEqual(file.storage_alias, "secondary")
        self.assertTrue(storages["secondary"].exists(file.object_key))
        self.assertFalse(storages["default"].exists(old_key))

    def test_upload_without_creator_leaves_creator_fields_null(self):
        file = self.upload()

        self.assertIsNone(file.creator_type)
        self.assertIsNone(file.creator_id)
        self.assertIsNone(file.creator)
        self.assertEqual(file.creator_model, "")

    def test_upload_with_unauthenticated_creator_leaves_creator_fields_null(self):
        file = self.service.upload(
            SimpleUploadedFile("anon.txt", b"anon", content_type="text/plain"),
            creator=AnonymousUser(),
        )

        self.assertIsNone(file.creator_type)
        self.assertIsNone(file.creator_id)
        self.assertIsNone(file.creator)
        self.assertEqual(file.creator_model, "")

    def test_upload_with_user_and_vendor_creators_resolves_polymorphic_relation(self):
        user = get_user_model().objects.create_user(
            username="file-creator-user", password="password"
        )
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        vendor = Vendor.objects.create_user(
            phone="09120001122",
            password="password",
            first_name="Ali",
            last_name="Seller",
            national_id="1230001122",
            status=vendor_status,
        )

        user_file = self.service.upload(
            SimpleUploadedFile("u.txt", b"u", content_type="text/plain"),
            creator=user,
        )
        vendor_file = self.service.upload(
            SimpleUploadedFile("v.txt", b"v", content_type="text/plain"),
            creator=vendor,
        )

        user_file.refresh_from_db()
        vendor_file.refresh_from_db()

        self.assertEqual(user_file.creator_type, ContentType.objects.get_for_model(user))
        self.assertEqual(user_file.creator_id, user.pk)
        self.assertEqual(user_file.creator, user)
        self.assertEqual(
            user_file.creator_model,
            f"{user._meta.app_label}.{user._meta.model_name}",
        )

        self.assertEqual(vendor_file.creator_type, ContentType.objects.get_for_model(Vendor))
        self.assertEqual(vendor_file.creator_id, vendor.pk)
        self.assertEqual(vendor_file.creator, vendor)
        self.assertEqual(vendor_file.creator_model, "vendor.vendor")

    def test_upload_created_by_alias_backward_compatibility_and_priority(self):
        user = get_user_model().objects.create_user(
            username="alias-user", password="password"
        )
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        vendor = Vendor.objects.create_user(
            phone="09120001133",
            password="password",
            first_name="Reza",
            last_name="Seller",
            national_id="1230001133",
            status=vendor_status,
        )

        legacy_file = self.service.upload(
            SimpleUploadedFile("legacy.txt", b"legacy", content_type="text/plain"),
            created_by=user,
        )
        precedence_file = self.service.upload(
            SimpleUploadedFile("precedence.txt", b"prec", content_type="text/plain"),
            creator=vendor,
            created_by=user,
        )

        self.assertEqual(legacy_file.creator, user)
        self.assertEqual(precedence_file.creator, vendor)

    def test_vendor_upload_generates_business_asset_prefixes_and_delegates(self):
        vendor_status, _ = VendorStatus.objects.get_or_create(
            id=VendorStatusEnum.ACTIVE.value,
            defaults={"name": "active", "title": "Active"},
        )
        vendor = Vendor.objects.create_user(
            phone="09120001144",
            password="password",
            first_name="Media",
            last_name="Vendor",
            national_id="1230001144",
            status=vendor_status,
        )
        business = BusinessProfile.objects.create(
            id=9912,
            vendor=vendor,
            business_name="Media Shop",
            display_name="Media Shop",
        )

        for asset_type in ("product", "banner", "slider", "logo", "document"):
            uploaded = self.service.vendor_upload(
                SimpleUploadedFile(f"{asset_type}.png", b"png-bytes", content_type="image/png"),
                business=business,
                creator=vendor,
                asset_type=asset_type,
                metadata={"asset": asset_type},
            )
            self.assertEqual(
                uploaded.object_key,
                f"businesses/{business.id}/{asset_type}/{uploaded.id}.png",
            )
            self.assertEqual(uploaded.creator, vendor)
            self.assertEqual(uploaded.creator_model, "vendor.vendor")
            self.assertEqual(uploaded.metadata, {"asset": asset_type})

        with self.assertRaises(FileService.Error):
            self.service.vendor_upload(
                SimpleUploadedFile("bad.png", b"data", content_type="image/png"),
                business=business,
                creator=vendor,
                asset_type="invalid-type",
            )

        with override_settings(BUSINESS_FILE_STORAGE_TEMPLATE="businesses/static"):
            with self.assertRaises(FileService.Error):
                self.service.vendor_upload(
                    SimpleUploadedFile("bad-tpl.png", b"data", content_type="image/png"),
                    business=business,
                    creator=vendor,
                    asset_type="banner",
                )


@override_settings(STORAGES=FAILING_STORAGES, FILE_STORAGE_ALIASES=["default"])
class FailedUploadTests(TestCase):
    def test_upload_failure_keeps_failed_database_record_and_cleans_partial_object(self):
        with self.assertRaises(FileService.Error) as caught:
            FileService().upload(SimpleUploadedFile("broken.txt", b"content"))

        file = caught.exception.file
        file.refresh_from_db()
        self.assertEqual(file.status.name, "failed")
        self.assertFalse(storages["default"].exists(file.object_key))


@override_settings(STORAGES=IN_MEMORY_STORAGES, FILE_STORAGE_ALIASES=["default"])
class FileAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="file-admin", password="password"
        )
        self.client.force_authenticate(self.user)

    def test_upload_list_detail_metadata_verify_and_delete_lifecycle(self):
        upload = self.client.post(
            "/api/files/",
            {
                "file": SimpleUploadedFile("manual.pdf", b"pdf data", content_type="application/pdf"),
                "metadata": '{"title":"Manual"}',
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, 201)
        file_id = upload.data["data"]["id"]
        self.assertEqual(upload.data["data"]["file_type"], "document")
        self.assertIsNotNone(upload.data["data"]["url"])
        self.assertNotIn("created_by", upload.data["data"])
        self.assertEqual(upload.data["data"]["creator_id"], self.user.pk)
        self.assertEqual(
            upload.data["data"]["creator_model"],
            f"{self.user._meta.app_label}.{self.user._meta.model_name}",
        )

        listing = self.client.get("/api/files/", {"search": "manual", "page_size": 1})
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["data"]["count"], 1)

        detail = self.client.get(f"/api/files/{file_id}")
        self.assertEqual(detail.status_code, 200)

        patch = self.client.patch(
            f"/api/files/{file_id}", {"metadata": {"title": "Updated"}}, format="json"
        )
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.data["data"]["metadata"], {"title": "Updated"})

        verify = self.client.post(f"/api/files/{file_id}/verify", {}, format="json")
        self.assertEqual(verify.status_code, 200)
        self.assertEqual(verify.data["data"]["status"]["name"], "available")

        deleted = self.client.delete(f"/api/files/{file_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.data["data"]["status"]["name"], "deleted")
        self.assertTrue(File.objects.filter(pk=file_id).exists())

    def test_status_orphan_endpoints_and_query_validation(self):
        service = FileService()
        orphan = service.upload(SimpleUploadedFile("orphan.txt", b"orphan", content_type="text/plain"))

        statuses = self.client.get("/api/files/statuses")
        self.assertEqual(statuses.status_code, 200)
        self.assertEqual(
            {status["name"] for status in statuses.data["data"]},
            {"pending", "available", "failed", "deleted"},
        )

        orphans = self.client.get("/api/files/orphans")
        self.assertEqual(orphans.status_code, 200)
        self.assertEqual(orphans.data["data"]["results"][0]["id"], str(orphan.id))

        filtered_orphans = self.client.get(
            "/api/files/orphans", {"search": "missing"}
        )
        self.assertEqual(filtered_orphans.status_code, 200)
        self.assertEqual(filtered_orphans.data["data"]["count"], 0)

        invalid = self.client.get("/api/files/", {"page_size": 101})
        self.assertEqual(invalid.status_code, 400)

    def test_patch_rejects_non_metadata_fields(self):
        file = FileService().upload(SimpleUploadedFile("note.txt", b"note"))

        response = self.client.patch(
            f"/api/files/{file.id}",
            {"metadata": {}, "original_name": "renamed.txt"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_upload_rejects_storage_alias_outside_managed_allowlist(self):
        response = self.client.post(
            "/api/files/",
            {
                "file": SimpleUploadedFile("unsafe.txt", b"unsafe"),
                "storage_alias": "staticfiles",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(File.objects.count(), 0)


class FileCreatorMigrationTests(TransactionTestCase):
    migrate_from = [("files", "0002_file_statuses")]
    migrate_to = [("files", "0003_file_polymorphic_creator")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        apps = executor.loader.project_state(self.migrate_from).apps

        User = apps.get_model("auth", "User")
        FileStatus = apps.get_model("files", "FileStatus")
        OldFile = apps.get_model("files", "File")

        self.user = User.objects.create(username="migrated-file-owner")
        status, _ = FileStatus.objects.get_or_create(name="available")
        self.with_creator = OldFile.objects.create(
            status=status,
            storage_alias="default",
            object_key="files/migrated-owned.png",
            original_name="migrated-owned.png",
            file_type="image",
            content_type="image/png",
            extension="png",
            size=12,
            checksum="abc123",
            created_by_id=self.user.id,
        )
        self.without_creator = OldFile.objects.create(
            status=status,
            storage_alias="default",
            object_key="files/migrated-anon.png",
            original_name="migrated-anon.png",
            file_type="image",
            content_type="image/png",
            extension="png",
            size=12,
            checksum="def456",
            created_by_id=None,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_existing_file_records_retain_user_creator_after_migration(self):
        NewFile = self.apps.get_model("files", "File")
        ContentType = self.apps.get_model("contenttypes", "ContentType")

        owned = NewFile.objects.get(pk=self.with_creator.pk)
        anon = NewFile.objects.get(pk=self.without_creator.pk)
        user_ct = ContentType.objects.get(app_label="auth", model="user")

        self.assertEqual(owned.creator_type_id, user_ct.id)
        self.assertEqual(owned.creator_id, self.user.id)
        self.assertIsNone(anon.creator_type_id)
        self.assertIsNone(anon.creator_id)

    @override_settings(FILE_MAX_UPLOAD_SIZE=3)
    def test_upload_rejects_file_over_size_limit(self):
        response = self.client.post(
            "/api/files/",
            {"file": SimpleUploadedFile("large.txt", b"four")},
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(File.objects.count(), 0)


class FileCreatorMigrationTests(TransactionTestCase):
    migrate_from = [("files", "0002_file_statuses")]
    migrate_to = [("files", "0003_file_polymorphic_creator")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        apps = executor.loader.project_state(self.migrate_from).apps

        User = apps.get_model("auth", "User")
        FileStatus = apps.get_model("files", "FileStatus")
        OldFile = apps.get_model("files", "File")

        self.user = User.objects.create(username="migrated-file-owner")
        status, _ = FileStatus.objects.get_or_create(name="available")
        self.with_creator = OldFile.objects.create(
            status=status,
            storage_alias="default",
            object_key="files/migrated-owned.png",
            original_name="migrated-owned.png",
            file_type="image",
            content_type="image/png",
            extension="png",
            size=12,
            checksum="abc123",
            created_by_id=self.user.id,
        )
        self.without_creator = OldFile.objects.create(
            status=status,
            storage_alias="default",
            object_key="files/migrated-anon.png",
            original_name="migrated-anon.png",
            file_type="image",
            content_type="image/png",
            extension="png",
            size=12,
            checksum="def456",
            created_by_id=None,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_existing_file_records_retain_user_creator_after_migration(self):
        NewFile = self.apps.get_model("files", "File")
        ContentType = self.apps.get_model("contenttypes", "ContentType")

        owned = NewFile.objects.get(pk=self.with_creator.pk)
        anon = NewFile.objects.get(pk=self.without_creator.pk)
        user_ct = ContentType.objects.get(app_label="auth", model="user")

        self.assertEqual(owned.creator_type_id, user_ct.id)
        self.assertEqual(owned.creator_id, self.user.id)
        self.assertIsNone(anon.creator_type_id)
        self.assertIsNone(anon.creator_id)
