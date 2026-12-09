from .services import scope_filter
def scoped_list(queryset, user, region_field="region"):
    return scope_filter(queryset, user, region_field)
