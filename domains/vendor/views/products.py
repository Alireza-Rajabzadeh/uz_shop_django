from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.responses import api_response
from domains.business.models import BusinessProfile
from domains.catalog.api.serializers import (
    ProductDetailReadSerializer,
    ProductListSerializer,
    ProductVariantSerializer,
    ProductVariantWriteSerializer,
)
from domains.catalog.models import (
    Brand,
    Category,
    Product,
    ProductFile,
    ProductStatus,
    ProductVariants,
)
from domains.catalog.services import ProductService
from domains.files.api.serializers import FileUploadSerializer
from domains.files.services import FileService
from domains.inventory.services import InventoryService
from domains.marketplace.models import BusinessOffer
from domains.marketplace.models.offer_price_history import SOURCE_VENDOR
from domains.marketplace.services import MarketplacePricingService
from domains.packages.permissions import RequiresShopProducts
from domains.vendor.auth import VendorJWTAuthentication
from domains.vendor.services.vendor_product_service import VendorProductService
from domains.vendor.serializers.products import (
    VendorProductSimilarSerializer,
    VendorProductListSerializer,
    VendorProductDetailSerializer,
)


product_service = ProductService()
file_service = FileService()
inventory_service = InventoryService()
vendor_product_service = VendorProductService()


def _category_subtree_ids(category_ids):
    """Every category in the subtrees rooted at ``category_ids``.

    A business registers root categories, but products are filed under any
    descendant. Expanding the roots once keeps product scoping, submission
    authorization, and the filter picker on the same set.
    """
    roots = {category_id for category_id in category_ids if category_id}
    if not roots:
        return []

    children = {}
    for category_id, parent_id in Category.objects.values_list("id", "parent_id"):
        children.setdefault(parent_id, []).append(category_id)

    expanded = set()
    stack = list(roots)
    while stack:
        current = stack.pop()
        if current in expanded:
            continue
        expanded.add(current)
        stack.extend(children.get(current, ()))
    return list(expanded)


def _get_business_category_ids(vendor):
    business = BusinessProfile.objects.filter(vendor=vendor).first()
    if not business:
        return None, []
    root_ids = business.categories.values_list("category_id", flat=True)
    return business, _category_subtree_ids(root_ids)


def _parse_product_ids(values):
    ids = []
    for value in values:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            continue
        if parsed > 0 and parsed not in ids:
            ids.append(parsed)
    return ids


def _get_vendor_product(product_id, category_ids):
    # `get_object_or_404` with a multi-valued category join raises
    # MultipleObjectsReturned when the product has more than one category in
    # scope, so resolve one distinct row explicitly.
    product = (
        Product.objects.filter(
            id=product_id, categories__id__in=category_ids
        )
        .distinct()
        .first()
    )
    if product is None:
        raise NotFound(_("Product not found."))
    return product


def _get_vendor_variant(variant_id, category_ids, vendor):
    """Resolve a variant the requesting vendor is allowed to see and manage."""
    from rest_framework.exceptions import NotFound

    # `status` is load-bearing for the review gate, so it rides along instead
    # of costing a query per request.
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
        Product.objects.filter(categories__id__in=category_ids).values_list("id", flat=True)
    )
    if variant.product_id not in product_ids:
        raise NotFound(_("Variant not found."))
    # Another vendor's unconfirmed draft is not this vendor's to read, so it
    # reports as missing rather than forbidden.
    if not vendor_product_service.can_vendor_read_variant(variant, vendor):
        raise NotFound(_("Variant not found."))
    return variant


# ─────────────────────── Filter Options ───────────────────────


class VendorProductFilterOptionsView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request):
        business, category_ids = _get_business_category_ids(request.user)
        if not business:
            return api_response(data={"categories": [], "brands": [], "statuses": []})

        category_rows = list(
            Category.objects.filter(id__in=category_ids)
            .select_related("parent")
            .order_by("name")
        )
        categories_by_id = {category.id: category for category in category_rows}

        def category_path(category):
            names = []
            seen = set()
            node = category
            while node is not None and node.id not in seen:
                seen.add(node.id)
                names.append(node.fa_name or node.name)
                node = categories_by_id.get(node.parent_id)
            return " / ".join(reversed(names))

        categories = [
            {
                "id": category.id,
                "name": category.name,
                "fa_name": category.fa_name,
                "slug": category.slug,
                # The picker renders this so a child is distinguishable from a
                # same-named category under another parent.
                "path": category_path(category),
            }
            for category in category_rows
        ]

        brand_ids = (
            Product.objects.filter(categories__id__in=category_ids)
            .values_list("brand_id", flat=True)
            .distinct()
        )
        brands = list(
            Brand.objects.filter(id__in=brand_ids)
            .order_by("name")
            .values("id", "name", "fa_name", "slug")
        )

        statuses = list(
            ProductStatus.objects.order_by("name").values("id", "name")
        )

        return api_response(data={
            "categories": categories,
            "brands": brands,
            "statuses": statuses,
        })


