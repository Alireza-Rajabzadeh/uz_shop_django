"""Storefront cache invalidation driven by the content domains.

The storefront caches published page payloads and the composed layout, so it
owns dropping those entries. Doing it here rather than in `business_content`
keeps the dependency pointing one way: the presentation layer reads the
content domains, and the content domains never import the presentation layer.

Both triggers that can change a served business page land here:

- the row itself (save/delete, including a slug rename), and
- its `SEORecord`, because the embedded `seo` block is part of the payload.

`domains/content` still invalidates its own storefront entries from its own
`signals.py`; folding it into this module is a follow-up, not a behaviour
change to make silently.
"""

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from domains.business_content.models import Page as BusinessContentPage
from domains.business_content.models import SEORecord as BusinessContentSEORecord

from .cache import invalidate_layout_cache, invalidate_page_cache


def _after_commit(callback):
    """Invalidate now and again once the transaction lands.

    The immediate pass keeps reads inside the same transaction honest; the
    committed pass drops anything a concurrent reader repopulated from
    pre-commit rows, which is the same belt-and-braces the content domain
    applies to its own keys.
    """
    callback()
    transaction.on_commit(callback)


def _affected_slugs(instance):
    """The row's slug plus the one it had before a rename.

    `_cache_previous_slug` is stamped by the `pre_save` receiver below rather
    than by `business_content`: this domain owns the keys being dropped, so it
    owns the bookkeeping they depend on and does not reach into another
    domain's signal to read an attribute it happens to set.
    """
    return {instance.slug, getattr(instance, "_cache_previous_slug", None)} - {None}


@receiver(pre_save, sender=BusinessContentPage)
def remember_previous_slug(sender, instance, **kwargs):
    if instance.pk:
        instance._cache_previous_slug = (
            sender.objects.filter(pk=instance.pk).values_list("slug", flat=True).first()
        )


def _invalidate_slugs(slugs, business_id):
    def invalidate():
        for slug in slugs:
            invalidate_page_cache(slug, business_id=business_id)
        if "footer" in slugs:
            invalidate_layout_cache(business_id=business_id)

    _after_commit(invalidate)


@receiver(post_save, sender=BusinessContentPage)
@receiver(post_delete, sender=BusinessContentPage)
def invalidate_business_content_page(sender, instance, **kwargs):
    _invalidate_slugs(_affected_slugs(instance), instance.business_id)


@receiver(post_save, sender=BusinessContentSEORecord)
@receiver(post_delete, sender=BusinessContentSEORecord)
def invalidate_business_content_seo(sender, instance, **kwargs):
    """Drop the page entry whose embedded `seo` block moved.

    `resource_type` is a plain string, so only `page` rows address a storefront
    payload; `landing_page` rows are served by `business_content`'s own routes.
    Both the current and the previous resource pair are handled, so re-pointing
    a record between rows drops the old payload too.
    """
    resources = {
        (instance.resource_type, instance.resource_id),
        getattr(instance, "_cache_previous_resource", None),
    } - {None}

    def invalidate():
        for resource_type, resource_id in resources:
            if resource_type != "page":
                continue
            row = (
                BusinessContentPage.objects.filter(pk=resource_id)
                .values_list("slug", "business_id")
                .first()
            )
            if row:
                slug, business_id = row
                _invalidate_slugs({slug}, business_id)

    _after_commit(invalidate)
