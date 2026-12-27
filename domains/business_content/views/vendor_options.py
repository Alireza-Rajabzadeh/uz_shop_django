from core.responses import api_response
from domains.catalog.services import CategoryService, ProductService
from .base import VendorContentBase


def serialize_product_option(product):
    return {
        "id": product.id,
        "label": product.name,
        "description": product.description or "",
    }


def serialize_category_option(category):
    data = {
        "id": category.id,
        "label": category.fa_name or category.name,
    }
    if category.parent:
        data["description"] = category.parent.fa_name or category.parent.name
    if category.logo:
        data["image"] = category.logo
    return data


class VendorCatalogOptionView(VendorContentBase):
    """Picker options for the component editor, scoped to the caller's catalog.

    Products and categories are filtered to the categories the vendor's own
    business is registered under, so the editor never offers a product the
    storefront cannot sell.
    """

    serializer_fn = None

    def queryset(self, business, search):
        raise NotImplementedError

    def get(self, request, **kwargs):
        business = self.get_business(request)
        search = request.query_params.get("search", "").strip()
        data = self.paginate_queryset(self.queryset(business, search))
        data["results"] = [self.serializer_fn(item) for item in data["results"]]
        return api_response(data=data)


class VendorProductOptionView(VendorCatalogOptionView):
    serializer_fn = staticmethod(serialize_product_option)

    def queryset(self, business, search):
        category_ids = business.categories.values_list("category_id", flat=True)
        return (
            ProductService()
            .content_selector_options(search)
            .filter(categories__id__in=category_ids)
            .distinct()
        )


class VendorCategoryOptionView(VendorCatalogOptionView):
    serializer_fn = staticmethod(serialize_category_option)

    def queryset(self, business, search):
        category_ids = business.categories.values_list("category_id", flat=True)
        return CategoryService().content_selector_options(search).filter(
            id__in=category_ids
        )
