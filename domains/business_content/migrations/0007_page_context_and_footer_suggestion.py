"""Add ``Page.context``, backfill ``footer`` pages to ``section``, and seed the ``footer`` suggestion."""

from django.db import migrations, models

from domains.business_content.data.suggestion_pages import SUGGESTION_PAGES


def backfill_page_context_and_footer_suggestion(apps, schema_editor):
    Page = apps.get_model("business_content", "Page")
    SuggestionPage = apps.get_model("business_content", "SuggestionPage")

    Page.objects.filter(slug__iexact="footer").update(context="section")

    footer_row = next(
        (row for row in SUGGESTION_PAGES if row["slug"] == "footer"),
        None,
    )
    if footer_row is not None:
        SuggestionPage.objects.update_or_create(
            slug=footer_row["slug"],
            defaults={
                "title": footer_row["title"],
                "descriptions": footer_row["descriptions"],
                "required": footer_row["required"],
                "context": footer_row["context"],
            },
        )


def reverse_backfill(apps, schema_editor):
    Page = apps.get_model("business_content", "Page")
    SuggestionPage = apps.get_model("business_content", "SuggestionPage")

    Page.objects.update(context="page")
    SuggestionPage.objects.filter(slug="footer").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("business_content", "0006_alter_suggestionpage_context"),
    ]

    operations = [
        migrations.AddField(
            model_name="page",
            name="context",
            field=models.CharField(
                choices=[
                    ("page", "Page"),
                    ("section", "Section"),
                    ("footer", "Footer"),
                    ("special", "Special"),
                ],
                default="page",
                max_length=16,
            ),
        ),
        migrations.RunPython(
            backfill_page_context_and_footer_suggestion,
            reverse_backfill,
        ),
    ]
