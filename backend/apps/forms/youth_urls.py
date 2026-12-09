"""Youth namespace (34.3): youth tokens only, own rows only.

All views use YouthTokenAuthentication exclusively — staff sessions/JWTs
get 401/403 here, never a successful response.
"""
from django.urls import path

from apps.sync.views import YouthSyncBatchView
from .youth_views import (
    YouthConfigView,
    YouthFormsView,
    YouthMeView,
    YouthMediaCompleteView,
    YouthMediaInitView,
    YouthObligationsView,
    YouthSubmissionMediaView,
    YouthSubmissionsView,
)

urlpatterns = [
    path("me/", YouthMeView.as_view(), name="youth-me"),
    path("forms/", YouthFormsView.as_view(), name="youth-forms"),
    path("obligations/", YouthObligationsView.as_view(), name="youth-obligations"),
    path("config/", YouthConfigView.as_view(), name="youth-config"),
    path("submissions/", YouthSubmissionsView.as_view(), name="youth-submissions"),
    path("submissions/<uuid:submission_id>/media/", YouthSubmissionMediaView.as_view(),
         name="youth-submission-media"),
    path("media/init/", YouthMediaInitView.as_view(), name="youth-media-init"),
    path("media/<uuid:media_id>/complete/", YouthMediaCompleteView.as_view(),
         name="youth-media-complete"),
    path("sync/", YouthSyncBatchView.as_view(), name="youth-sync"),
]
