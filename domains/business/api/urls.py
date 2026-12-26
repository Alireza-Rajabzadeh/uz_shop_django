from django.urls import path

from domains.business.views import (
    AdminBusinessProfileCategoryView,
    PhoneDetail, PhoneList, ProfileDetail, ProfileList,
    PublicBusinessByCategoryView, PublicBusinessDetailView, PublicBusinessView,
    PublicSocialMediaListView, PublicSubdomainCheckView, PublicSubdomainResolveView,
    SocialLinkDetail, SocialLinkList,
    SocialMediaDetail, SocialMediaIconDetail, SocialMediaIconList, SocialMediaList,
    WorkingDayDetail, WorkingDayList,
)

urlpatterns = [
    path("public", PublicBusinessView.as_view(), name="business-public"),
    path("public/subdomain/check", PublicSubdomainCheckView.as_view(), name="business-public-subdomain-check"),
    path("public/subdomain/resolve", PublicSubdomainResolveView.as_view(), name="business-public-subdomain-resolve"),
    path("public/<int:pk>", PublicBusinessDetailView.as_view(), name="business-public-detail"),
    path("public/social-medias", PublicSocialMediaListView.as_view(), name="business-public-social-medias"),
    path("category/<str:slug>", PublicBusinessByCategoryView.as_view(), name="business-public-category"),
    path("admin/profile", ProfileList.as_view(), name="business-profile-list"),
    path("admin/profile/<int:pk>", ProfileDetail.as_view(), name="business-profile-detail"),
    path("admin/profile/<int:pk>/categories", AdminBusinessProfileCategoryView.as_view(), name="business-profile-categories"),
    path("admin/phones", PhoneList.as_view(), name="business-phone-list"),
    path("admin/phones/<int:pk>", PhoneDetail.as_view(), name="business-phone-detail"),
    path("admin/social-links", SocialLinkList.as_view(), name="business-social-link-list"),
    path("admin/social-links/<int:pk>", SocialLinkDetail.as_view(), name="business-social-link-detail"),
    path("admin/social-medias", SocialMediaList.as_view(), name="business-social-media-list"),
    path("admin/social-medias/<int:pk>", SocialMediaDetail.as_view(), name="business-social-media-detail"),
    path("admin/social-medias/<int:pk>/icons", SocialMediaIconList.as_view(), name="business-social-media-icon-list"),
    path("admin/social-medias/<int:pk>/icons/<int:icon_pk>", SocialMediaIconDetail.as_view(), name="business-social-media-icon-detail"),
    path("admin/working-days", WorkingDayList.as_view(), name="business-working-day-list"),
    path("admin/working-days/<int:pk>", WorkingDayDetail.as_view(), name="business-working-day-detail"),
]
