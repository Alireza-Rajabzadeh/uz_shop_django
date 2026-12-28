from django.utils import timezone

from domains.packages.enums import PackageFeatureEnum
from domains.packages.services import PackageService

from ..models import Page
from .landing_page_content_resolver import LandingPageContentResolver
from .public import public_business_id


class PageService:
    """Business content pages: lifecycle rules and storefront delivery.

    The service returns model instances and raises ``PageService.NotFound``
    when a page must not be delivered; views map that to their own HTTP
    response and serialize the row.
    """

    HOME_SLUG = "home"

    class NotFound(Exception):
        """The page is missing, unpublished, or not renderable."""

    def get_by_slug(self, slug, business_id=None):
        return Page.objects.get(slug=slug, business_id=public_business_id(business_id))

    def get_home_page(self, business_id=None):
        return self.get_by_slug(self.HOME_SLUG, business_id=business_id)

    def allows_custom_homepage(self, business):
        """Whether the business may author and serve its own homepage.

        One rule, one grant: `content.landingpage` decides both authoring (the
        landing-page views are gated on `RequiresContentLandingPage`) and
        delivery here. A tier that should have a custom homepage grants the
        feature; there is deliberately no second, package-shaped rule.

        A business with no profile has nothing to serve, and an environment
        with no provisioned tier denies nothing — the same fail-open rule
        `domain.packages` applies everywhere else.
        """
        if business is None:
            return False
        package = PackageService.resolve_package(business)
        if package is None:
            return True
        return (
            PackageFeatureEnum.CONTENT_LANDINGPAGE.code
            in PackageService.features_for(package)
        )

    def is_content_valid_for_rendering(self, content):
        """Validate that the content structure is available and valid for public rendering."""
        if content in ({}, None):
            return True
        if not isinstance(content, dict):
            return False
        components = content.get("components")
        if components is not None and not isinstance(components, list):
            return False
        return True

    def get_published_home_page(self, business):
        """Retrieve the published homepage for a business if one exists."""
        if business is None:
            return None
        return Page.objects.filter(
            business=business,
            slug=self.HOME_SLUG,
            status=Page.Status.PUBLISHED,
        ).first()

    def delete_page(self, instance):
        instance.delete()

    def publish_page(self, instance, exclude_component_ids=None):
        draft = instance.draft_content
        excluded = {
            item_id
            for item_id in (exclude_component_ids or [])
            if isinstance(item_id, str) and item_id
        }
        if excluded and isinstance(draft, dict) and isinstance(draft.get("components"), list):
            published = {
                **draft,
                "components": [
                    component
                    for component in draft["components"]
                    if not (isinstance(component, dict) and component.get("id") in excluded)
                ],
            }
        else:
            published = draft
        instance.published_content = published
        instance.status = Page.Status.PUBLISHED
        instance.published_at = timezone.now()
        instance.save()
        return instance

    def get_storefront_page(self, slug="home", business=None):
        """The published page a storefront renders, with its cache TTL.

        The returned page carries ``selected_content`` resolved through the
        storefront content resolver. Raises ``PageService.NotFound`` when the
        page is missing, unpublished, or its content cannot be rendered.
        """
        if slug == self.HOME_SLUG:
            if not self.allows_custom_homepage(business):
                raise self.NotFound()
            page = self.get_published_home_page(business)
            if page is None:
                raise self.NotFound()
        else:
            try:
                page = self.get_by_slug(slug, business_id=getattr(business, "id", business))
            except Page.DoesNotExist as exc:
                raise self.NotFound() from exc
            if page.status != Page.Status.PUBLISHED:
                raise self.NotFound()

        if not self.is_content_valid_for_rendering(page.published_content):
            raise self.NotFound()

        page.selected_content = LandingPageContentResolver().resolve(
            page.published_content
        )
        return page, page.cache_ttl
