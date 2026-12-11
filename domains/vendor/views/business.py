from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.responses import api_response
from domains.business.models import BusinessCategory, BusinessPhone, BusinessProfile, BusinessSocialLink, BusinessWorkingDay
from domains.business.services.business_onboarding_service import (
    BusinessOnboardingService,
)
from domains.business.services.business_service import BusinessService
from domains.business.services.business_service_mode_service import (
    BusinessServiceModeService,
)
from domains.business.services.business_shipment_service import (
    BusinessShipmentService,
)
from domains.business.services.business_subdomain_service import (
    BusinessSubdomainService,
)
from domains.shipment.models import ShipmentMethod, ShipmentPricingMethod
from domains.shipment.services import ShipmentPricingService
from domains.vendor.auth import VendorJWTAuthentication

from ..serializers.business import (
    BusinessServiceModeSummarySerializer,
    ShipmentMethodSummarySerializer,
    ShipmentPricingMethodSummarySerializer,
    VendorBusinessPhoneSerializer,
    VendorBusinessProfileSerializer,
    VendorBusinessServiceModeCreateSerializer,
    VendorBusinessServiceModeSerializer,
    VendorBusinessServiceModeUpdateSerializer,
    VendorBusinessShipmentSerializer,
    VendorBusinessSocialLinkSerializer,
    VendorBusinessSubdomainSerializer,
    VendorBusinessWorkingDaySerializer,
    VendorBusinessWorkingDayUpsertSerializer,
    VendorPhoneReorderSerializer,
    VendorSocialLinkReorderSerializer,
    VendorSubdomainChangeSerializer,
    VendorSubdomainCheckQuerySerializer,
)
from domains.business.api.serializers import (
    BusinessCategorySerializer,
    BusinessCategoryUpsertSerializer,
    BusinessChargeSerializer,
    CategoryBrowseSerializer,
)
from domains.marketplace.services.charge_service import MarketplaceOrderChargeService
from domains.marketplace.services.order_service import MarketplaceOrderService
from domains.marketplace.services.return_service import MarketplaceReturnRequestService
from domains.packages.exceptions import FeatureNotAvailable, require_feature
from domains.packages.permissions import RequiresShopOrders


def _get_business(request):
    vendor_business = BusinessProfile.objects.filter(vendor=request.user).first()
    tenant_business = getattr(request, "business", None)
    if tenant_business is not None:
        if not vendor_business or vendor_business.id != tenant_business.id:
            raise NotFound(_("Business profile not found."))
    return vendor_business


def _activity_summary(business):
    """The seller's ongoing orders and open returns, or ``None`` to render nothing.

    The dashboard is the page a vendor lands on, so it stays readable when the
    package withholds orders: an entitlement miss here is a missing section,
    not a 402 on the whole view. The order routes keep gating themselves.
    """
    if business is None:
        return None
    try:
        require_feature(business, RequiresShopOrders.feature_code)
    except FeatureNotAvailable:
        return None
    return {
        "ongoing_orders": MarketplaceOrderService(
            business=business
        ).ongoing_orders_summary(),
        "ongoing_returns": MarketplaceReturnRequestService(
            business=business
        ).ongoing_returns_summary(),
    }


def _dashboard_categories(business):
    """The categories this shop sells under, in the shape the badges already read.

    Registrations are always root categories, so `selected` is the whole answer
    here and the browse list never has to be walked to build it.
    """
    configurations = (
        BusinessService.profile_categories(business).order_by("category__name")
    )
    rows = [
        {
            "id": configuration.category_id,
            "name": configuration.category.name,
            "fa_name": configuration.category.fa_name,
            "slug": configuration.category.slug,
            "has_children": configuration.category.children.exists(),
            "selected": True,
        }
        for configuration in configurations
    ]
    return CategoryBrowseSerializer(rows, many=True).data


def _business_settings(business):
    """What the seller has configured, read the way a customer reads it.

    A seller comes here to see their own shop, so each group reuses the exact
    query the storefront or checkout already uses: a row an admin retired, or a
    configuration the seller switched off, is absent here just as it is absent
    at checkout. An empty list is the panel's cue to say "not set" rather than
    hide the section.
    """
    if business is None:
        return {
            "categories": [],
            "service_modes": [],
            "shipments": [],
            "charges": [],
        }
    return {
        "categories": _dashboard_categories(business),
        "service_modes": VendorBusinessServiceModeSerializer(
            BusinessService.public_service_mode_configurations().filter(
                business_profile=business
            ),
            many=True,
        ).data,
        "shipments": VendorBusinessShipmentSerializer(
            BusinessShipmentService.available_shipments(business), many=True
        ).data,
        "charges": BusinessChargeSerializer(
            MarketplaceOrderChargeService.active_charges(business), many=True
        ).data,
    }


