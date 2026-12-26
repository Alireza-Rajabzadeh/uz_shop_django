from datetime import time
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from domains.business.serializers import BusinessWorkingDaySerializer
from domains.business.data.business_statuses import BUSINESS_STATUS_SEED
from domains.business.models import BusinessCategory, BusinessPhone, BusinessProfile, BusinessSocialLink, BusinessStatus, BusinessWorkingDay, SocialMedia, SocialMediaIcon
from domains.catalog.models import Category, CategoryStatus
from domains.files.models import File, FileStatus
from domains.files.services import FileService
from domains.vendor.models import Vendor, VendorStatus


PROFILE = {"business_name": "Uz Shop", "display_name": "Uz", "legal_name": "Uz LLC", "email": "hello@example.com"}


def ensure_business_status_rows():
    """Recreate what a TransactionTestCase flush erased.

    The teardown flush empties every table, including the reference rows
    `business.0011` seeds, so a test in this family that builds a profile
    must restore the FK targets — the same way these tests already
    restore `VendorStatus` inline.
    """
    for row in BUSINESS_STATUS_SEED:
        BusinessStatus.objects.get_or_create(
            id=row["id"],
            defaults={"code": row["code"], "name": row["name"], "title": row["title"]},
        )


class BusinessModelTests(TransactionTestCase):
    reset_sequences = True

    def test_a_vendor_may_hold_only_one_profile(self):
        # business.0004 dropped the global business_profile_singleton_id and
        # replaced it with one row per vendor, so the schema now enforces a
        # different rule than "exactly one profile in the table": two
        # vendor-less profiles are still allowed.
        ensure_business_status_rows()
        status, _ = VendorStatus.objects.get_or_create(
            id=1, defaults={"name": "Active", "is_active": True}
        )
        vendor = Vendor.objects.create(
            phone="+9876543212", national_id="1234567892", status=status
        )
        BusinessProfile.objects.create(vendor=vendor, **PROFILE)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BusinessProfile.objects.create(vendor=vendor, **PROFILE)

    def test_keys_are_immutable_outside_the_api(self):
        phone = BusinessPhone.objects.create(key="support", title="Support", number="123")
        phone.key = "sales"
        with self.assertRaises(ValidationError):
            phone.save()


class WorkingDayValidationTests(TestCase):
    def test_open_day_requires_an_ordered_interval(self):
        serializer = BusinessWorkingDaySerializer(data={"weekday": 0, "is_open": True, "opens_at": "17:00", "closes_at": "09:00"})
        self.assertFalse(serializer.is_valid())

    def test_second_interval_cannot_overlap(self):
        serializer = BusinessWorkingDaySerializer(data={"weekday": 0, "is_open": True, "opens_at": "09:00", "closes_at": "13:00", "second_opens_at": "12:00", "second_closes_at": "17:00"})
        self.assertFalse(serializer.is_valid())

    def test_valid_split_day(self):
        serializer = BusinessWorkingDaySerializer(data={"weekday": 0, "is_open": True, "opens_at": "09:00", "closes_at": "13:00", "second_opens_at": "14:00", "second_closes_at": "17:00"})
        self.assertTrue(serializer.is_valid(), serializer.errors)


class BusinessAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username="business-admin", email="admin@example.com", password="test")
        # inventory.0022 seeds a BusinessProfile into every fresh database.
        # Adopt that row instead of adding a second one: the public read takes
        # BusinessProfile.objects.first(), which has to resolve to this fixture.
        cls.profile, _ = BusinessProfile.objects.update_or_create(id=1, defaults=PROFILE)
        cls.social_media, _ = SocialMedia.objects.get_or_create(
            slug="instagram", defaults={"name": "Instagram", "fa_name": "اینستاگرام"}
        )

    def authenticate(self):
        token = RefreshToken.for_user(self.admin)
        token["user_type"] = "admin"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    @classmethod
    def make_file(cls, *, status="available", file_type="image"):
        file_status, _ = FileStatus.objects.get_or_create(name=status)
        return File.objects.create(
            status=file_status,
            object_key=f"business/{status}-{file_type}",
            original_name="social-logo.png",
            file_type=file_type,
            content_type="image/png" if file_type == "image" else "text/plain",
            extension="png",
            size=10,
            checksum=f"{status}-{file_type}",
        )

    @patch("domains.business.serializers.business_social_link_serializer.FileService.url", return_value="https://cdn.example.com/social.png")
    def test_admin_accepts_available_image_icon_and_returns_metadata(self, _url):
        self.authenticate()
        icon = SocialMediaIcon.objects.create(
            social_media=self.social_media, file=self.make_file(), label="brand"
        )
        response = self.client.post("/api/business/admin/social-links", {
            "key": "instagram", "title": "Instagram", "social_media_id": self.social_media.id,
            "url": "https://instagram.com/example", "icon_id": icon.id,
        }, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertNotIn("icon_id", response.data["data"])
        self.assertEqual(response.data["data"]["icon"]["id"], icon.id)
        self.assertEqual(response.data["data"]["icon"]["url"], "https://cdn.example.com/social.png")

    def test_admin_rejects_nonavailable_and_nonimage_icon_files(self):
        # The file-quality rule travelled with the field: a social link now
        # takes an icon reference, and the check runs where that icon is
        # uploaded rather than where the link is written.
        self.authenticate()
        for unusable in (self.make_file(status="failed"), self.make_file(file_type="document")):
            response = self.client.post(
                f"/api/business/admin/social-medias/{self.social_media.id}/icons",
                {"file_id": unusable.id, "label": "unusable"},
                format="json",
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("file_id", response.data["errors"])

    @patch("domains.business.serializers.business_social_link_serializer.FileService.url", return_value="https://cdn.example.com/social.png")
    @patch("domains.business.views.public.CacheService")
    def test_public_social_icon_url_and_null_icon(self, cache_class, _url):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        icon = SocialMediaIcon.objects.create(
            social_media=self.social_media, file=self.make_file(), label="with-icon"
        )
        BusinessSocialLink.objects.create(
            key="with-icon", title="With icon", social_media=self.social_media,
            url="https://example.com/with-icon", icon=icon,
        )
        BusinessSocialLink.objects.create(
            key="without-icon", title="Without icon", social_media=self.social_media,
            url="https://example.com/without-icon",
        )

        response = self.client.get("/api/business/public")
        links = {item["key"]: item for item in response.data["data"]["social_links"]}
        self.assertEqual(links["with-icon"]["icon_url"], "https://cdn.example.com/social.png")
        self.assertIsNone(links["without-icon"]["icon_url"])
        self.assertNotIn("icon", links["with-icon"])
        self.assertNotIn("icon_id", links["with-icon"])

    @patch("domains.business.serializers.business_social_link_serializer.FileService.url", side_effect=FileService.Error("unavailable"))
    def test_public_icon_url_generation_fails_gracefully(self, _url):
        icon = SocialMediaIcon.objects.create(
            social_media=self.social_media, file=self.make_file(), label="broken"
        )
        link = BusinessSocialLink.objects.create(
            key="broken-icon", title="Broken icon", social_media=self.social_media,
            url="https://example.com/broken", icon=icon,
        )
        from domains.business.serializers import PublicBusinessSocialLinkSerializer

        self.assertIsNone(PublicBusinessSocialLinkSerializer(link).data["icon_url"])

    def test_admin_crud_search_and_private_visibility(self):
        self.authenticate()
        created = self.client.post("/api/business/admin/phones", {"key": "private-support", "title": "Secret Support", "number": "555", "visibility": "private", "status": "inactive", "notes": "admin only"}, format="json")
        self.assertEqual(created.status_code, 201)
        response = self.client.get("/api/business/admin/phones", {"search": "Secret", "visibility": "private"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)
        self.assertEqual(response.data["data"]["results"][0]["notes"], "admin only")
        changed = self.client.patch(f"/api/business/admin/phones/{created.data['data']['id']}", {"key": "changed"}, format="json")
        self.assertEqual(changed.status_code, 400)
        deleted = self.client.delete(f"/api/business/admin/phones/{created.data['data']['id']}")
        self.assertEqual(deleted.status_code, 200)

    def test_admin_cannot_delete_a_business_profile(self):
        # A profile is the vendor's business rather than a disposable row: ban
        # or retire it by moving its status. The rows hanging off it (phones,
        # social links, working days) keep their delete.
        self.authenticate()
        deleted = self.client.delete(f"/api/business/admin/profile/{self.profile.id}")
        self.assertEqual(deleted.status_code, 405)
        self.assertTrue(BusinessProfile.objects.filter(id=self.profile.id).exists())

    def test_admin_requires_authentication(self):
        self.assertEqual(self.client.get("/api/business/admin/phones").status_code, 401)

    def test_admin_scopes_related_rows_to_the_requested_business(self):
        # Phones and social links hang off a profile, so the admin list answers
        # for one business at a time and the write records which one. Rows
        # created before the field was writable stay unassigned rather than
        # being handed to whichever business happens to be first.
        from django.db import connection

        self.authenticate()
        with connection.cursor() as cursor:
            cursor.execute("SELECT setval(pg_get_serial_sequence('business_profile', 'id'), (SELECT COALESCE(MAX(id),0) FROM business_profile)+1)")
        other = BusinessProfile.objects.create(business_name="Other", display_name="Other")

        for resource, payload in (
            ("phones", {"key": "mine", "title": "Mine", "number": "111"}),
            ("social-links", {"key": "mine", "title": "Mine", "url": "https://example.com/mine"}),
        ):
            mine = self.client.post(f"/api/business/admin/{resource}", {**payload, "business": self.profile.id}, format="json")
            self.client.post(f"/api/business/admin/{resource}", {**payload, "business": other.id}, format="json")
            unassigned = self.client.post(f"/api/business/admin/{resource}", payload, format="json")

            self.assertEqual(mine.status_code, 201)
            self.assertEqual(mine.data["data"]["business"], self.profile.id)
            self.assertIsNone(unassigned.data["data"]["business"])

            listed = self.client.get(f"/api/business/admin/{resource}", {"business": self.profile.id})
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(listed.data["data"]["count"], 1)
            self.assertEqual([row["key"] for row in listed.data["data"]["results"]], ["mine"])

    def test_admin_scopes_working_days_to_the_requested_vendor(self):
        # Working days belong to a vendor, and the profile page reads the set
        # belonging to its own vendor.
        self.authenticate()
        status, _ = VendorStatus.objects.get_or_create(id=1, defaults={"name": "Active", "is_active": True})
        vendor = Vendor.objects.create(phone="+989120000000", national_id="1200000000", status=status)
        other = Vendor.objects.create(phone="+989130000000", national_id="1300000000", status=status)

        created = self.client.post("/api/business/admin/working-days", {
            "vendor": vendor.id, "weekday": 0, "is_open": True, "opens_at": "09:00", "closes_at": "17:00",
        }, format="json")
        self.client.post("/api/business/admin/working-days", {
            "vendor": other.id, "weekday": 0, "is_open": False,
        }, format="json")

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["data"]["vendor"], vendor.id)

        listed = self.client.get("/api/business/admin/working-days", {"vendor": vendor.id})
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["data"]["count"], 1)
        self.assertEqual(listed.data["data"]["results"][0]["vendor"], vendor.id)

    @patch("domains.business.views.public.CacheService")
    def test_public_only_returns_the_platform_profiles_contact_rows(self, cache_class):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        other = BusinessProfile.objects.create(
            vendor=None,
            business_name="Other Business",
            display_name="Other Business",
        )
        BusinessPhone.objects.create(
            business=self.profile, key="mine", title="Mine", number="1"
        )
        BusinessPhone.objects.create(
            business=other, key="other", title="Other", number="2"
        )
        BusinessSocialLink.objects.create(
            business=self.profile,
            key="mine-social",
            title="Mine",
            url="https://mine.example.com",
        )
        BusinessSocialLink.objects.create(
            business=other,
            key="other-social",
            title="Other",
            url="https://other.example.com",
        )

        response = self.client.get("/api/business/public")

        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual([item["key"] for item in data["phones"]], ["mine"])
        self.assertEqual(
            [item["key"] for item in data["social_links"]], ["mine-social"]
        )

    @patch("domains.business.views.public.CacheService")
    def test_public_filters_private_inactive_and_notes(self, cache_class):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        BusinessPhone.objects.create(key="public", title="Public", number="1", notes="hidden")
        BusinessPhone.objects.create(key="private", title="Private", number="2", visibility="private")
        BusinessPhone.objects.create(key="inactive", title="Inactive", number="3", status="inactive")
        BusinessSocialLink.objects.create(key="social", title="Social", url="https://example.com")
        BusinessSocialLink.objects.create(key="secret", title="Secret", url="https://secret.example.com", visibility="private")
        BusinessWorkingDay.objects.create(weekday=0, is_open=True, opens_at=time(9), closes_at=time(17))
        response = self.client.get("/api/business/public")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual([item["key"] for item in data["phones"]], ["public"])
        self.assertNotIn("notes", data["phones"][0])
        self.assertEqual([item["key"] for item in data["social_links"]], ["social"])
        # The store decision belongs to `CacheService`; the view hands over
        # the profile's own TTL with the payload it built.
        key, builder = cache_class.return_value.get_or_set_public.call_args.args
        self.assertEqual(key, "business:data")
        self.assertEqual(builder(), (data, 3600))

    @patch("domains.business.views.public.BusinessProfileService.public_data")
    @patch("domains.business.views.public.CacheService")
    def test_cache_hit_skips_database_payload(self, cache_class, public_data):
        cache_class.return_value.get_public.return_value = {"cached": True}
        response = self.client.get("/api/business/public")
        self.assertEqual(response.data["data"], {"cached": True})
        public_data.assert_not_called()

    @patch("domains.business.views.public.CacheService")
    def test_zero_ttl_is_handed_over_and_the_payload_still_renders(self, cache_class):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        self.profile.cache_ttl = 0
        self.profile.save()
        response = self.client.get("/api/business/public")
        self.assertEqual(response.status_code, 200)
        _, builder = cache_class.return_value.get_or_set_public.call_args.args
        self.assertEqual(builder()[1], 0)

    @patch("domains.business.views.public.CacheService")
    def test_cache_outage_fails_open(self, cache_class):
        # A cache that answers with nothing is indistinguishable from one
        # that is down: either way the view rebuilds and still serves 200.
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        response = self.client.get("/api/business/public")
        self.assertEqual(response.status_code, 200)

    @patch("domains.business.views.public.CacheService")
    def test_public_business_includes_selected_categories(self, cache_class):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        root_cat = Category.objects.create(name="Electronics", fa_name="الکترونیک", slug="electronics", status=cat_status)
        bc = BusinessCategory.objects.create(business=self.profile, category=root_cat)
        try:
            response = self.client.get("/api/business/public")
            self.assertEqual(response.status_code, 200)
            categories = response.data["data"]["categories"]
            self.assertEqual(len(categories), 1)
            self.assertEqual(categories[0]["id"], root_cat.id)
            self.assertEqual(categories[0]["name"], "Electronics")
            self.assertEqual(categories[0]["fa_name"], "الکترونیک")
            self.assertEqual(categories[0]["slug"], "electronics")
        finally:
            bc.delete()
            root_cat.delete()

    @patch("domains.business.views.public.CacheService")
    def test_public_business_without_selected_categories_returns_empty_list(self, cache_class):
        cache_class.return_value.get_public.return_value = None
        cache_class.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        response = self.client.get("/api/business/public")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["categories"], [])


