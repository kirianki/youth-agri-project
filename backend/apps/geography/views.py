from apps.core.views import ScopedModelViewSet
from .models import Project, Region, Site
from .serializers import ProjectSerializer, RegionSerializer, SiteSerializer
class ProjectViewSet(ScopedModelViewSet):
    queryset = Project.objects.filter(is_deleted=False); serializer_class = ProjectSerializer
    search_fields = ["name", "code"]
    ALLOWED_TRANSITIONS = {"active": {"suspended", "closed"}, "suspended": {"active", "closed"}, "closed": set()}
class RegionViewSet(ScopedModelViewSet):
    queryset = Region.objects.filter(is_deleted=False); serializer_class = RegionSerializer
    search_fields = ["name", "code", "county"]
class SiteViewSet(ScopedModelViewSet):
    queryset = Site.objects.filter(is_deleted=False); serializer_class = SiteSerializer
    search_fields = ["name", "address"]
