from domains.business.serializers import BusinessWorkingDaySerializer
from domains.business.models import BusinessWorkingDay

from .base import (
    AdminBusinessBase,
    AdminBusinessDetailDeletable,
    AdminBusinessListCreate,
)


class WorkingDayList(AdminBusinessListCreate):
    model, serializer_class = BusinessWorkingDay, BusinessWorkingDaySerializer
    search_fields = ("description",)
    filter_fields = ("vendor", "weekday", "is_open")
    ordering_fields = AdminBusinessBase.ordering_fields + ("weekday",)


class WorkingDayDetail(AdminBusinessDetailDeletable, WorkingDayList):
    pass
