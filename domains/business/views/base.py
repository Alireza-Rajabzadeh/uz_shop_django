from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import APIView

from core.permissions import AdminModelPermissions
from core.responses import api_response
from domains.users.auth import AdminJWTAuthentication


class AdminBusinessBase(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [AdminModelPermissions]
    model = None
    serializer_class = None
    search_fields = ()
    filter_fields = ()
    ordering_fields = ("id", "created_at", "updated_at")

    def queryset(self, request):
        queryset = self.model.objects.all()
        search = request.query_params.get("search")
        if search and self.search_fields:
            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": search})
            queryset = queryset.filter(query)
        for field in self.filter_fields:
            if field in request.query_params:
                queryset = queryset.filter(**{field: request.query_params[field]})
        ordering = request.query_params.get("ordering")
        if ordering and ordering.lstrip("-") in self.ordering_fields:
            queryset = queryset.order_by(ordering)
        return queryset


class AdminBusinessListCreate(AdminBusinessBase):
    def get(self, request):
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(self.queryset(request), request, view=self)
        return api_response(data=paginator.get_paginated_response(self.serializer_class(page, many=True).data).data)

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data, status_code=201)


class AdminBusinessDetail(AdminBusinessBase):
    """Read and partial-update one row.

    Deleting is opted into separately: a business profile is the record a
    vendor's business *is*, so it deliberately has no delete, while the rows
    hanging off it keep theirs.
    """

    def get_object(self, pk):
        return get_object_or_404(self.model, pk=pk)

    def get(self, request, pk):
        return api_response(data=self.serializer_class(self.get_object(pk)).data)

    def patch(self, request, pk):
        serializer = self.serializer_class(self.get_object(pk), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data)


class AdminBusinessDetailDeletable(AdminBusinessDetail):
    """A detail view whose row may be removed outright."""

    def delete(self, request, pk):
        self.get_object(pk).delete()
        return api_response()
