import json

from django.utils.translation import gettext as _
from core.responses import api_response
from ..contracts import CONTRACTS_FILE
from .base import VendorContentBase


def read_component_contracts():
    """``(payload, None)`` or ``(None, error_response)`` for the synced file."""
    if not CONTRACTS_FILE.exists():
        return None, api_response(
            success=False,
            message=_("content contracts file not found"),
            errors={
                "detail": _("Run sync_business_content_contracts to generate the file.")
            },
            status_code=404,
        )
    try:
        return json.loads(CONTRACTS_FILE.read_text(encoding="utf-8")), None
    except json.JSONDecodeError:
        return None, api_response(
            success=False,
            message=_("content contracts file is invalid"),
            errors={"detail": _("The contracts file could not be parsed.")},
            status_code=500,
        )


class VendorContentContractsView(VendorContentBase):
    """This domain's component vocabulary, including `allowedContexts`."""

    def get(self, request, **kwargs):
        data, error = read_component_contracts()
        return error if error is not None else api_response(data=data)