class VendorBusinessProfileView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = _get_business(request)
        if not profile:
            return api_response(data=None)
        return api_response(data=VendorBusinessProfileSerializer(profile).data)

    def post(self, request):
        if BusinessProfile.objects.filter(vendor=request.user).exists():
            return api_response(False, _("Business profile already exists."), status_code=400)
        serializer = VendorBusinessProfileSerializer(data=request.data, context={"vendor": request.user})
        serializer.is_valid(raise_exception=True)
        # The profile and its onboarding baseline commit together: a store
        # must never exist without the reference rows the wizard expects.
        with transaction.atomic():
            profile = serializer.save(vendor=request.user)
            BusinessOnboardingService.initialize(profile)
        return api_response(data=serializer.data, status_code=201)

    def patch(self, request):
        profile = _get_business(request)
        if not profile:
            return api_response(False, _("Business profile not found."), status_code=404)
        serializer = VendorBusinessProfileSerializer(profile, data=request.data, partial=True, context={"vendor": request.user})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data)


class VendorBusinessPhoneListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=[])
        phones = BusinessPhone.objects.filter(business=business)
        return api_response(data=VendorBusinessPhoneSerializer(phones, many=True).data)

    def post(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)
        serializer = VendorBusinessPhoneSerializer(data=request.data, context={"business": business})
        serializer.is_valid(raise_exception=True)
        serializer.save(business=business)
        return api_response(data=serializer.data, status_code=201)


class VendorBusinessPhoneDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_object(self):
        business = _get_business(self.request)
        return get_object_or_404(BusinessPhone, pk=self.kwargs["pk"], business=business)

    def get(self, request, pk):
        return api_response(data=VendorBusinessPhoneSerializer(self.get_object()).data)

    def patch(self, request, pk):
        obj = self.get_object()
        serializer = VendorBusinessPhoneSerializer(obj, data=request.data, partial=True, context={"business": obj.business})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data)

    def delete(self, request, pk):
        self.get_object().delete()
        return api_response()


class VendorBusinessSocialLinkListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=[])
        links = BusinessSocialLink.objects.filter(business=business).select_related("social_media", "icon__file__status")
        return api_response(data=VendorBusinessSocialLinkSerializer(links, many=True).data)

    def post(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)
        serializer = VendorBusinessSocialLinkSerializer(data=request.data, context={"business": business})
        serializer.is_valid(raise_exception=True)
        serializer.save(business=business)
        return api_response(data=serializer.data, status_code=201)


class VendorBusinessSocialLinkDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_object(self):
        business = _get_business(self.request)
        return get_object_or_404(BusinessSocialLink, pk=self.kwargs["pk"], business=business)

    def get(self, request, pk):
        return api_response(data=VendorBusinessSocialLinkSerializer(self.get_object()).data)

    def patch(self, request, pk):
        obj = self.get_object()
        serializer = VendorBusinessSocialLinkSerializer(obj, data=request.data, partial=True, context={"business": obj.business})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data)

    def delete(self, request, pk):
        self.get_object().delete()
        return api_response()


class VendorBusinessSocialLinkReorderView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)

        serializer = VendorSocialLinkReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ordered_ids = serializer.validated_data["social_links"]

        links = list(
            BusinessSocialLink.objects.select_for_update(of=("self",))
            .filter(business=business)
            .order_by("position", "id")
        )
        existing_ids = {link.id for link in links}

        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != existing_ids:
            return api_response(
                False,
                "Provide every social link exactly once.",
                status_code=400,
            )

        by_id = {link.id: link for link in links}
        ordered = [by_id[link_id] for link_id in ordered_ids]
        updated_at = timezone.now()
        for position, link in enumerate(ordered):
            link.position = position
            link.updated_at = updated_at
        BusinessSocialLink.objects.bulk_update(ordered, ["position", "updated_at"])

        links_qs = BusinessSocialLink.objects.filter(business=business).select_related(
            "social_media", "icon__file__status"
        )
        return api_response(
            True,
            "Social links reordered.",
            VendorBusinessSocialLinkSerializer(links_qs, many=True).data,
        )


