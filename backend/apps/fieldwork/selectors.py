"""Scoped reads only. Permission + scope are enforced here, not in views."""
from apps.core.services import scope_filter
def scoped(queryset, user, region_field="region"):
    return scope_filter(queryset, user, region_field)
