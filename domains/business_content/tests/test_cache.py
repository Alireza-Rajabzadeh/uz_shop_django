from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from ..models import LandingPage, SEORecord
from .factories import storefront_business


class PublicContentCacheTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.business = storefront_business()
        self.content = {"schema_version": 1, "contract_version": 4, "components": []}

    @patch("domains.business_content.views.public.CacheService")
    @patch("domains.business_content.views.public.LandingPageContentResolver")
    def test_landing_page_cache_hit_skips_database_and_resolution(self, resolver, cache):
        payload = {"id": 9, "slug": "cached", "content": {"components": []}}
        cache.return_value.get_public.return_value = payload

        response = self.client.get("/api/business-content/landing-pages/cached")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"], payload)
        resolver.assert_not_called()

    @patch("domains.business_content.views.public.CacheService")
    def test_landing_page_cache_miss_hands_the_model_ttl_to_the_cache(self, cache):
        cache.return_value.get_public.return_value = None
        cache.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        page = LandingPage.objects.create(
            title="Promo",
            slug="promo",
            business=self.business,
            status=LandingPage.Status.PUBLISHED,
            published_content=self.content,
            cache_ttl=45,
        )

        response = self.client.get(f"/api/business-content/landing-pages/{page.slug}")

        self.assertEqual(response.status_code, 200)
        key, builder = cache.return_value.get_or_set_public.call_args.args
        self.assertEqual(key, "business-content:landing-pages:promo")
        self.assertEqual(builder()[1], 45)

    @patch("domains.business_content.views.public.CacheService")
    def test_zero_ttl_is_handed_over_and_the_landing_page_still_renders(self, cache):
        cache.return_value.get_public.return_value = None
        cache.return_value.get_or_set_public.side_effect = lambda key, builder: builder()[0]
        LandingPage.objects.create(
            title="Promo Zero",
            slug="promo-zero",
            business=self.business,
            status=LandingPage.Status.PUBLISHED,
            published_content=self.content,
            cache_ttl=0,
        )

        response = self.client.get("/api/business-content/landing-pages/promo-zero")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["title"], "Promo Zero")
        _, builder = cache.return_value.get_or_set_public.call_args.args
        self.assertEqual(builder()[1], 0)


class LandingPageCacheInvalidationTests(TestCase):
    """This domain only caches landing-page payloads.

    Page payloads are cached by the storefront domain under `storefront:page:*`
    and dropped by its own receivers, so nothing here touches those keys.
    """

    def setUp(self):
        self.business = storefront_business()

    @patch("domains.business_content.cache.CacheService")
    def test_landing_page_slug_update_invalidates_old_and_new_keys(self, cache):
        with self.captureOnCommitCallbacks(execute=True):
            page = LandingPage.objects.create(
                title="Sale", slug="sale", business=self.business
            )
        cache.return_value.delete_public.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            page.slug = "discount"
            page.save()

        deleted = {call.args[0] for call in cache.return_value.delete_public.call_args_list}
        self.assertEqual(
            deleted,
            {
                "business-content:landing-pages:sale",
                "business-content:landing-pages:discount",
                f"business-content:landing-pages:sale:{self.business.id}",
                f"business-content:landing-pages:discount:{self.business.id}",
            },
        )

    @patch("domains.business_content.cache.CacheService")
    def test_direct_seo_change_invalidates_public_landing_page(self, cache):
        with self.captureOnCommitCallbacks(execute=True):
            page = LandingPage.objects.create(
                title="Sale", slug="sale", business=self.business
            )
        cache.return_value.delete_public.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            SEORecord.objects.create(
                resource_type="landing_page", resource_id=page.id, title="Sale SEO"
            )

        cache.return_value.delete_public.assert_any_call(
            "business-content:landing-pages:sale"
        )

    @patch("domains.business_content.cache.CacheService")
    def test_page_save_does_not_touch_this_domains_cache(self, cache):
        from ..models import Page

        with self.captureOnCommitCallbacks(execute=True):
            Page.objects.create(title="Home", slug="home", business=self.business)

        cache.return_value.delete_public.assert_not_called()