class VendorBusinessPhoneReorderView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)

        serializer = VendorPhoneReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ordered_ids = serializer.validated_data["phones"]

        phones = list(
            BusinessPhone.objects.select_for_update(of=("self",))
            .filter(business=business)
            .order_by("position", "id")
        )
        existing_ids = {phone.id for phone in phones}

        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != existing_ids:
            return api_response(
                False,
                "Provide every phone exactly once.",
                status_code=400,
            )

        by_id = {phone.id: phone for phone in phones}
        ordered = [by_id[phone_id] for phone_id in ordered_ids]
        updated_at = timezone.now()
        for position, phone in enumerate(ordered):
            phone.position = position
            phone.updated_at = updated_at
        BusinessPhone.objects.bulk_update(ordered, ["position", "updated_at"])

        phones_qs = BusinessPhone.objects.filter(business=business)
        return api_response(
            True,
            "Phones reordered.",
            VendorBusinessPhoneSerializer(phones_qs, many=True).data,
        )


class VendorBusinessWorkingDayListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=[])
        days = BusinessWorkingDay.objects.filter(vendor=request.user)
        return api_response(data=VendorBusinessWorkingDaySerializer(days, many=True).data)

    def post(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)
        serializer = VendorBusinessWorkingDaySerializer(data=request.data, context={"vendor": request.user})
        serializer.is_valid(raise_exception=True)
        serializer.save(vendor=request.user)
        return api_response(data=serializer.data, status_code=201)


class VendorBusinessWorkingDayUpsertView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)

        serializer = VendorBusinessWorkingDayUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        day, _created = BusinessWorkingDay.objects.select_for_update().get_or_create(
            vendor=request.user,
            weekday=data["weekday"],
            defaults={
                "is_open": data["is_open"],
                "opens_at": data.get("opens_at"),
                "closes_at": data.get("closes_at"),
                "second_opens_at": data.get("second_opens_at"),
                "second_closes_at": data.get("second_closes_at"),
                "description": data.get("description", ""),
            },
        )
        if not _created:
            day.is_open = data["is_open"]
            day.opens_at = data.get("opens_at")
            day.closes_at = data.get("closes_at")
            day.second_opens_at = data.get("second_opens_at")
            day.second_closes_at = data.get("second_closes_at")
            day.description = data.get("description", "")
            day.save()

        days = BusinessWorkingDay.objects.filter(vendor=request.user)
        return api_response(
            data=VendorBusinessWorkingDaySerializer(days, many=True).data,
        )


class VendorBusinessWorkingDayDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_object_or_404(BusinessWorkingDay, pk=self.kwargs["pk"], vendor=self.request.user)

    def get(self, request, pk):
        return api_response(data=VendorBusinessWorkingDaySerializer(self.get_object()).data)

    def patch(self, request, pk):
        serializer = VendorBusinessWorkingDaySerializer(self.get_object(), data=request.data, partial=True, context={"vendor": request.user})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(data=serializer.data)

    def delete(self, request, pk):
        self.get_object().delete()
        return api_response()


class VendorBusinessDashboardView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = _get_business(request)
        working_days = BusinessWorkingDay.objects.filter(vendor=request.user).order_by("weekday") if profile else []
        return api_response(data={
            "profile": VendorBusinessProfileSerializer(profile).data if profile else None,
            "working_days": VendorBusinessWorkingDaySerializer(working_days, many=True).data,
            "summary": _activity_summary(profile),
            **_business_settings(profile),
        })


