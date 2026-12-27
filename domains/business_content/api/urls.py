from django.urls import path

from ..views import (
    PublicLandingPage,
    VendorCategoryOptionView,
    VendorContentContractsView,
    VendorContentFileUploadView,
    VendorLandingPageView,
    VendorPageView,
    VendorProductOptionView,
    VendorSEOView,
    VendorSuggestionView,
)

urlpatterns = [
    # Public delivery. These serve the singleton business profile's rows;
    # the platform storefront's own content stays under /api/content/.
    path("landing-pages/<str:slug>", PublicLandingPage.as_view()),

    # Business authoring. The `vendor/` prefix keeps `<int:id>` detail routes
    # unambiguous against the `<str:slug>` delivery routes above.
    path("vendor/landing-pages", VendorLandingPageView.as_view()),
    path(
        "vendor/landing-pages/<int:resource_id>",
        VendorLandingPageView.as_view(),
    ),
    path(
        "vendor/landing-pages/<int:resource_id>/publish",
        VendorLandingPageView.as_view(),
        {"action": "publish"},
    ),
    path(
        "vendor/landing-pages/<int:resource_id>/preview",
        VendorLandingPageView.as_view(),
        {"action": "preview"},
    ),
    path(
        "vendor/landing-pages/<int:resource_id>/seo",
        VendorSEOView.as_view(),
        {"resource_type": "landing_page"},
    ),

    path("vendor/pages", VendorPageView.as_view()),
    path("vendor/pages/<int:resource_id>", VendorPageView.as_view()),
    path(
        "vendor/pages/<int:resource_id>/publish",
        VendorPageView.as_view(),
        {"action": "publish"},
    ),
    path(
        "vendor/pages/<int:resource_id>/preview",
        VendorPageView.as_view(),
        {"action": "preview"},
    ),
    path(
        "vendor/pages/<int:resource_id>/seo",
        VendorSEOView.as_view(),
        {"resource_type": "page"},
    ),

    path("vendor/options/products", VendorProductOptionView.as_view()),
    path("vendor/options/categories", VendorCategoryOptionView.as_view()),
    path("vendor/component-contracts", VendorContentContractsView.as_view()),
    path("vendor/suggestions", VendorSuggestionView.as_view()),
    path("vendor/files/upload", VendorContentFileUploadView.as_view()),
]