# ─────────────────────── Product List / Detail ───────────────────────


class VendorProductListView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(data={"count": 0, "next": None, "previous": None, "results": []})

        name = request.query_params.get("name")
        category_id = request.query_params.get("category_id")
        brand_id = request.query_params.get("brand_id")
        status_id = request.query_params.get("status_id")
        search = request.query_params.get("search")
        ordering = request.query_params.get("ordering")
        ids = _parse_product_ids(request.query_params.getlist("ids"))

        # A selected parent must include the products filed under its
        # descendants; a selected child narrows to that child. Intersecting
        # with the business subtree keeps another seller's category out.
        scope_ids = set(category_ids)
        if category_id:
            parsed_ids = _parse_product_ids([category_id])
            if not parsed_ids:
                return api_response(data={"count": 0, "next": None, "previous": None, "results": []})
            scope_ids &= set(_category_subtree_ids(parsed_ids))
            if not scope_ids:
                return api_response(data={"count": 0, "next": None, "previous": None, "results": []})

        products = product_service.search_products(
            ordering=ordering,
            categories__id__in=list(scope_ids),
            **({"id__in": ids} if ids else {}),
            **({"name": name} if name else {}),
            **({"brand_id": brand_id} if brand_id else {}),
            **({"status_id": status_id} if status_id else {}),
            **({"search": search} if search else {}),
        ).annotate(
            created_by_me=vendor_product_service.get_created_by_me_annotation(request.user),
        )

        from rest_framework.pagination import PageNumberPagination

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(products, request, view=self)
        serializer = VendorProductListSerializer(page, many=True)
        return api_response(data=paginator.get_paginated_response(serializer.data).data)


class VendorProductDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request, id):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        product = _get_vendor_product(id, category_ids)
        serialized = VendorProductDetailSerializer(
            product, context={"vendor": request.user}
        ).data
        serialized["created_by_me"] = product.created_by_vendor_id == request.user.pk
        return api_response(data=serialized)


# ─────────────────────── Product Creation Flow ───────────────────────


class VendorProductSimilarSearchView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request):
        name = request.query_params.get("name", "").strip()
        if not name:
            return api_response(False, "Product name is required.", status_code=400)

        category_ids_raw = request.query_params.getlist("category_ids")
        category_ids = None
        if category_ids_raw:
            category_ids = []
            for raw_id in category_ids_raw:
                for part in raw_id.split(","):
                    part = part.strip()
                    if part:
                        try:
                            category_ids.append(int(part))
                        except ValueError:
                            pass
            if not category_ids:
                category_ids = None

        results = vendor_product_service.find_similar_products(
            name=name,
            category_ids=category_ids,
        )
        serializer = VendorProductSimilarSerializer(results, many=True)
        return api_response(data=serializer.data)


# ─────────────────────── Product Form Options ───────────────────────


class VendorProductFormOptionsView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(data={"categories": [], "brands": []})

        categories = list(
            Category.objects.filter(id__in=category_ids)
            .select_related("parent")
            .order_by("name")
        )
        category_map = {category.id: category for category in categories}
        category_options = []
        for category in categories:
            path = [category.name]
            parent_id = category.parent_id
            seen = {category.id}
            while parent_id and parent_id not in seen:
                seen.add(parent_id)
                parent = category_map.get(parent_id)
                if not parent:
                    break
                path.append(parent.name)
                parent_id = parent.parent_id
            category_options.append({
                "id": category.id,
                "name": category.name,
                "fa_name": category.fa_name,
                "slug": category.slug,
                "path": " / ".join(reversed(path)),
            })

        brand_ids = (
            Product.objects.filter(categories__id__in=category_ids)
            .values_list("brand_id", flat=True)
            .distinct()
        )
        brands = list(
            Brand.objects.filter(id__in=brand_ids)
            .order_by("name")
            .values("id", "name", "fa_name", "slug")
        )

        return api_response(data={"categories": category_options, "brands": brands})


