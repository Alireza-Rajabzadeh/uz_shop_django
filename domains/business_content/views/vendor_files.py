from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser

from core.responses import api_response
from domains.files.api.serializers import FileUploadSerializer
from domains.files.services import FileService
from .base import VendorContentBase


class VendorContentFileUploadView(VendorContentBase):
    """Banner upload for the content editor, filed under the caller's business."""

    parser_classes = [FormParser, MultiPartParser]

    def post(self, request, **kwargs):
        business = self.get_business(request)
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        file_service = FileService()
        try:
            file_obj = file_service.vendor_upload(
                values["file"],
                business=business,
                creator=request.user,
                asset_type="banner",
                storage_alias=values["storage_alias"],
                metadata=values["metadata"],
            )
        except FileService.Error as exc:
            raise ValidationError(str(exc)) from exc
        return api_response(
            True,
            "File uploaded.",
            {"id": str(file_obj.id), "url": file_service.url(file_obj)},
            status_code=201,
        )
