from ..models import SEORecord


class SEOService:
    """SEO records for the two page-shaped resources this domain owns.

    Catalog resources (product/category/brand) keep their SEO records in
    `domains.content`, which owns the public `seo/<type>/<slug>` route.
    """

    @staticmethod
    def get_record(resource_type, resource_id):
        return SEORecord.objects.filter(
            resource_type=resource_type,
            resource_id=resource_id,
        ).first()

    @staticmethod
    def get_for(resource_type, resource_id):
        """The SEO projection embedded in content payloads, or ``None``."""
        record = SEOService.get_record(resource_type, resource_id)
        if record is None:
            return None
        return {
            "title": record.title,
            "description": record.description,
            "canonical_url": record.canonical_url,
            "image_id": record.image_id,
            "index": record.index,
            "follow": record.follow,
            "metadata": record.metadata,
        }

    @staticmethod
    def save_record(resource_type, resource_id, validated_data):
        """Create or update the record for one resource from validated input."""
        record = SEOService.get_record(resource_type, resource_id)
        if record is None:
            record = SEORecord(resource_type=resource_type, resource_id=resource_id)
        for field, value in validated_data.items():
            setattr(record, field, value)
        record.save()
        return record

    @staticmethod
    def delete_record(resource_type, resource_id):
        SEORecord.objects.filter(
            resource_type=resource_type,
            resource_id=resource_id,
        ).delete()
