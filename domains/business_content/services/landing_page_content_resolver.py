from copy import deepcopy

from domains.catalog.services.category_service import CategoryService

from ..contracts import load_content_contracts


class LandingPageContentResolver:
    """Resolves model references the panels cannot resolve themselves.

    Products are deliberately absent: content sliders store product ids and
    the panels resolve them through the storefront (`ids`) and vendor
    (`/vendor/products?ids=`) APIs. Inlining product payloads here would
    duplicate that pricing/availability logic and freeze it into the stored
    document. Only categories are still resolved server-side.
    """

    def __init__(self, loaders=None):
        if loaders is None:
            loaders = {
                "categories": lambda ids: CategoryService().get_storefront_content_items(ids),
            }
        self.loaders = loaders

    @classmethod
    def for_authoring(cls):
        return cls({
            "categories": lambda ids: CategoryService().get_authoring_content_items(ids),
        })

    @classmethod
    def for_preview(cls):
        return cls()

    def resolve(self, content):
        resolved = deepcopy(content)
        if not isinstance(resolved, dict):
            return resolved
        components = resolved.get("components")
        if not isinstance(components, list):
            return resolved

        contracts = load_content_contracts()
        definitions = {
            (component["key"], component["version"]): component
            for component in contracts.get("components", [])
        }
        references = {resource: [] for resource in self.loaders}

        for component in components:
            if not isinstance(component, dict):
                continue
            props = component.get("props")
            if not isinstance(props, dict):
                continue
            definition = definitions.get((component.get("key"), component.get("version")))
            if not definition:
                continue
            for name, prop_definition in definition.get("props", {}).items():
                if name in props:
                    self._collect_references(
                        props[name], prop_definition, references
                    )

        loaded = {}
        for resource, ids in references.items():
            unique_ids = list(dict.fromkeys(ids))
            items = self.loaders[resource](unique_ids)
            loaded[resource] = {item["id"]: item for item in items}

        for component in components:
            if not isinstance(component, dict):
                continue
            props = component.get("props")
            if not isinstance(props, dict):
                continue
            definition = definitions.get((component.get("key"), component.get("version")))
            if not definition:
                continue
            for name, prop_definition in definition.get("props", {}).items():
                if name in props:
                    props[name] = self._resolve_value(
                        props[name], prop_definition, loaded
                    )
        return resolved

    def _collect_references(self, value, definition, references):
        value_type = definition.get("type")
        if value_type == "model":
            resource = definition.get("data_source", {}).get("resource")
            if resource not in references:
                return
            values = value if definition.get("cardinality", "one") == "many" else [value]
            references[resource].extend(item for item in values if type(item) is int)
        elif value_type == "array" and isinstance(value, list):
            for item in value:
                self._collect_references(item, definition.get("items", {}), references)
        elif value_type == "object" and isinstance(value, dict):
            for name, item_definition in definition.get("properties", {}).items():
                if name in value:
                    self._collect_references(value[name], item_definition, references)

    def _resolve_value(self, value, definition, loaded):
        value_type = definition.get("type")
        if value_type == "model":
            resource = definition.get("data_source", {}).get("resource")
            if resource not in loaded:
                # A resource without a loader keeps its stored ids (products).
                return value
            items = loaded[resource]
            if definition.get("cardinality", "one") == "many":
                return [items[item] for item in value if item in items]
            return items.get(value)
        if value_type == "array" and isinstance(value, list):
            item_definition = definition.get("items", {})
            return [self._resolve_value(item, item_definition, loaded) for item in value]
        if value_type == "object" and isinstance(value, dict):
            properties = definition.get("properties", {})
            return {
                name: self._resolve_value(item, properties[name], loaded)
                if name in properties else item
                for name, item in value.items()
            }
        return value
