from django.urls import path
from .views import (
    MfaEnrolView,
    MfaVerifyView,
    StaffLoginView,
    StaffLogoutView,
    StaffRefreshView,
    YouthLogoutView,
    YouthTokenView,
    me,
)

urlpatterns = [
    path("auth/me/", me, name="me"),
    path("auth/login/", StaffLoginView.as_view(), name="staff-login"),
    path("auth/logout/", StaffLogoutView.as_view(), name="staff-logout"),
    path("auth/refresh/", StaffRefreshView.as_view(), name="staff-refresh"),
    path("auth/mfa/enrol/", MfaEnrolView.as_view(), name="mfa-enrol"),
    path("auth/mfa/verify/", MfaVerifyView.as_view(), name="mfa-verify"),
    path("youth/auth/token/", YouthTokenView.as_view(), name="youth-token"),
    path("youth/auth/logout/", YouthLogoutView.as_view(), name="youth-logout"),
]
