"""Invalidate this domain's public delivery keys.

Only the landing-page payload is cached under `business-content:*`. The
storefront page payload lives in the storefront domain's own cache and is
dropped there (`domains/storefront/signals.py`), so this module never imports
the presentation layer.
"""

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .cache import invalidate_landing_page
from .models import LandingPage, SEORecord


def _after_commit(callback):
    callback()
    transaction.on_commit(callback)


@receiver(pre_save, sender=LandingPage)
def remember_previous_landing_page_slug(sender, instance, **kwargs):
    if instance.pk:
        instance._cache_previous_slug = (
            sender.objects.filter(pk=instance.pk).values_list("slug", flat=True).first()
        )


@receiver(pre_save, sender=SEORecord)
def remember_previous_seo_resource(sender, instance, **kwargs):
    if instance.pk:
        instance._cache_previous_resource = sender.objects.filter(pk=instance.pk).values_list(
            "resource_type", "resource_id"
        ).first()


@receiver(post_save, sender=LandingPage)
@receiver(post_delete, sender=LandingPage)
def invalidate_landing_page_cache(sender, instance, **kwargs):
    slugs = {instance.slug, getattr(instance, "_cache_previous_slug", None)} - {None}
    _after_commit(
        lambda: [
            invalidate_landing_page(slug, business_id=instance.business_id)
            for slug in slugs
        ]
    )


@receiver(post_save, sender=SEORecord)
@receiver(post_delete, sender=SEORecord)
def invalidate_seo_cache(sender, instance, **kwargs):
    """Drop the landing-page entry whose embedded `seo` block moved.

    `page` rows are delivered by the storefront, which invalidates its own keys
    for them.
    """
    resources = {
        (instance.resource_type, instance.resource_id),
        getattr(instance, "_cache_previous_resource", None),
    } - {None}

    def invalidate():
        for resource_type, resource_id in resources:
            if resource_type != "landing_page":
                continue
            row = (
                LandingPage.objects.filter(pk=resource_id)
                .values_list("slug", "business_id")
                .first()
            )
            if row:
                slug, business_id = row
                invalidate_landing_page(slug, business_id=business_id)

    _after_commit(invalidate)
