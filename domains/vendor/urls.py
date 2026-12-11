from django.urls import path
from .views import (
    VendorRegister,
    VendorRegisterConfirmation,
    VendorLogin,
    VendorLoginConfirmation,
    VendorPasswordForgot,
    VendorPasswordForgotConfirmation,
    VendorPhoneConfirmationRequest,
    VendorPhoneConfirmationVerify,
    VendorMe,
    VendorChangePassword,
    VendorPreferenceView,
)
from .views.business import (
    VendorBusinessProfileView,
    VendorBusinessPhoneListCreateView,
    VendorBusinessPhoneDetailView,
    VendorBusinessPhoneReorderView,
    VendorBusinessSocialLinkListCreateView,
    VendorBusinessSocialLinkDetailView,
    VendorBusinessSocialLinkReorderView,
    VendorBusinessWorkingDayListCreateView,
    VendorBusinessWorkingDayUpsertView,
    VendorBusinessWorkingDayDetailView,
    VendorBusinessDashboardView,
    VendorBusinessOverviewView,
    VendorBusinessCategoryView,
    VendorCategorySearchView,
    VendorBusinessShipmentListCreateView,
    VendorBusinessShipmentDetailView,
    VendorBusinessShipmentOptionsView,
    VendorBusinessServiceModeListCreateView,
    VendorBusinessServiceModeDetailView,
    VendorBusinessServiceModeOptionsView,
    VendorBusinessSubdomainCheckView,
    VendorBusinessSubdomainHistoryView,
    VendorBusinessSubdomainView,
)
from .views.products import (
    VendorProductFilterOptionsView,
    VendorProductListView,
    VendorProductDetailView,
    VendorProductFormOptionsView,
    VendorProductDetailDefinitionsView,
    VendorFileUploadView,
    VendorProductVariantListCreateView,
    VendorProductVariantFormOptionsView,
    VendorProductVariantDetailView,
    VendorVariantMarketplaceStatusView,
    VendorProductSimilarSearchView,
)
from .views.product_submissions import (
    VendorProductSubmissionListView,
    VendorProductSubmissionDetailView,
    VendorProductSubmissionSubmitView,
    VendorProductSubmissionFileListCreateView,
    VendorProductSubmissionFileDetailView,
    VendorProductSubmissionFileReorderView,
)
from .views.inventory import (
    VendorVariantInventoryDetailView,
    VendorVariantInventoryRefreshView,
    VendorVariantPricingView,
    VendorVariantPricingHistoryView,
    VendorPricingStrategiesView,
    VendorSupplyCostTypesView,
    VendorVariantSupplyListView,
    VendorSupplyDetailView,
    VendorSupplyReceiveView,
    VendorWarehouseListView,
    VendorWarehouseDetailView,
    VendorInventoryOverviewView,
    VendorSupplyOverviewView,
    VendorWarehouseStatusesView,
    VendorInventoryAttributeDefinitionsView,
    VendorCountryOptionsView,
    VendorStateOptionsView,
    VendorCityOptionsView,
)
from .views.orders import (
    VendorOrderList,
    VendorOrderDetail,
    VendorOrderActions,
    VendorOrderExecuteAction,
    VendorOrderPaymentReview,
    VendorOrderReturnAction,
    VendorOrderStatusList,
)
from .views.club import (
    VendorClubMembershipView,
    VendorClubSummaryView,
    VendorClubTransactionListView,
)
from .admin_views import (
    AdminVendorList,
    AdminVendorDetail,
    AdminVendorStatusList,
)

