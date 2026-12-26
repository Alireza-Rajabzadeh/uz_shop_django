from domains.business.serializers import (
    BusinessPhoneSerializer,
    BusinessSocialLinkSerializer,
)
from domains.business.models import BusinessPhone, BusinessSocialLink

from .base import (
    AdminBusinessBase,
    AdminBusinessDetailDeletable,
    AdminBusinessListCreate,
)


class PhoneList(AdminBusinessListCreate):
    model, serializer_class = BusinessPhone, BusinessPhoneSerializer
    search_fields = ("key", "title", "number", "extension")
    filter_fields = ("business", "visibility", "status")
    ordering_fields = AdminBusinessBase.ordering_fields + ("position", "title", "key")


class PhoneDetail(AdminBusinessDetailDeletable, PhoneList):
    pass


class SocialLinkList(AdminBusinessListCreate):
    model, serializer_class = BusinessSocialLink, BusinessSocialLinkSerializer
    search_fields = ("key", "title", "url")
    filter_fields = ("business", "visibility", "status")
    ordering_fields = AdminBusinessBase.ordering_fields + ("position", "title", "key")

    def queryset(self, request):
        queryset = super().queryset(request)
        return queryset.select_related("social_media", "icon__file__status")


class SocialLinkDetail(AdminBusinessDetailDeletable, SocialLinkList):
    pass
