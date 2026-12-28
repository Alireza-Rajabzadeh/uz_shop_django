import json
import math
from pathlib import Path

from django.utils.translation import gettext as _
from rest_framework import serializers


CONTRACTS_FILE = Path(__file__).resolve().parent / "data" / "business_content_contracts.json"
SCHEMA_VERSION = 1

ALLOWED_PROP_TYPES = {
    "string",
    "number",
    "integer",
    "boolean",
    "color",
    "object",
    "array",
    "model",
    "image",
    "link",
    "rich_text",
    "relative_link",
}
ALLOWED_MODEL_RESOURCES = {"products", "categories"}
ALLOWED_CARDINALITIES = {"one", "many"}
#: Contexts a component may declare in `allowedContexts`. A content row
#: carries exactly one context (see `SuggestionPage.Context`) and a component
#: is offered only when that context is listed here, so classifying a new
#: component is one edit to its contract rather than a change to every
#: suggestion row. `special` components are never placed in a slot; dedicated
#: UI calls them directly. Kept in step with `ContentContext` in the panels.
ALLOWED_CONTEXTS = {"page", "section", "footer", "special"}


def load_content_contracts():
    try:
        return json.loads(CONTRACTS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise serializers.ValidationError(
            _("The content component contract is unavailable or invalid.")
        ) from exc


def validate_contracts_payload(payload):
    if not isinstance(payload, dict) or set(payload) != {"contract_version", "components"}:
        raise serializers.ValidationError(
            _("A content contracts payload must contain only contract_version and components.")
        )
    if type(payload["contract_version"]) is not int:
        raise serializers.ValidationError(_("contract_version must be an integer."))
    if not isinstance(payload["components"], list):
        raise serializers.ValidationError(_("components must be an array."))

    definitions = {}
    for index, component in enumerate(payload["components"]):
        location = f"components[{index}]"
        if not isinstance(component, dict):
            raise serializers.ValidationError(
                _("%(location)s must be an object.") % {"location": location}
            )
        required = {"key", "name", "version", "allowedContexts", "props"}
        if set(component) - required - {"description"}:
            raise serializers.ValidationError(
                _("%(location)s must contain only key, name, version, description, allowedContexts, and props.")
                % {"location": location}
            )
        if (
            not isinstance(component.get("key"), str)
            or not component["key"].strip()
        ):
            raise serializers.ValidationError(
                _("%(location)s.key must be a non-empty string.") % {"location": location}
            )
        if not isinstance(component.get("name"), str):
            raise serializers.ValidationError(
                _("%(location)s.name must be a string.") % {"location": location}
            )
        if type(component.get("version")) is not int:
            raise serializers.ValidationError(
                _("%(location)s.version must be an integer.") % {"location": location}
            )
        key = (component["key"], component["version"])
        if key in definitions:
            raise serializers.ValidationError(
                _("Duplicate component key/version: %(key)s.")
                % {"key": f"{component['key']}@{component['version']}"}
            )
        definitions[key] = component
        _validate_allowed_contexts(
            component.get("allowedContexts"), f"{location}.allowedContexts"
        )
        _validate_props(component.get("props", {}), f"{location}.props")
    return payload


def _validate_allowed_contexts(contexts, location):
    """`allowedContexts` is required: a component must declare its placement."""
    if not isinstance(contexts, list) or not contexts:
        raise serializers.ValidationError(
            _("%(location)s must be a non-empty array.") % {"location": location}
        )
    if any(not isinstance(item, str) for item in contexts):
        raise serializers.ValidationError(
            _("%(location)s must contain only context names.") % {"location": location}
        )
    if len(set(contexts)) != len(contexts):
        raise serializers.ValidationError(
            _("%(location)s must not repeat a context.") % {"location": location}
        )
    unknown = [item for item in contexts if item not in ALLOWED_CONTEXTS]
    if unknown:
        raise serializers.ValidationError(
            _("%(location)s contains unsupported contexts: %(contexts)s.")
            % {"location": location, "contexts": ", ".join(sorted(unknown))}
        )


def _validate_props(properties, location):
    if not isinstance(properties, dict):
        raise serializers.ValidationError(
            _("%(location)s must be an object.") % {"location": location}
        )
    for name, definition in properties.items():
        _validate_prop(definition, f"{location}.{name}")


def _validate_prop(definition, location):
    if not isinstance(definition, dict):
        raise serializers.ValidationError(
            _("%(location)s must be an object.") % {"location": location}
        )
    value_type = definition.get("type")
    if value_type not in ALLOWED_PROP_TYPES:
        raise serializers.ValidationError(
            _("%(location)s uses unsupported contract type %(type)s.")
            % {"location": location, "type": repr(value_type)}
        )

    optional_booleans = {"required", "enforce_dimensions"}
    optional_numbers = {"min_items", "max_items"}
    optional_strings = {"description", "ratio"}
    optional_positive_numbers = {"width", "height"}
    for field in optional_booleans:
        if field in definition and type(definition[field]) is not bool:
            raise serializers.ValidationError(
                _("%(location)s.%(field)s must be a boolean.")
                % {"location": location, "field": field}
            )
    for field in optional_numbers:
        if field in definition and type(definition[field]) is not int:
            raise serializers.ValidationError(
                _("%(location)s.%(field)s must be an integer.")
                % {"location": location, "field": field}
            )
    for field in optional_strings:
        if field in definition and not isinstance(definition[field], str):
            raise serializers.ValidationError(
                _("%(location)s.%(field)s must be a string.")
                % {"location": location, "field": field}
            )
    for field in optional_positive_numbers:
        if field in definition and (
            type(definition[field]) is not int or definition[field] <= 0
        ):
            raise serializers.ValidationError(
                _("%(location)s.%(field)s must be a positive integer.")
                % {"location": location, "field": field}
            )
    if "enum" in definition and (
        not isinstance(definition["enum"], list)
        or not all(type(item) in {str, int} for item in definition["enum"])
    ):
        raise serializers.ValidationError(
            _("%(location)s.enum must be an array of strings or integers.")
            % {"location": location}
        )

    if value_type == "model":
        _validate_model_prop(definition, location)
    if value_type == "object":
        _validate_props(definition.get("properties", {}), f"{location}.properties")
    if value_type == "array":
        _validate_prop(definition.get("items", {}), f"{location}.items")


def _validate_model_prop(definition, location):
    cardinality = definition.get("cardinality")
    if cardinality not in ALLOWED_CARDINALITIES:
        raise serializers.ValidationError(
            _("%(location)s.cardinality must be one of %(options)s.")
            % {"location": location, "options": ", ".join(sorted(ALLOWED_CARDINALITIES))}
        )
    data_source = definition.get("data_source")
    if not isinstance(data_source, dict):
        raise serializers.ValidationError(
            _("%(location)s.data_source must be an object.") % {"location": location}
        )
    if data_source.get("resource") not in ALLOWED_MODEL_RESOURCES:
        raise serializers.ValidationError(
            _("%(location)s.data_source.resource must be one of %(options)s.")
            % {
                "location": location,
                "options": ", ".join(sorted(ALLOWED_MODEL_RESOURCES)),
            }
        )
    if data_source.get("store") != "id":
        raise serializers.ValidationError(
            _("%(location)s.data_source.store must be 'id'.") % {"location": location}
        )
    if "searchable" in data_source and type(data_source["searchable"]) is not bool:
        raise serializers.ValidationError(
            _("%(location)s.data_source.searchable must be a boolean.")
            % {"location": location}
        )


def empty_draft_content():
    contract = load_content_contracts()
    return {
        "schema_version": SCHEMA_VERSION,
        "contract_version": contract["contract_version"],
        "components": [],
    }


def validate_draft_content(value):
    if value in ({}, None):
        return empty_draft_content()
    if not isinstance(value, dict):
        raise serializers.ValidationError(_("Draft content must be an object."))

    expected_fields = {"schema_version", "contract_version", "components"}
    if set(value) != expected_fields:
        raise serializers.ValidationError(
            _("Draft content must contain only schema_version, contract_version, and components.")
        )

    contract = load_content_contracts()
    if type(value["schema_version"]) is not int or value["schema_version"] != SCHEMA_VERSION:
        raise serializers.ValidationError(
            _("schema_version must be %(version)s.") % {"version": SCHEMA_VERSION}
        )
    if (
        type(value["contract_version"]) is not int
        or value["contract_version"] != contract.get("contract_version")
    ):
        raise serializers.ValidationError(
            _("contract_version must be %(version)s.")
            % {"version": contract.get("contract_version")}
        )
    if not isinstance(value["components"], list):
        raise serializers.ValidationError(_("components must be an array."))

    definitions = {
        (component["key"], component["version"]): component
        for component in contract.get("components", [])
    }
    instance_ids = set()
    for index, component in enumerate(value["components"]):
        location = f"components[{index}]"
        if not isinstance(component, dict) or set(component) != {"id", "key", "version", "props"}:
            raise serializers.ValidationError(
                _("%(location)s must contain only id, key, version, and props.")
                % {"location": location}
            )
        if not isinstance(component["id"], str) or not component["id"].strip():
            raise serializers.ValidationError(
                _("%(location)s.id must be a non-empty string.") % {"location": location}
            )
        if component["id"] in instance_ids:
            raise serializers.ValidationError(
                _("Duplicate component id: %(id)s.") % {"id": component["id"]}
            )
        instance_ids.add(component["id"])
        if not isinstance(component["key"], str) or type(component["version"]) is not int:
            raise serializers.ValidationError(
                _("%(location)s has an invalid key or version.") % {"location": location}
            )
        definition = definitions.get((component["key"], component["version"]))
        if definition is None:
            raise serializers.ValidationError(
                _("Unknown component key/version: %(key)s.")
                % {"key": f"{component['key']}@{component['version']}"}
            )
        _validate_object(component["props"], definition.get("props", {}), f"{location}.props")
    return value


def enforce_draft_context(value, context):
    """Reject components that are not allowed in ``context``.

    ``value`` has already been through :func:`validate_draft_content`, so the
    envelope and every key/version lookup is known good — this only reads the
    component keys back out. Only the business_content domain has contexts to
    resolve a row against; the platform `content` domain does not.

    Not wired into the write path: the serializers stopped running the draft
    validators, leaving contract validation to the panels. This stays as the
    server-side floor to restore when the write path validates drafts again,
    and `tests/test_contracts.py` keeps it honest meanwhile.

    The message keeps the ``components[N]`` shape the panels already know how
    to replace with a Persian component name, and never exposes a prop path.
    """
    if not isinstance(value, dict) or not isinstance(value.get("components"), list):
        return value

    contract = load_content_contracts()
    allowed = {
        component.get("key")
        for component in contract.get("components", [])
        if context in component.get("allowedContexts", [])
    }
    for index, component in enumerate(value["components"]):
        if not isinstance(component, dict):
            continue
        if component.get("key") in allowed:
            continue
        raise serializers.ValidationError(
            _("components[%(index)s] is not available for this type of page.")
            % {"index": index}
        )
    return value


def _validate_object(value, properties, location):
    if not isinstance(value, dict):
        raise serializers.ValidationError(
            _("%(location)s must be an object.") % {"location": location}
        )
    unknown = set(value) - set(properties)
    if unknown:
        raise serializers.ValidationError(
            _("%(location)s contains unknown properties: %(properties)s.")
            % {"location": location, "properties": ", ".join(sorted(unknown))}
        )
    missing = [name for name, definition in properties.items() if definition.get("required") and name not in value]
    if missing:
        raise serializers.ValidationError(
            _("%(location)s is missing required properties: %(properties)s.")
            % {"location": location, "properties": ", ".join(sorted(missing))}
        )
    for name, item in value.items():
        if properties[name].get("required") and item in (None, "", []):
            raise serializers.ValidationError(
                _("%(location)s cannot be empty.") % {"location": f"{location}.{name}"}
            )
        _validate_value(item, properties[name], f"{location}.{name}")


def _validate_value(value, definition, location):
    value_type = definition.get("type")
    if value_type == "model":
        cardinality = definition.get("cardinality", "one")
        data_source = definition.get("data_source", {})
        if data_source.get("resource") not in {"products", "categories"}:
            raise serializers.ValidationError(
                _("%(location)s uses an unsupported model resource.") % {"location": location}
            )
        if data_source.get("store") != "id":
            raise serializers.ValidationError(
                _("%(location)s must store model IDs.") % {"location": location}
            )
        if cardinality == "many":
            valid = isinstance(value, list) and all(
                type(item) is int and item > 0 for item in value
            )
        elif cardinality == "one":
            valid = type(value) is int and value > 0
        else:
            raise serializers.ValidationError(
                _("%(location)s uses unsupported cardinality %(cardinality)s.")
                % {"location": location, "cardinality": repr(cardinality)}
            )
    elif value_type in {"string", "color", "link", "image"}:
        valid = isinstance(value, str)
    elif value_type == "relative_link":
        valid = isinstance(value, str) and value.startswith("/")
    elif value_type == "rich_text":
        valid = isinstance(value, str)
    elif value_type == "number":
        valid = type(value) in {int, float} and math.isfinite(value)
    elif value_type == "integer":
        valid = type(value) is int
    elif value_type == "boolean":
        valid = type(value) is bool
    elif value_type == "array":
        valid = isinstance(value, list)
        if valid:
            for index, item in enumerate(value):
                _validate_value(item, definition.get("items", {}), f"{location}[{index}]")
    elif value_type == "object":
        _validate_object(value, definition.get("properties", {}), location)
        valid = True
    else:
        raise serializers.ValidationError(
            _("%(location)s uses unsupported contract type %(type)s.")
            % {"location": location, "type": repr(value_type)}
        )

    if not valid:
        raise serializers.ValidationError(
            _("%(location)s must be a valid %(type)s.")
            % {"location": location, "type": value_type}
        )
    if isinstance(value, list):
        minimum = definition.get("min_items")
        maximum = definition.get("max_items")
        if minimum is not None and len(value) < minimum:
            raise serializers.ValidationError(
                _("%(location)s must contain at least %(count)s item(s).")
                % {"location": location, "count": minimum}
            )
        if maximum is not None and len(value) > maximum:
            raise serializers.ValidationError(
                _("%(location)s must contain at most %(count)s item(s).")
                % {"location": location, "count": maximum}
            )
    if "enum" in definition and value not in definition["enum"]:
        raise serializers.ValidationError(
            _("%(location)s must be one of %(options)s.")
            % {"location": location, "options": definition["enum"]}
        )
