"""Fold registered business categories into their root category.

The vendor picker only offers root categories, but the taxonomy later grew
parents above rows that were registered while they were still roots. Those
rows are invisible in the root-only picker (and in the root-level storefront
queries) while the dashboard still counts them. Resolve every registration to
its root and keep one row per ``(business, root)``.
"""

from django.db import migrations


def normalize_roots(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    BusinessCategory = apps.get_model("business", "BusinessCategory")

    parent_by_id = dict(Category.objects.values_list("id", "parent_id"))
    resolved = {}

    def root_of(category_id):
        if category_id in resolved:
            return resolved[category_id]
        seen = set()
        current = category_id
        while (
            current in parent_by_id
            and parent_by_id[current] is not None
            and current not in seen
        ):
            seen.add(current)
            current = parent_by_id[current]
        resolved[category_id] = current
        return current

    groups = {}
    for row in BusinessCategory.objects.values(
        "id", "business_id", "category_id", "created_at"
    ).iterator():
        root_id = root_of(row["category_id"])
        groups.setdefault((row["business_id"], root_id), []).append(row)

    for (business_id, root_id), rows in groups.items():
        # Keep a row that already names the root; otherwise the oldest child.
        keep = next(
            (row for row in rows if row["category_id"] == root_id),
            min(rows, key=lambda row: (row["created_at"], row["id"])),
        )
        extra_ids = [row["id"] for row in rows if row["id"] != keep["id"]]
        if extra_ids:
            BusinessCategory.objects.filter(id__in=extra_ids).delete()
        if keep["category_id"] != root_id:
            BusinessCategory.objects.filter(id=keep["id"]).update(
                category_id=root_id
            )


class Migration(migrations.Migration):
    dependencies = [
        ("business", "0017_businesssubdomainstatus_businesssubdomain"),
        ("catalog", "0027_category_category_market_picture"),
    ]

    operations = [
        migrations.RunPython(normalize_roots, migrations.RunPython.noop),
    ]