urlpatterns = [
    path("register", VendorRegister.as_view()),
    path("register/confirmation", VendorRegisterConfirmation.as_view()),
    path("login", VendorLogin.as_view()),
    path("login/confirmation", VendorLoginConfirmation.as_view()),
    path("password/forgot", VendorPasswordForgot.as_view()),
    path(
        "password/forgot/confirmation",
        VendorPasswordForgotConfirmation.as_view(),
    ),
    path("me/phone/confirmation", VendorPhoneConfirmationRequest.as_view()),
    path(
        "me/phone/confirmation/verify",
        VendorPhoneConfirmationVerify.as_view(),
    ),
    path("me", VendorMe.as_view()),
    path("me/password", VendorChangePassword.as_view()),
    path("preferences", VendorPreferenceView.as_view()),
    path("business/profile", VendorBusinessProfileView.as_view()),
    path("business/subdomain", VendorBusinessSubdomainView.as_view()),
    path("business/subdomain/check", VendorBusinessSubdomainCheckView.as_view()),
    path("business/subdomain/history", VendorBusinessSubdomainHistoryView.as_view()),
    path("business/phones", VendorBusinessPhoneListCreateView.as_view()),
    path("business/phones/reorder", VendorBusinessPhoneReorderView.as_view()),
    path("business/phones/<int:pk>", VendorBusinessPhoneDetailView.as_view()),
    path("business/social-links", VendorBusinessSocialLinkListCreateView.as_view()),
    path("business/social-links/reorder", VendorBusinessSocialLinkReorderView.as_view()),
    path("business/social-links/<int:pk>", VendorBusinessSocialLinkDetailView.as_view()),
    path("business/working-days", VendorBusinessWorkingDayListCreateView.as_view()),
    path("business/working-days/upsert", VendorBusinessWorkingDayUpsertView.as_view()),
    path("business/working-days/<int:pk>", VendorBusinessWorkingDayDetailView.as_view()),
    path("business/dashboard", VendorBusinessDashboardView.as_view()),
    path("business/overview", VendorBusinessOverviewView.as_view()),
    path("business/categories", VendorBusinessCategoryView.as_view()),
    path("business/categories/search", VendorCategorySearchView.as_view()),
    path(
        "business/shipments/options",
        VendorBusinessShipmentOptionsView.as_view(),
    ),
    path(
        "business/shipments",
        VendorBusinessShipmentListCreateView.as_view(),
    ),
    path(
        "business/shipments/<int:pk>",
        VendorBusinessShipmentDetailView.as_view(),
    ),
    path(
        "business/service-modes/options",
        VendorBusinessServiceModeOptionsView.as_view(),
    ),
    path(
        "business/service-modes",
        VendorBusinessServiceModeListCreateView.as_view(),
    ),
    path(
        "business/service-modes/<int:pk>",
        VendorBusinessServiceModeDetailView.as_view(),
    ),
    # Products
    path("products", VendorProductListView.as_view()),
    path("products/similar", VendorProductSimilarSearchView.as_view()),
    path("products/<int:id>", VendorProductDetailView.as_view()),
    path("products/<int:product_id>/variants", VendorProductVariantListCreateView.as_view()),
    path("products/<int:product_id>/variant-form-options", VendorProductVariantFormOptionsView.as_view()),
    path("products/<int:product_id>/detail-definitions", VendorProductDetailDefinitionsView.as_view()),
    # Product submissions: vendor drafts staged for admin confirmation
    path("product-submissions", VendorProductSubmissionListView.as_view()),
    path(
        "product-submissions/<int:id>",
        VendorProductSubmissionDetailView.as_view(),
    ),
    path(
        "product-submissions/<int:id>/submit",
        VendorProductSubmissionSubmitView.as_view(),
    ),
    path(
        "product-submissions/<int:submission_id>/files",
        VendorProductSubmissionFileListCreateView.as_view(),
    ),
    path(
        "product-submissions/<int:submission_id>/files/reorder",
        VendorProductSubmissionFileReorderView.as_view(),
    ),
    path(
        "product-submissions/<int:submission_id>/files/<int:relation_id>",
        VendorProductSubmissionFileDetailView.as_view(),
    ),
    # Product filter/form options
    path("product-filter-options", VendorProductFilterOptionsView.as_view()),
    path("product-form-options", VendorProductFormOptionsView.as_view()),
    # Standalone variant endpoints
    path("variants/<int:variant_id>", VendorProductVariantDetailView.as_view()),
    path("variants/<int:variant_id>/marketplace-status", VendorVariantMarketplaceStatusView.as_view()),
    path("variants/<int:variant_id>/inventory", VendorVariantInventoryDetailView.as_view()),
    path("variants/<int:variant_id>/inventory/refresh", VendorVariantInventoryRefreshView.as_view()),
    path("variants/<int:variant_id>/pricing", VendorVariantPricingView.as_view()),
    path("variants/<int:variant_id>/pricing/history", VendorVariantPricingHistoryView.as_view()),
    path("variants/<int:variant_id>/supplies", VendorVariantSupplyListView.as_view()),
    # Inventory lookups
    path("inventory/overview", VendorInventoryOverviewView.as_view()),
    path("pricing-strategies", VendorPricingStrategiesView.as_view()),
    path("supply-cost-types", VendorSupplyCostTypesView.as_view()),
    path("warehouse-statuses", VendorWarehouseStatusesView.as_view()),
    path(
        "inventory/attribute-definitions",
        VendorInventoryAttributeDefinitionsView.as_view(),
    ),
    path("warehouses", VendorWarehouseListView.as_view()),
    path("warehouses/<int:warehouse_id>", VendorWarehouseDetailView.as_view()),
    # Location options
    path("location-options/countries", VendorCountryOptionsView.as_view()),
    path("location-options/states", VendorStateOptionsView.as_view()),
    path("location-options/cities", VendorCityOptionsView.as_view()),
    # Supply CRUD
    path("supplies/overview", VendorSupplyOverviewView.as_view()),
    path("supplies/<int:supply_id>", VendorSupplyDetailView.as_view()),
    path("supplies/<int:supply_id>/receive", VendorSupplyReceiveView.as_view()),
    # Marketplace orders, scoped to this vendor's business
    path("orders", VendorOrderList.as_view()),
    path("orders/statuses", VendorOrderStatusList.as_view()),
    path("orders/<int:order_id>", VendorOrderDetail.as_view()),
    path("orders/<int:order_id>/actions", VendorOrderActions.as_view()),
    path(
        "orders/<int:order_id>/actions/<str:action_code>",
        VendorOrderExecuteAction.as_view(),
    ),
    path(
        "orders/<int:order_id>/returns/<int:return_request_id>/actions/<str:action_code>",
        VendorOrderReturnAction.as_view(),
    ),
    # The seller receives the transfer, so the seller decides on it.
    path(
        "orders/<int:order_id>/payments/<int:payment_id>/<str:decision>",
        VendorOrderPaymentReview.as_view(),
    ),
    # Vendor club: the seller's own membership, summary, and point ledger
    path("club/membership", VendorClubMembershipView.as_view()),
    path("club/summary", VendorClubSummaryView.as_view()),
    path("club/transactions", VendorClubTransactionListView.as_view()),
    # File upload
    path("files/upload", VendorFileUploadView.as_view()),
    # Admin vendor management
    path("vendors", AdminVendorList.as_view()),
    path("vendors/<int:vendor_id>", AdminVendorDetail.as_view()),
    path("statuses", AdminVendorStatusList.as_view()),
]
