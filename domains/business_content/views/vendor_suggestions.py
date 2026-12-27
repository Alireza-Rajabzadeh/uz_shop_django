from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from core.responses import api_response
from domains.vendor.auth import VendorJWTAuthentication
from ..models import SuggestionPage
from ..serializers.suggestion_page_serializer import SuggestionPageSerializer


class VendorSuggestionView(APIView):
    """The pages the panel offers this vendor to create.

    Suggestions are shared reference data — every vendor sees the same rows —
    so this endpoint deliberately does not resolve a business and stays
    available to a vendor that has not created one yet.
    """

    authentication_classes = [VendorJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        suggestions = SuggestionPage.objects.filter(activate=True)
        return api_response(data=SuggestionPageSerializer(suggestions, many=True).data)
