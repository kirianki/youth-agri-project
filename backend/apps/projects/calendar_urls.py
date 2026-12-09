from django.urls import path
from .views import CalendarEventViewSet
urlpatterns = [path("", CalendarEventViewSet.as_view({"get": "list"}), name="calendar-list")]
