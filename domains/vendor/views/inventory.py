from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.responses import api_response
from domains.catalog.models import Product, ProductVariants, ProductFile
from domains.catalog.services.variant_service import VariantService
from domains.files.services.file_service import FileService
from domains.inventory.api.serializers import (
    InventoryAttributeDefinitionSerializer,
    InventoryAttributeDefinitionWriteSerializer,
    InventoryVariantDetailSerializer,
    PricingStrategyOptionSerializer,
    SupplyCostTypeOptionSerializer,
    SupplyDetailSerializer,
    SupplyListSerializer,
    SupplyReceiveSerializer,
    SupplyWriteSerializer,
    VariantPricingOverviewSerializer,
    VariantPricingQuerySerializer,
    VariantPricingWriteSerializer,
    VariantPriceHistorySerializer,
)
from domains.inventory.enums.InventorySupplyCostTypeEnum import InventorySupplyCostTypeEnum
from domains.inventory.services.inventory_attribute_service import InventoryAttributeService
from domains.inventory.services.inventory_pricing_service import InventoryPricingService
from domains.inventory.services.inventory_service import InventoryService
from domains.inventory.services.inventory_supply_service import InventorySupplyService
from domains.location.api.options import (
    CountryFilterSerializer,
    CountryOptionSerializer,
    StateFilterSerializer,
    StateOptionSerializer,
    CityOptionSerializer,
)
from domains.location.models import City, Country, State
from domains.marketplace.api.serializers import (
    OfferPriceHistoryQuerySerializer,
    OfferPriceHistorySerializer,
)
from domains.marketplace.models import BusinessOffer
from domains.marketplace.models.offer_price_history import SOURCE_VENDOR
from domains.marketplace.services import MarketplacePricingService
from domains.packages.exceptions import require_capacity
from domains.vendor.auth import VendorJWTAuthentication
from domains.vendor.services.vendor_product_service import VendorProductService
from domains.vendor.views.products import _get_business_category_ids



inventory_service = InventoryService()
pricing_service = InventoryPricingService()
supply_service = InventorySupplyService()


class VendorInventoryAPIView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _get_business_context(self, request):
        business, category_ids = _get_business_category_ids(request.user)
        if not business:
            raise NotFound(_("Business profile not found."))
        return business, category_ids

    def _get_business(self, request):
        business, _ = self._get_business_context(request)
        return business

    def _get_vendor_variant(self, variant_id, business, category_ids):
        # `product__status` rides along because every write on this variant
        # checks that the product is active first.
        variant = (
            ProductVariants.objects.select_related(
                "product", "product__status", "status"
            )
            .filter(id=variant_id)
            .first()
        )
        if variant is None:
            raise NotFound(_("Variant not found."))
        product_ids = set(
            Product.objects.filter(
                categories__id__in=category_ids
            ).values_list("id", flat=True)
        )
        if variant.product_id not in product_ids:
            raise NotFound(_("Variant not found."))
        # `_get_business` resolved this business from the requester, so
        # `business.vendor` is the caller. Another vendor's unconfirmed draft
        # is not readable through these endpoints either.
        if not VendorProductService.can_vendor_read_variant(variant, business.vendor):
            raise NotFound(_("Variant not found."))
        return variant