class BusinessInvalidationTests(TransactionTestCase):
    @patch("domains.business.signals.invalidate_business_cache")
    def test_save_and_delete_invalidate_after_commit(self, invalidate):
        with transaction.atomic():
            phone = BusinessPhone.objects.create(key="cache", title="Cache", number="1")
            self.assertFalse(invalidate.called)
        invalidate.assert_called_once_with()
        invalidate.reset_mock()
        phone.delete()
        invalidate.assert_called_once_with()


class BusinessCategoryModelTests(TransactionTestCase):
    reset_sequences = True

    def _get_or_create_business(self):
        ensure_business_status_rows()
        business, _ = BusinessProfile.objects.get_or_create(
            id=1, defaults=PROFILE
        )
        return business

    def test_unique_constraint(self):
        business = self._get_or_create_business()
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        category = Category.objects.create(name="Phones", status=cat_status)
        BusinessCategory.objects.create(business=business, category=category)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BusinessCategory.objects.create(business=business, category=category)

    def test_different_categories_for_same_business(self):
        business = self._get_or_create_business()
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        cat1 = Category.objects.create(name="Phones", status=cat_status)
        cat2 = Category.objects.create(name="Laptops", status=cat_status)
        BusinessCategory.objects.create(business=business, category=cat1)
        BusinessCategory.objects.create(business=business, category=cat2)
        self.assertEqual(BusinessCategory.objects.filter(business=business).count(), 2)

    def test_same_category_for_different_businesses(self):
        from django.db import connection

        bp1 = self._get_or_create_business()
        status, _ = VendorStatus.objects.get_or_create(id=1, defaults={"name": "Active", "is_active": True})
        vendor2 = Vendor.objects.create(phone="+9999999999", national_id="9999999999", status=status)
        with connection.cursor() as cursor:
            cursor.execute("SELECT setval(pg_get_serial_sequence('business_profile', 'id'), (SELECT COALESCE(MAX(id),0) FROM business_profile)+1)")
        bp2 = BusinessProfile.objects.create(business_name="Biz2", display_name="Biz2", vendor=vendor2)
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        category = Category.objects.create(name="Phones", status=cat_status)
        BusinessCategory.objects.create(business=bp1, category=category)
        BusinessCategory.objects.create(business=bp2, category=category)
        self.assertEqual(BusinessCategory.objects.filter(category=category).count(), 2)

    def test_replace_folds_a_child_id_to_its_root(self):
        from domains.business.services.business_service import BusinessService

        business = self._get_or_create_business()
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        root = Category.objects.create(name="Electronics", status=cat_status)
        child = Category.objects.create(
            name="Phones", parent=root, status=cat_status
        )

        BusinessService.replace_profile_categories(business, [child.id])

        registered = list(
            BusinessCategory.objects.filter(business=business).values_list(
                "category_id", flat=True
            )
        )
        self.assertEqual(registered, [root.id])

    def test_replace_keeps_one_row_for_children_of_the_same_root(self):
        from domains.business.services.business_service import BusinessService

        business = self._get_or_create_business()
        cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        root = Category.objects.create(name="Electronics", status=cat_status)
        phones = Category.objects.create(
            name="Phones", parent=root, status=cat_status
        )
        laptops = Category.objects.create(
            name="Laptops", parent=root, status=cat_status
        )

        BusinessService.replace_profile_categories(
            business, [root.id, phones.id, laptops.id]
        )

        self.assertEqual(
            BusinessCategory.objects.filter(business=business).count(), 1
        )
        self.assertEqual(
            BusinessCategory.objects.get(business=business).category_id,
            root.id,
        )


class BusinessCategoryAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(
            username="bizcat-admin", email="admin@example.com", password="test"
        )
        cls.profile, _ = BusinessProfile.objects.get_or_create(id=1, defaults=PROFILE)
        cls.cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        cls.cat1 = Category.objects.create(name="Phones", status=cls.cat_status)
        cls.cat2 = Category.objects.create(name="Laptops", status=cls.cat_status)
        cls.cat3 = Category.objects.create(name="Tablets", status=cls.cat_status)

    def authenticate(self):
        token = RefreshToken.for_user(self.admin)
        token["user_type"] = "admin"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    def test_get_empty_categories(self):
        self.authenticate()
        response = self.client.get(f"/api/business/admin/profile/{self.profile.id}/categories")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"], [])

    def test_put_replaces_categories(self):
        self.authenticate()
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id, self.cat2.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 2)

    def test_put_removes_old_adds_new(self):
        self.authenticate()
        self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id]},
            format="json",
        )
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat2.id, self.cat3.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        ids = [item["category"] for item in response.data["data"]]
        self.assertEqual(sorted(ids), [self.cat2.id, self.cat3.id])

    def test_put_empty_list_clears_all(self):
        self.authenticate()
        self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id]},
            format="json",
        )
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": []},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"], [])

    def test_put_invalid_category_id(self):
        self.authenticate()
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [9999]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_put_unknown_profile(self):
        # The profile is named by the route, so a missing one is a plain 404
        # rather than a fallback to whichever business happens to be first.
        self.authenticate()
        BusinessProfile.objects.all().delete()
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_categories_are_scoped_to_the_profile(self):
        from django.db import connection

        self.authenticate()
        with connection.cursor() as cursor:
            cursor.execute("SELECT setval(pg_get_serial_sequence('business_profile', 'id'), (SELECT COALESCE(MAX(id),0) FROM business_profile)+1)")
        other = BusinessProfile.objects.create(business_name="Other", display_name="Other")
        BusinessCategory.objects.create(business=other, category=self.cat2)

        mine = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id]},
            format="json",
        )
        theirs = self.client.get(f"/api/business/admin/profile/{other.id}/categories")

        self.assertEqual(mine.status_code, 200)
        self.assertEqual([row["category"] for row in mine.data["data"]], [self.cat1.id])
        self.assertEqual([row["category"] for row in theirs.data["data"]], [self.cat2.id])
        self.assertEqual(BusinessCategory.objects.filter(business=other).count(), 1)

    def test_get_requires_authentication(self):
        response = self.client.get(f"/api/business/admin/profile/{self.profile.id}/categories")
        self.assertEqual(response.status_code, 401)

    def test_put_idempotent(self):
        self.authenticate()
        self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id, self.cat2.id]},
            format="json",
        )
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id, self.cat2.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 2)

    def test_put_rejects_child_category(self):
        self.authenticate()
        child = Category.objects.create(name="Smartphones", parent=self.cat1, status=self.cat_status)
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [child.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_put_rejects_mix_of_root_and_child(self):
        self.authenticate()
        child = Category.objects.create(name="Smartphones", parent=self.cat1, status=self.cat_status)
        response = self.client.put(
            f"/api/business/admin/profile/{self.profile.id}/categories",
            {"category_ids": [self.cat1.id, child.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class VendorCategoryBrowseTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor_status, _ = VendorStatus.objects.get_or_create(id=1, defaults={"name": "Active", "is_active": True})
        cls.vendor = Vendor.objects.create(phone="+9876543210", national_id="1234567890", status=cls.vendor_status)
        cls.profile = BusinessProfile.objects.get_or_create(
            vendor=cls.vendor, defaults={"business_name": "Test Biz", "display_name": "Test Biz"}
        )[0]
        cls.cat_status, _ = CategoryStatus.objects.get_or_create(name="active")
        cls.root1 = Category.objects.create(name="Electronics", status=cls.cat_status)
        cls.root2 = Category.objects.create(name="Clothing", status=cls.cat_status)
        cls.child1 = Category.objects.create(name="Phones", parent=cls.root1, status=cls.cat_status)
        cls.child2 = Category.objects.create(name="Laptops", parent=cls.root1, status=cls.cat_status)
        cls.grandchild = Category.objects.create(name="Smartphones", parent=cls.child1, status=cls.cat_status)

    def _auth(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        token = RefreshToken.for_user(self.vendor)
        token["user_type"] = "vendor"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

    def test_get_returns_root_categories(self):
        self._auth()
        response = self.client.get("/api/vendor/business/categories")
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["data"]]
        self.assertIn("Electronics", names)
        self.assertIn("Clothing", names)
        self.assertNotIn("Phones", names)

    def test_get_root_categories_have_has_children(self):
        self._auth()
        response = self.client.get("/api/vendor/business/categories")
        data = {c["name"]: c for c in response.data["data"]}
        self.assertTrue(data["Electronics"]["has_children"])
        self.assertFalse(data["Clothing"]["has_children"])

    def test_get_with_parent_returns_children(self):
        self._auth()
        response = self.client.get(f"/api/vendor/business/categories?parent={self.root1.id}")
        self.assertEqual(response.status_code, 200)
        names = [c["name"] for c in response.data["data"]]
        self.assertIn("Phones", names)
        self.assertIn("Laptops", names)
        self.assertNotIn("Electronics", names)

    def test_get_with_parent_returns_grandchildren_flag(self):
        self._auth()
        response = self.client.get(f"/api/vendor/business/categories?parent={self.child1.id}")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "Smartphones")
        self.assertFalse(data[0]["has_children"])

    def test_get_shows_selected_status(self):
        self._auth()
        BusinessCategory.objects.create(business=self.profile, category=self.root1)
        response = self.client.get("/api/vendor/business/categories")
        data = {c["id"]: c for c in response.data["data"]}
        self.assertTrue(data[self.root1.id]["selected"])
        self.assertFalse(data[self.root2.id]["selected"])

    def test_get_with_parent_shows_selected_status(self):
        self._auth()
        BusinessCategory.objects.create(business=self.profile, category=self.child1)
        response = self.client.get(f"/api/vendor/business/categories?parent={self.root1.id}")
        data = {c["id"]: c for c in response.data["data"]}
        self.assertTrue(data[self.child1.id]["selected"])
        self.assertFalse(data[self.child2.id]["selected"])

    def test_get_without_business_profile(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        vendor2 = Vendor.objects.create(phone="+9876543211", national_id="1234567891", status=self.vendor_status)
        token = RefreshToken.for_user(vendor2)
        token["user_type"] = "vendor"
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
        response = self.client.get("/api/vendor/business/categories")
        self.assertEqual(response.status_code, 200)
        for item in response.data["data"]:
            self.assertFalse(item["selected"])

    def test_get_invalid_parent_param(self):
        self._auth()
        response = self.client.get("/api/vendor/business/categories?parent=abc")
        self.assertEqual(response.status_code, 400)

    def test_get_requires_authentication(self):
        response = self.client.get("/api/vendor/business/categories")
        self.assertEqual(response.status_code, 401)

    def test_put_replaces_categories(self):
        self._auth()
        response = self.client.put(
            "/api/vendor/business/categories",
            {"category_ids": [self.root1.id, self.root2.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 2)