class VendorProductDetailDefinitionsView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(data=[])

        raw_ids = request.query_params.getlist("category_ids")
        requested_ids = [
            item
            for raw_id in raw_ids
            for item in raw_id.split(",")
            if item
        ]
        if requested_ids:
            valid_ids = [int(cid) for cid in requested_ids if int(cid) in category_ids]
        else:
            valid_ids = category_ids

        from domains.catalog.models import Category

        categories = Category.objects.filter(id__in=valid_ids)
        details, category_ids_by_detail = product_service.get_detail_definitions(categories)
        return api_response(data=[
            {
                "id": detail.id,
                "name": detail.name,
                "type": detail.type,
                "required": detail.required,
                "filterable": detail.filterable,
                "options": [
                    option.strip()
                    for option in detail.options.split(",")
                    if option.strip()
                ],
                "category_ids": category_ids_by_detail.get(detail.id, []),
            }
            for detail in details
        ])


# ─────────────────────── Product Files ───────────────────────


class VendorFileUploadView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        business = BusinessProfile.objects.filter(vendor=request.user).first()
        tenant_business = getattr(request, "business", None)
        if tenant_business is not None and (
            business is None or business.id != tenant_business.id
        ):
            raise NotFound(_("Business profile not found."))
        if business is None:
            raise NotFound(_("Business profile not found."))

        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            file_obj = file_service.vendor_upload(
                values["file"],
                business=business,
                creator=request.user,
                asset_type="product",
                storage_alias=values["storage_alias"],
                metadata=values["metadata"],
            )
        except FileService.Error as exc:
            raise ValidationError(str(exc)) from exc
        return api_response(
            True, "File uploaded.",
            {"id": str(file_obj.id), "url": file_service.url(file_obj)},
            status_code=201,
        )


# ─────────────────────── Product Variants ───────────────────────


class VendorProductVariantListCreateView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request, product_id):
        business, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(data=[])
        product = _get_vendor_product(product_id, category_ids)
        variants = list(
            vendor_product_service.visible_variants(
                product_service.list_product_variants(
                    product,
                    search=request.query_params.get("search", "").strip() or None,
                ),
                request.user,
            )
        )
        rows = ProductVariantSerializer(variants, many=True).data
        # Pricing lives on BusinessOffer and stock lives on the business's own
        # Inventory rows, so neither can come from the shared catalog
        # serializer: one offer query, then one stock lookup per row. The
        # edit gate is attached here too, so the panel hides the button from
        # the same value the PATCH below enforces.
        offers = {
            offer.variant_id: offer
            for offer in BusinessOffer.objects.filter(
                business=business, variant__in=variants
            )
        }
        for row, variant in zip(rows, variants):
            row["editable"] = vendor_product_service.can_vendor_edit_variant(
                variant, request.user
            )
            offer = offers.get(variant.id)
            row["price"] = str(offer.price) if offer and offer.price is not None else None
            row["discount_type"] = offer.discount_type if offer else None
            row["discount_value"] = (
                str(offer.discount_value)
                if offer and offer.discount_value is not None
                else None
            )
            # Overwrites the unscoped counts the serializer already computed.
            row.update(inventory_service.get_stock_snapshot(variant, business=business))
        return api_response(data=rows)

    def post(self, request, product_id):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        product = _get_vendor_product(product_id, category_ids)
        # Level one runs before the payload: no variant is added to a product
        # that is not activated.
        if not vendor_product_service.can_manage_variants(product):
            raise PermissionDenied(
                _("This product must be active before its variants can be "
                  "added or managed.")
            )
        serializer = ProductVariantWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            variant = vendor_product_service.create_vendor_variant(
                request.user, product, **serializer.validated_data
            )
        except ProductService.ValidationError as exc:
            raise ValidationError(exc.errors) from exc
        result = ProductVariantSerializer(variant).data
        result["editable"] = vendor_product_service.can_vendor_edit_variant(
            variant, request.user
        )
        return api_response(True, "Variant added.", result, status_code=201)


class VendorProductVariantFormOptionsView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def get(self, request, product_id):
        business, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        product = _get_vendor_product(product_id, category_ids)
        try:
            # Defaults are unique per business, so a global lookup breaks as
            # soon as a second business owns a default warehouse. Reaching this
            # point already proves the business exists (an absent one returns
            # an empty category list above).
            warehouse = inventory_service.get_default_warehouse(business=business)
        except InventoryService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc
        return api_response(data={
            "product": {
                "id": product.id,
                "name": product.name,
                "category": (lambda c: c.id if c else None)(product.categories.order_by("id").first()),
                "category_name": (lambda c: c.name if c else None)(product.categories.order_by("id").first()),
                # Level one: the panel disables add and edit while the product
                # itself is not activated, so the button never hides a 403.
                "can_manage_variants": vendor_product_service.can_manage_variants(product),
            },
            # Inventory type options (normal / serialized) for the stock type
            # selector. Cost strategies belong to pricing and are served by
            # the pricing options endpoint, not the variant form.
            "inventory_strategies": inventory_service.get_inventory_types(),
            "default_warehouse": inventory_service.serialize_warehouse(warehouse),
            "attributes": product_service.get_variant_form_options(
                product, request.query_params.get("search")
            ),
        })


