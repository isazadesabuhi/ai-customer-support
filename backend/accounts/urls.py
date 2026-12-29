from django.urls import path

from .onboarding_views import InvitationsView, RedeemView
from .views import CSRFView, CurrentUserView, LoginView, LogoutView

app_name = "accounts"

urlpatterns = [
    path("invitations/", InvitationsView.as_view(), name="invitations"),
    path("invitations/redeem/", RedeemView.as_view(), name="redeem-invitation"),
    path("csrf/", CSRFView.as_view(), name="csrf"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", CurrentUserView.as_view(), name="me"),
]
