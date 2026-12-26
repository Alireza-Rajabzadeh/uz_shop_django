from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from core.responses import api_response
from domains.business.services.business_subdomain_service import (
    BusinessSubdomainService,
)


class PublicSubdomainCheckView(APIView):
    """Public check for business subdomain availability."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        subdomain = request.query_params.get("subdomain", "")

        result = BusinessSubdomainService.check_availability(subdomain)
        return api_response(data=result)


class PublicSubdomainResolveView(APIView):
    """Public resolution of subdomain status, business, and canonical target."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        subdomain = request.query_params.get("subdomain", "")

        result = BusinessSubdomainService.resolve_subdomain(subdomain)
        return api_response(data={
            "status": result["status"],
            "subdomain": result["subdomain"],
            "canonical_subdomain": result["canonical_subdomain"],
            "business_id": result["business"].id if result["business"] else None,
            "error": result.get("error"),
        })