class VendorBusinessOverviewView(APIView):
    """Every part of the seller's business in a single read.

    The profile tab renders a complete overview. Fetching each section from its
    own endpoint would mean six round-trips for one screen, so this view joins
    the same serializers the edit screens already use. An empty list means the
    seller never configured that section, exactly as it does elsewhere.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=None)

        settings = _business_settings(business)
        active = BusinessSubdomainService.get_active_subdomain(business)
        phones = BusinessPhone.objects.filter(business=business).order_by("position")
        social_links = (
            BusinessSocialLink.objects.filter(business=business)
            .select_related("social_media", "icon__file__status")
            .order_by("position")
        )
        working_days = BusinessWorkingDay.objects.filter(
            vendor=request.user
        ).order_by("weekday")

        return api_response(
            data={
                "profile": VendorBusinessProfileSerializer(business).data,
                "phones": VendorBusinessPhoneSerializer(phones, many=True).data,
                "social_links": VendorBusinessSocialLinkSerializer(
                    social_links, many=True
                ).data,
                "working_days": VendorBusinessWorkingDaySerializer(
                    working_days, many=True
                ).data,
                "categories": settings["categories"],
                "service_modes": settings["service_modes"],
                "shipments": settings["shipments"],
                "charges": settings["charges"],
                "subdomain": {
                    "current_subdomain": active.subdomain if active else None,
                    "status": active.status.code if active else None,
                },
            }
        )


class VendorBusinessCategoryView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Exists, OuterRef, Q
        from domains.catalog.models import Category

        business = _get_business(request)
        parent_id = request.query_params.get("parent")

        if parent_id is not None:
            try:
                parent_id = int(parent_id)
            except (TypeError, ValueError):
                return api_response(False, "Invalid parent id.", status_code=400)
            queryset = Category.objects.filter(parent_id=parent_id)
        else:
            queryset = Category.objects.filter(parent__isnull=True)

        queryset = queryset.order_by("name")

        selected_ids = set()
        if business:
            selected_ids = set(
                BusinessCategory.objects.filter(business=business)
                .values_list("category_id", flat=True)
            )

        categories = []
        for cat in queryset:
            categories.append({
                "id": cat.id,
                "name": cat.name,
                "fa_name": cat.fa_name,
                "slug": cat.slug,
                "has_children": cat.children.exists(),
                "selected": cat.id in selected_ids,
            })

        return api_response(data=CategoryBrowseSerializer(categories, many=True).data)

    @transaction.atomic
    def put(self, request):
        business = _get_business(request)
        if not business:
            return api_response(False, _("Business profile not found."), status_code=400)

        serializer = BusinessCategoryUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category_ids = serializer.validated_data["category_ids"]

        # Registration is root-only; the service folds any id the caller sends
        # so a registration can never drift below the root the picker reads.
        categories = BusinessService.replace_profile_categories(
            business, category_ids
        )
        return api_response(data=BusinessCategorySerializer(categories, many=True).data)


class VendorCategorySearchView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Q
        from domains.catalog.models import Category

        q = request.query_params.get("q", "").strip()
        if not q:
            return api_response(data=[])

        categories = Category.objects.filter(
            Q(name__icontains=q) | Q(fa_name__icontains=q)
        ).select_related("parent").order_by("name")[:50]

        category_map = {c.id: c for c in categories}
        results = []
        for cat in categories:
            path_parts = [cat.name]
            parent_id = cat.parent_id
            seen = {cat.id}
            while parent_id and parent_id not in seen:
                seen.add(parent_id)
                parent = category_map.get(parent_id)
                if not parent:
                    parent = Category.objects.filter(id=parent_id).select_related("parent").first()
                    if parent:
                        category_map[parent.id] = parent
                if not parent:
                    break
                path_parts.append(parent.name)
                parent_id = parent.parent_id
            results.append({
                "id": cat.id,
                "name": cat.name,
                "fa_name": cat.fa_name,
                "slug": cat.slug,
                "path": " / ".join(reversed(path_parts)),
            })

        return api_response(data=results)


class VendorBusinessShipmentListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=[])
        shipments = BusinessShipmentService.list_shipments(business)
        return api_response(
            data=VendorBusinessShipmentSerializer(shipments, many=True).data
        )

    def post(self, request):
        business = _get_business(request)
        if not business:
            return api_response(
                False, _("Business profile not found."), status_code=400
            )
        serializer = VendorBusinessShipmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            shipment = BusinessShipmentService.create_shipment(
                business, **serializer.validated_data
            )
        except BusinessShipmentService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=VendorBusinessShipmentSerializer(shipment).data,
            status_code=201,
        )


class VendorBusinessShipmentDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_object(self):
        business = _get_business(self.request)
        if not business:
            raise NotFound("Business profile not found.")
        shipment = BusinessShipmentService.get_shipment(
            business, self.kwargs["pk"]
        )
        if shipment is None:
            raise NotFound("Shipment configuration not found.")
        return shipment

    def get(self, request, pk):
        return api_response(
            data=VendorBusinessShipmentSerializer(self.get_object()).data
        )

    def patch(self, request, pk):
        serializer = VendorBusinessShipmentSerializer(
            self.get_object(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        try:
            shipment = BusinessShipmentService.update_shipment(
                serializer.instance, **serializer.validated_data
            )
        except BusinessShipmentService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=VendorBusinessShipmentSerializer(shipment).data
        )

    def delete(self, request, pk):
        BusinessShipmentService.delete_shipment(self.get_object())
        return api_response(True, _("Shipment configuration deleted."), None)


class VendorBusinessShipmentOptionsView(APIView):
    """The global methods a business may still choose.

    Only active shipment methods and pricing methods with a real calculator
    appear; a future database row does not become selectable before its
    implementation exists.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        shipment_methods = ShipmentMethod.objects.filter(
            is_active=True
        ).order_by("id")
        pricing_methods = ShipmentPricingMethod.objects.filter(
            is_active=True,
            code__in=ShipmentPricingService.supported_codes(),
        ).order_by("id")
        return api_response(
            data={
                "shipment_methods": ShipmentMethodSummarySerializer(
                    shipment_methods, many=True
                ).data,
                "pricing_methods": ShipmentPricingMethodSummarySerializer(
                    pricing_methods, many=True
                ).data,
            }
        )