class VendorProductVariantDetailView(APIView):
    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    # Vendor-writable variant fields. Status and vendor ownership are not
    # vendor-writable; pricing fields are handled separately via _sync_business_offer.
    VARIANT_WRITABLE_FIELDS = ("selections", "inventory", "serial_items", "inventory_submitted")

    # Fields that belong to BusinessOffer instead of the variant row.
    OFFER_FIELDS = (
        "price",
        "discount_type",
        "discount_value",
        "cost_strategy",
        "expected_profit_percentage",
    )

    def _get_vendor_variant(self, variant_id, category_ids, vendor):
        return _get_vendor_variant(variant_id, category_ids, vendor)

    def _sanitize_offer_payload(self, request_data):
        # price/discount may be explicitly cleared with a blank value; the two
        # strategy columns are NOT NULL, so a blank means "leave unchanged"
        # rather than "write null".
        offer_payload = {}
        for key in sorted(self.OFFER_FIELDS):
            if key not in request_data:
                continue
            value = request_data.get(key)
            if value in ("", None) and key in ("cost_strategy", "expected_profit_percentage"):
                continue
            if value == "":
                value = None
            offer_payload[key] = value
        return offer_payload

    def _sync_business_offer(self, business, variant, payload, *, source):
        if not payload:
            return None
        cleaned = {
            key: (None if value in ("", None) else value)
            for key, value in payload.items()
        }
        offer = BusinessOffer.objects.filter(business=business, variant=variant).first()
        has_write = any(value is not None for value in cleaned.values())
        if offer is None and not has_write:
            return None

        values = {"business": business, "variant": variant}
        price = cleaned.get("price")
        if price is not None:
            values["price"] = Decimal(str(price))
        if "discount_type" in cleaned:
            # An explicit None clears the discount instead of keeping the old one.
            values["discount_type"] = cleaned["discount_type"]
        if "discount_value" in cleaned:
            raw_value = cleaned["discount_value"]
            values["discount_value"] = (
                Decimal(str(raw_value)) if raw_value is not None else None
            )
        if "cost_strategy" in cleaned:
            values["cost_strategy"] = cleaned["cost_strategy"]
        if "expected_profit_percentage" in cleaned:
            # Request bodies carry strings; the pricing service compares the
            # value numerically, so coerce it before it reaches validation.
            try:
                values["expected_profit_percentage"] = Decimal(
                    str(cleaned["expected_profit_percentage"])
                )
            except (InvalidOperation, ValueError) as exc:
                raise ValidationError({
                    "expected_profit_percentage": "A valid number is required."
                }) from exc

        try:
            if offer is None:
                # A brand-new offer is always a draft. Listing the variant on
                # the marketplace is an explicit vendor action, never a side
                # effect of writing a price.
                return MarketplacePricingService.create_offer(
                    _source=source,
                    is_active=False,
                    **values,
                )
            return MarketplacePricingService.update_offer(offer, _source=source, **values)
        except MarketplacePricingService.ValidationError as exc:
            # The pricing service owns these messages; map them to a 400 so the
            # caller gets `errors.details` instead of an unhandled 500 trace.
            raise ValidationError(exc.errors) from exc

    def get(self, request, variant_id):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        variant = self._get_vendor_variant(variant_id, category_ids, request.user)
        variant_data = ProductVariantSerializer(variant).data

        business = BusinessProfile.objects.filter(vendor=request.user).first()
        offer = None
        if business:
            # Any offer, active or not. A deactivated offer is a normal working
            # state (the gate for switching inventory type), so it must stay
            # visible and editable instead of the pricing block vanishing.
            offer = BusinessOffer.objects.filter(
                business=business,
                variant=variant,
            ).first()

        if offer is None:
            offer_status = "none"
        elif offer.is_active:
            offer_status = "active"
        else:
            offer_status = "inactive"

        can_change_type, type_change_reason = inventory_service.inventory_type_change_gate(
            variant, business
        )

        return api_response(data={
            **variant_data,
            "editable": vendor_product_service.can_vendor_edit_variant(
                variant, request.user
            ),
            "awaiting_confirmation": (
                vendor_product_service.is_variant_awaiting_confirmation(variant)
            ),
            "product": {
                "id": variant.product_id,
                "name": variant.product.name,
                # The catalog gate the storefront actually applies. A variant
                # can be active (and even listed) while its product is pending
                # admin review, so the panel has to show this too.
                "status": variant.product.status_id,
                "status_name": (
                    variant.product.status.name
                    if variant.product.status_id
                    else None
                ),
                "category_name": variant.product.categories.first().name if variant.product.categories.exists() else None,
                "category_fa_name": variant.product.categories.first().fa_name if variant.product.categories.exists() else None,
            },
            "pricing": {
                "price": str(offer.price) if offer else "0",
                "discount_type": offer.discount_type if offer else None,
                "discount_value": (
                    str(offer.discount_value)
                    if offer and offer.discount_value is not None
                    else None
                ),
            } if offer else None,
            "marketplace_offer_status": offer_status,
            "can_change_inventory_type": can_change_type,
            "change_inventory_type_reason": type_change_reason,
        })

    def patch(self, request, variant_id):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        variant = self._get_vendor_variant(variant_id, category_ids, request.user)
        # Both levels are checked before the business lookup and before the
        # payload: an active product, and a variant that is either its
        # creator's pending draft or an active row.
        vendor_product_service.assert_variant_detail_manageable(variant)
        business = BusinessProfile.objects.filter(vendor=request.user).first()
        if not business:
            return api_response(False, _("Business profile not found."), status_code=404)

        if vendor_product_service.is_variant_awaiting_confirmation(variant):
            # Selections stay writable while the variant waits: that is the
            # definition its creator is still shaping. Price and stock are
            # exactly what admin review withholds, so a payload carrying
            # either is refused rather than silently dropped.
            blocked = [
                key
                for key in (*self.OFFER_FIELDS, "inventory", "serial_items")
                if key in request.data
            ]
            if blocked:
                raise PermissionDenied(
                    _("This variant is waiting for admin confirmation.")
                )

        offer_payload = self._sanitize_offer_payload(request.data)
        # Offer keys are stripped unconditionally: a blank strategy value that
        # sanitized to "leave unchanged" must not fall through to the closed
        # variant serializer and get rejected as an unknown field.
        data = request.data.copy()
        for key in self.OFFER_FIELDS:
            data.pop(key, None)

        serializer = ProductVariantWriteSerializer(variant, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        variant_payload = {
            key: value
            for key, value in serializer.validated_data.items()
            if key in self.VARIANT_WRITABLE_FIELDS
        }
        try:
            variant = product_service.update_variant(
                variant,
                business=business,
                **variant_payload,
            )
        except ProductService.ValidationError as exc:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(exc.errors) from exc

        self._sync_business_offer(
            business, variant, offer_payload, source=SOURCE_VENDOR
        )
        result = ProductVariantSerializer(variant).data
        result["editable"] = vendor_product_service.can_vendor_edit_variant(
            variant, request.user
        )
        return api_response(data=result)


class VendorVariantMarketplaceStatusView(APIView):
    """Toggle BusinessOffer.is_active for one vendor variant.

    Vendors cannot change the catalog variant status; the marketplace offer is
    the state they own, and deactivating it is the gate for switching
    inventory type.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated, RequiresShopProducts]

    def patch(self, request, variant_id):
        _, category_ids = _get_business_category_ids(request.user)
        if not category_ids:
            return api_response(False, _("Business profile not found."), status_code=404)
        variant = _get_vendor_variant(variant_id, category_ids, request.user)
        # Listing a variant on the marketplace is downstream of review: the
        # offer must not go live while the definition it prices is unapproved,
        # and only an activated product sells at all.
        vendor_product_service.assert_variant_manageable(variant)
        business = BusinessProfile.objects.filter(vendor=request.user).first()
        if not business:
            return api_response(False, _("Business profile not found."), status_code=404)

        is_active = request.data.get("is_active")
        if not isinstance(is_active, bool):
            raise ValidationError({
                "is_active": "This field is required and must be a boolean."
            })

        offer = BusinessOffer.objects.filter(
            business=business, variant=variant
        ).first()
        if offer is None:
            raise ValidationError({
                "is_active": "Create a BusinessOffer before updating marketplace status."
            })

        if offer.is_active != is_active:
            offer.is_active = is_active
            offer.save(update_fields=["is_active"])

        return api_response(data={
            "variant_id": variant.id,
            "marketplace_offer_status": "active" if is_active else "inactive",
        })