class VendorVariantInventoryDetailView(VendorInventoryAPIView):
    def get(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        details = inventory_service.get_variant_details(variant, business=business)
        return api_response(data=InventoryVariantDetailSerializer(details).data)


class VendorVariantInventoryRefreshView(VendorInventoryAPIView):
    def post(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        VendorProductService.assert_variant_manageable(variant)
        try:
            inventory_service.refresh_variant_inventory(
                variant=variant,
                business=business,
            )
            details = inventory_service.get_variant_details(variant, business=business)
        except InventoryService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(data=InventoryVariantDetailSerializer(details).data)


class VendorVariantPricingView(VendorInventoryAPIView):
    def get(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        # Optional query params are unsaved overrides, so the vendor can
        # calculate a price from supplies before any configuration is stored.
        query = VariantPricingQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        overview = pricing_service.get_variant_pricing_overview(
            variant, business=business, **query.validated_data
        )
        return api_response(data=VariantPricingOverviewSerializer(overview).data)

    def patch(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        VendorProductService.assert_variant_manageable(variant)
        serializer = VariantPricingWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            pricing_service.update_variant_pricing(
                variant,
                business=business,
                source=SOURCE_VENDOR,
                **serializer.validated_data,
            )
        except InventoryPricingService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        overview = pricing_service.get_variant_pricing_overview(
            variant, business=business
        )
        return api_response(data=VariantPricingOverviewSerializer(overview).data)


class VendorVariantPricingHistoryView(VendorInventoryAPIView):
    def get(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        query = OfferPriceHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        history = MarketplacePricingService.get_price_history(
            variant,
            business=business,
            limit=None,
            start_date=query.validated_data.get("start_date"),
            end_date=query.validated_data.get("end_date"),
        )
        return api_response(
            data=OfferPriceHistorySerializer(history, many=True).data
        )


class VendorPricingStrategiesView(VendorInventoryAPIView):
    def get(self, request):
        return api_response(
            data=PricingStrategyOptionSerializer(pricing_service.get_strategies(), many=True).data
        )


class VendorSupplyCostTypesView(VendorInventoryAPIView):
    def get(self, request):
        options = [
            {"code": member.value, "name": member.name.capitalize()}
            for member in InventorySupplyCostTypeEnum
        ]
        return api_response(
            data=SupplyCostTypeOptionSerializer(options, many=True).data
        )


class VendorWarehouseStatusesView(VendorInventoryAPIView):
    def get(self, request):
        from domains.inventory.models import WarehouseStatus
        statuses = WarehouseStatus.objects.all().order_by("id")
        data = [{"id": s.id, "name": s.name} for s in statuses]
        return api_response(data=data)


class VendorInventoryAttributeDefinitionsView(VendorInventoryAPIView):
    """List global plus own attribute definitions, or insert a missing one.

    The serialized-unit flow offers every definition the vendor may use:
    shared reference data (``business IS NULL``) and the rows this vendor
    created. A vendor that cannot find an attribute inserts it here, which
    only ever creates a row owned by its own business.
    """

    def get(self, request):
        business = self._get_business(request)
        definitions = InventoryAttributeService.list_definitions(business)
        return api_response(
            data=InventoryAttributeDefinitionSerializer(definitions, many=True).data
        )

    def post(self, request):
        business = self._get_business(request)
        serializer = InventoryAttributeDefinitionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        try:
            definition = InventoryAttributeService.create_definition(
                business,
                name=payload["name"],
                fa_title=payload.get("fa_title", ""),
                code=payload.get("code", ""),
                attr_type=payload.get("type"),
            )
        except InventoryAttributeService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=InventoryAttributeDefinitionSerializer(definition).data,
            status_code=201,
        )


class VendorVariantSupplyListView(VendorInventoryAPIView):
    def get(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        supplies = supply_service.search_supplies(
            business_id=business.id,
            variant_id=variant.id,
        )
        rows = [supply_service.serialize_supply_row(item) for item in supplies]
        return api_response(data=SupplyListSerializer(rows, many=True).data)

    def post(self, request, variant_id):
        business, category_ids = self._get_business_context(request)
        variant = self._get_vendor_variant(variant_id, business, category_ids)
        VendorProductService.assert_variant_manageable(variant)
        data = request.data.copy()
        data["variant_id"] = variant.id
        from rest_framework.parsers import JSONParser
        serializer = SupplyWriteSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        try:
            supply = supply_service.create_supply(**serializer.validated_data)
            supply.business = business
            supply.save(update_fields=["business"])
        except InventorySupplyService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=SupplyDetailSerializer(supply_service.serialize_supply_detail(supply)).data,
        )


class VendorSupplyDetailView(VendorInventoryAPIView):
    def _get_supply(self, supply_id, business):
        supply = supply_service.get_supply(supply_id)
        if supply is None:
            from rest_framework.exceptions import NotFound
            raise NotFound(_("Supply not found."))
        if supply.business_id != business.id:
            from rest_framework.exceptions import NotFound
            raise NotFound(_("Supply not found."))
        return supply

    def get(self, request, supply_id):
        business = self._get_business(request)
        supply = self._get_supply(supply_id, business)
        return api_response(
            data=SupplyDetailSerializer(supply_service.serialize_supply_detail(supply)).data,
        )

    def patch(self, request, supply_id):
        business = self._get_business(request)
        supply = self._get_supply(supply_id, business)
        VendorProductService.assert_variant_manageable(supply.variant)
        serializer = SupplyWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            supply = supply_service.update_supply(supply, **serializer.validated_data)
        except InventorySupplyService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=SupplyDetailSerializer(supply_service.serialize_supply_detail(supply)).data,
        )

    def delete(self, request, supply_id):
        business = self._get_business(request)
        supply = self._get_supply(supply_id, business)
        VendorProductService.assert_variant_manageable(supply.variant)
        try:
            supply_service.delete_supply(supply)
        except InventorySupplyService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(data=None)


class VendorSupplyReceiveView(VendorInventoryAPIView):
    def post(self, request, supply_id):
        business = self._get_business(request)
        supply = supply_service.get_supply(supply_id)
        if supply is None:
            from rest_framework.exceptions import NotFound
            raise NotFound(_("Supply not found."))
        if supply.business_id != business.id:
            from rest_framework.exceptions import NotFound
            raise NotFound(_("Supply not found."))
        VendorProductService.assert_variant_manageable(supply.variant)
        serializer = SupplyReceiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serial_items = serializer.validated_data.get("serial_items")
        try:
            supply = supply_service.receive_supply(supply, serial_items=serial_items)
        except InventorySupplyService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(
            data=SupplyDetailSerializer(supply_service.serialize_supply_detail(supply)).data,
        )


class VendorWarehouseListView(VendorInventoryAPIView):
    def get(self, request):
        business = self._get_business(request)
        from domains.inventory.models import Warehouse
        warehouses = Warehouse.objects.filter(
            business=business
        ).order_by("-is_default", "name")
        data = [
            {
                "id": w.id,
                "code": w.code,
                "name": w.name,
                "status": w.status.name,
                "city": w.city_id,
                "city_name": w.city.name if w.city else None,
                "address": w.address,
                "is_default": w.is_default,
                "phone_numbers": w.phone_numbers,
                "postal_code": w.postal_code,
            }
            for w in warehouses
        ]
        return api_response(data=data)

    def post(self, request):
        business = self._get_business(request)
        from domains.inventory.api.serializers import WarehouseWriteSerializer
        from domains.inventory.models import Warehouse

        # One location is the baseline every business keeps, whatever its
        # tier. Only building on top of that is a package decision — the
        # feature must be granted and its `limit` not reached yet.
        current = Warehouse.objects.filter(business=business).count()
        if current:
            require_capacity(
                business, "shop.multiple_warehouses", current=current
            )

        serializer = WarehouseWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        warehouse = Warehouse.objects.create(
            business=business,
            **serializer.validated_data,
        )
        return api_response(
            data={
                "id": warehouse.id,
                "code": warehouse.code,
                "name": warehouse.name,
                "status": warehouse.status.name,
            },
        )


class VendorWarehouseDetailView(VendorInventoryAPIView):
    def patch(self, request, warehouse_id):
        business = self._get_business(request)
        from domains.inventory.models import Warehouse
        from domains.inventory.api.serializers import WarehouseWriteSerializer

        warehouse = get_object_or_404(Warehouse, id=warehouse_id, business=business)

        serializer = WarehouseWriteSerializer(warehouse, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        for attr, value in serializer.validated_data.items():
            setattr(warehouse, attr, value)
        warehouse.save()

        return api_response(
            data={
                "id": warehouse.id,
                "code": warehouse.code,
                "name": warehouse.name,
                "status": warehouse.status.name,
                "city": warehouse.city_id,
                "city_name": warehouse.city.name if warehouse.city else None,
                "address": warehouse.address,
                "is_default": warehouse.is_default,
                "phone_numbers": warehouse.phone_numbers,
                "postal_code": warehouse.postal_code,
            },
        )


class VendorInventoryOverviewView(VendorInventoryAPIView):
    def get(self, request):
        # Resolve the business and its category subtree together so the
        # expansion is not repeated.
        business, category_ids = self._get_business_context(request)

        search = request.query_params.get("search", "").strip()
        strategy = request.query_params.get("strategy", "").strip().lower()
        product_name = request.query_params.get("product_name", "").strip()
        sku = request.query_params.get("sku", "").strip()
        stock_state = request.query_params.get("stock_state", "").strip().lower()
        availability = request.query_params.get("availability", "").strip().lower()
        has_reserved = request.query_params.get("has_reserved", "").strip().lower()

        inventory_service = InventoryService()
        variant_service = VariantService()

        # A business registers root categories while its variants hang off
        # products filed under any descendant, so the inventory scope is the
        # whole subtree — the same scope the product list uses. A product-id
        # subquery avoids joining categories onto the row set (and the
        # distinct() that join required).
        variants = inventory_service.search_variants(
            business=business,
            search=search or None,
            category=None,
        ).filter(
            product_id__in=Product.objects.filter(
                categories__id__in=category_ids
            ).values("id")
        ).select_related(
            # Both statuses drive the storefront eligibility reported below,
            # so they ride along instead of costing a query per row.
            "product__status",
            "status",
        )
        if product_name:
            variants = variants.filter(product__name__icontains=product_name)
        if sku:
            variants = variants.filter(sku__icontains=sku)
        if strategy in {"normal", "serialized"}:
            variants = variants.filter(inventory_type_code=strategy)

        # The badge thresholds are the contract: nothing left at all is out,
        # and five or fewer available units is low. The filters select exactly
        # the rows the same badge labels, or a filtered list would contradict
        # the status shown on it.
        if stock_state == "out_of_stock":
            variants = variants.filter(total_item_count=0)
        elif stock_state == "low_stock":
            variants = variants.filter(
                total_item_count__gt=0, available_item_count__lte=5
            )
        elif stock_state == "in_stock":
            variants = variants.filter(
                total_item_count__gt=0, available_item_count__gt=5
            )
        if availability == "available":
            variants = variants.filter(available_item_count__gt=0)
        elif availability == "unavailable":
            variants = variants.filter(available_item_count__lte=0)
        if has_reserved == "true":
            variants = variants.filter(reserved_item_count__gt=0)
        elif has_reserved == "false":
            variants = variants.filter(reserved_item_count__lte=0)

        # The summary is computed across the whole filtered set, so the panel's
        # headline cards stay correct while the table shows one page at a time.
        summary = variants.order_by().aggregate(
            total_stock=Sum("total_item_count"),
            low_stock=Count(
                "id",
                filter=Q(
                    total_item_count__gt=0,
                    available_item_count__lte=5,
                ),
            ),
            out_of_stock=Count("id", filter=Q(total_item_count=0)),
        )
        summary["total_stock"] = summary["total_stock"] or 0

        paginator = PageNumberPagination()
        paginator.page_size_query_param = "page_size"
        paginator.max_page_size = 100
        page_variants = paginator.paginate_queryset(variants, request, view=self)

        variant_ids = [variant.id for variant in page_variants]
        offers = {
            offer.variant_id: offer
            for offer in BusinessOffer.objects.filter(
                business=business, variant_id__in=variant_ids
            )
        }

        product_ids = {v.product_id for v in page_variants}
        product_images = {}
        if product_ids:
            files = (
                ProductFile.objects.filter(
                    product_id__in=product_ids,
                    file__file_type="image",
                    file__status__name="available",
                    file__deleted_at__isnull=True,
                )
                .select_related("file", "file__status")
                .order_by("product_id", "-is_primary", "position", "id")
            )
            file_service = FileService()
            for pf in files:
                if pf.product_id not in product_images:
                    try:
                        product_images[pf.product_id] = file_service.url(pf.file)
                    except Exception:
                        product_images[pf.product_id] = None

        rows = []
        for v in page_variants:
            overview = inventory_service.serialize_variant_overview(
                v, business=business
            )
            offer = offers.get(v.id)
            discounted = variant_service.calculate_discounted_price(v, offer)
            selections = [
                {
                    "attribute_id": s.attribute_id,
                    "attribute_name": s.attribute.fa_name or s.attribute.name,
                    "option_id": s.option_id,
                    "option_name": s.option.fa_name or s.option.name,
                    "sku_code": s.option.sku_code,
                    "info": s.option.info,
                }
                for s in v.selections.all()
            ]
            variant_title = " / ".join(
                filter(None, [s["option_name"] for s in selections])
            )
            product_status = (
                v.product.status.name if v.product.status_id else None
            )
            variant_status = v.status.name if v.status_id else None
            if offer is None:
                offer_status = "none"
            else:
                offer_status = "active" if offer.is_active else "inactive"

            # The storefront gates a variant on three things: an active product,
            # an active variant, and an active offer from this business. Report
            # the blockers as codes so the panel can translate them and say why
            # a row will not appear, instead of only showing three raw statuses.
            storefront_blockers = []
            if (product_status or "").lower() != "active":
                storefront_blockers.append("product_not_active")
            if (variant_status or "").lower() != "active":
                storefront_blockers.append("variant_not_active")
            if offer is None:
                storefront_blockers.append("offer_missing")
            elif not offer.is_active:
                storefront_blockers.append("offer_inactive")

            rows.append({
                "id": v.id,
                "sku": v.sku,
                "title": variant_title or v.sku,
                "variant_title": variant_title or None,
                "product_title": v.product.name,
                "product_id": v.product.id,
                "image": product_images.get(v.product_id),
                "selections": selections,
                "total_stock": overview["total"],
                "sellable_stock": overview["sellable"],
                "available_stock": overview["available"],
                "inventory_type": overview["inventory_type"],
                "strategy": overview["strategy"]["code"],
                "price": str(offer.price) if offer else None,
                "discounted_price": str(discounted) if discounted else None,
                "product_status": product_status,
                "variant_status": variant_status,
                "offer_status": offer_status,
                "storefront_visible": not storefront_blockers,
                "storefront_blockers": storefront_blockers,
            })

        return api_response(
            data={
                "count": paginator.page.paginator.count,
                "next": paginator.get_next_link(),
                "previous": paginator.get_previous_link(),
                "results": rows,
                "summary": summary,
            }
        )


class VendorSupplyOverviewView(VendorInventoryAPIView):
    def get(self, request):
        business = self._get_business(request)
        if not business:
            return api_response(data=[])

        # Every supply the business owns, newest first — no page cap, this
        # is the panel's full supply history. The service queryset is
        # required, not a bare model query: it carries the extra_cost_total
        # annotation serialize_supply_row() reads (a raw queryset raised
        # AttributeError, so the endpoint 500'd and the page showed an
        # empty list). Scope by business_id alone — joining the business's
        # categories drops supplies whose product left a category and
        # duplicates products sitting in two of them.
        supplies = supply_service.search_supplies(business_id=business.id)

        rows = [supply_service.serialize_supply_row(item) for item in supplies]
        return api_response(data=SupplyListSerializer(rows, many=True).data)


class VendorCountryOptionsView(VendorInventoryAPIView):
    def get(self, request):
        countries = Country.objects.order_by("fa_title", "name")
        return api_response(data=CountryOptionSerializer(countries, many=True).data)


class VendorStateOptionsView(VendorInventoryAPIView):
    def get(self, request):
        query = CountryFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        states = State.objects.filter(
            country_id=query.validated_data["country_id"]
        ).order_by("fa_title", "name")
        return api_response(data=StateOptionSerializer(states, many=True).data)


class VendorCityOptionsView(VendorInventoryAPIView):
    def get(self, request):
        query = StateFilterSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        cities = City.objects.filter(
            state_id=query.validated_data["state_id"]
        ).order_by("fa_title", "name")
        return api_response(data=CityOptionSerializer(cities, many=True).data)