class VendorBusinessServiceModeOptionsView(APIView):
    """The globally active service modes a business profile may enable."""

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        modes = BusinessServiceModeService.available_modes()
        return api_response(
            data=BusinessServiceModeSummarySerializer(modes, many=True).data
        )


class VendorBusinessServiceModeListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            return api_response(data=[])
        configurations = BusinessServiceModeService.list_configurations(business)
        return api_response(
            data=VendorBusinessServiceModeSerializer(
                configurations, many=True
            ).data
        )

    def post(self, request):
        business = _get_business(request)
        if not business:
            return api_response(
                False, _("Business profile not found."), status_code=400
            )
        serializer = VendorBusinessServiceModeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            configuration = BusinessServiceModeService.enable_mode(
                business, serializer.validated_data["service_mode"]
            )
        except BusinessServiceModeService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=VendorBusinessServiceModeSerializer(configuration).data,
            status_code=201,
        )


class VendorBusinessServiceModeDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_object(self):
        business = _get_business(self.request)
        if not business:
            raise NotFound("Business profile not found.")
        configuration = BusinessServiceModeService.get_configuration(
            business, self.kwargs["pk"]
        )
        if configuration is None:
            raise NotFound("Service mode configuration not found.")
        return configuration

    def get(self, request, pk):
        return api_response(
            data=VendorBusinessServiceModeSerializer(self.get_object()).data
        )

    def patch(self, request, pk):
        configuration = self.get_object()
        serializer = VendorBusinessServiceModeUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            configuration = BusinessServiceModeService.set_configuration_active(
                configuration, serializer.validated_data["is_active"]
            )
        except BusinessServiceModeService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=VendorBusinessServiceModeSerializer(configuration).data
        )


class VendorBusinessSubdomainView(APIView):
    """Retrieve or change the subdomain for the authenticated vendor's business."""

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            raise NotFound(_("Business profile not found."))

        active = BusinessSubdomainService.get_active_subdomain(business)
        eligibility = BusinessSubdomainService.check_eligibility(business)

        return api_response(
            data={
                "current_subdomain": active.subdomain if active else None,
                "status": active.status.code if active else None,
                "subdomain_id": active.id if active else None,
                "eligibility": eligibility,
            }
        )

    def post(self, request):
        business = _get_business(request)
        if not business:
            raise NotFound(_("Business profile not found."))

        serializer = VendorSubdomainChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_subdomain = serializer.validated_data["subdomain"]
        confirmed = serializer.validated_data["confirmed"]

        new_active = BusinessSubdomainService.change_subdomain(
            business=business,
            new_subdomain=new_subdomain,
            confirmed=confirmed,
        )

        return api_response(
            data=VendorBusinessSubdomainSerializer(new_active).data,
            message=_("Subdomain successfully updated."),
        )


class VendorBusinessSubdomainCheckView(APIView):
    """Check availability of a desired subdomain."""

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        serializer = VendorSubdomainCheckQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        result = BusinessSubdomainService.check_availability(
            subdomain=serializer.validated_data["subdomain"],
            current_business=business,
        )
        return api_response(data=result)


class VendorBusinessSubdomainHistoryView(APIView):
    """Retrieve full subdomain history for the authenticated vendor's business."""

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        business = _get_business(request)
        if not business:
            raise NotFound(_("Business profile not found."))

        history = BusinessSubdomainService.get_subdomain_history(business)
        return api_response(data=VendorBusinessSubdomainSerializer(history, many=True).data)

