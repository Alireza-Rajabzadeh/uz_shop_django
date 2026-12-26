from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.responses import api_response
from domains.business.serializers import BusinessChargeSerializer
from domains.business.services.business_charge_service import (
    BusinessChargeService,
)
from domains.business.services.business_profile_service import (
    BusinessProfileService,
)
from domains.vendor.auth import VendorJWTAuthentication


class VendorBusinessChargeBase(APIView):
    """Business-owner API for charges, scoped to the caller's business.

    The business is always resolved from the authenticated vendor, never from
    the request body or query string, so a charge id from another business is
    indistinguishable from a missing one.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def resolve_business(request):
        """The caller's business, or ``None`` when the vendor has none.

        A resolved tenant that is not the vendor's own business answers the
        same way as a missing one.
        """
        try:
            return BusinessProfileService.for_vendor(
                request.user, tenant=getattr(request, "business", None)
            )
        except BusinessProfileService.TenantMismatch as exc:
            raise NotFound(str(exc)) from exc

    def get_business(self, request):
        business = self.resolve_business(request)
        if business is None:
            raise NotFound("Business profile not found.")
        return business

    def get_object(self, request, pk):
        charge = BusinessChargeService.get_charge(self.get_business(request), pk)
        if charge is None:
            raise NotFound("Charge not found.")
        return charge

    @staticmethod
    def _save(charge, **values):
        try:
            return BusinessChargeService.update_charge(charge, **values)
        except BusinessChargeService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc


class VendorBusinessChargeListCreateView(VendorBusinessChargeBase):
    def get(self, request):
        business = self.resolve_business(request)
        if business is None:
            return api_response(data=[])
        charges = BusinessChargeService.list_charges(business)
        return api_response(data=BusinessChargeSerializer(charges, many=True).data)

    def post(self, request):
        business = self.get_business(request)
        serializer = BusinessChargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            charge = BusinessChargeService.create_charge(
                business, **serializer.validated_data
            )
        except BusinessChargeService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return api_response(data=BusinessChargeSerializer(charge).data, status_code=201)


class VendorBusinessChargeDetailView(VendorBusinessChargeBase):
    def get(self, request, pk):
        return api_response(
            data=BusinessChargeSerializer(self.get_object(request, pk)).data
        )

    def patch(self, request, pk):
        charge = self.get_object(request, pk)
        serializer = BusinessChargeSerializer(charge, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        charge = self._save(charge, **serializer.validated_data)
        return api_response(data=BusinessChargeSerializer(charge).data)

    def delete(self, request, pk):
        BusinessChargeService.delete_charge(self.get_object(request, pk))
        return api_response(True, "Charge deleted.", None)


class VendorBusinessChargeStatusView(VendorBusinessChargeBase):
    """Activate or deactivate one of the caller's charges."""

    ACTIONS = {"activate": True, "deactivate": False}

    def post(self, request, pk, action):
        if action not in self.ACTIONS:
            raise NotFound("Charge action not found.")
        charge = BusinessChargeService.set_active(
            self.get_object(request, pk), self.ACTIONS[action]
        )
        return api_response(data=BusinessChargeSerializer(charge).data)
