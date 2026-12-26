from rest_framework import serializers

from domains.business.enums import BusinessSubdomainEnum


def _active_subdomain(profile):
    """One profile's active subdomain record.

    Public card querysets prefetch the active rows, so the common path reads
    the list rather than querying per profile; a caller holding a bare profile
    still gets the same record on demand.
    """
    prefetched = getattr(profile, "active_subdomains", None)
    if prefetched is not None:
        return prefetched[0] if prefetched else None
    if profile.pk is None:
        return None
    return profile.subdomains.filter(
        status_id=BusinessSubdomainEnum.ACTIVE.value
    ).first()


class ImmutableKeySerializer(serializers.ModelSerializer):
    def validate_key(self, value):
        if self.instance and value != self.instance.key:
            raise serializers.ValidationError("Key cannot be changed after creation.")
        return value
