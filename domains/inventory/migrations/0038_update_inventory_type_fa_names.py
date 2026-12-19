"""Rename inventory type Persian labels to the vendor-facing terminology."""

from django.db import migrations


def rename_inventory_types(apps, schema_editor):
    InventoryType = apps.get_model("inventory", "InventoryType")
    InventoryType.objects.filter(code="normal").update(fa_name="تعدادی")
    InventoryType.objects.filter(code="serialized").update(fa_name="شناسه‌دار")


def restore_inventory_types(apps, schema_editor):
    InventoryType = apps.get_model("inventory", "InventoryType")
    InventoryType.objects.filter(code="normal").update(fa_name="عادی")
    InventoryType.objects.filter(code="serialized").update(fa_name="سریالی")


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0037_variant_price_history_business"),
    ]

    operations = [
        migrations.RunPython(rename_inventory_types, restore_inventory_types),
    ]
