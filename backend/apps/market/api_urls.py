from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.authtoken.views import obtain_auth_token

from apps.market import api

app_name = "market_api"

urlpatterns = [
    # ---------------------------------------------------------------- root
    path("", api.api_root, name="root"),

    # ---------------------------------------------------------------- schema & docs
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="market_api:schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="market_api:schema"), name="redoc"),

    # ---------------------------------------------------------------- auth
    path("auth/token/", obtain_auth_token, name="token"),

    # ---------------------------------------------------------------- public read
    path("varieties/", api.VarietyListAPIView.as_view(), name="variety_list"),
    path("lots/", api.LotListAPIView.as_view(), name="lot_list"),

    # ---------------------------------------------------------------- authenticated write
    path("bookings/", api.BookingListCreateAPIView.as_view(), name="booking_list"),
    path("bookings/<int:pk>/", api.BookingDetailAPIView.as_view(), name="booking_detail"),

    path("negotiations/", api.NegotiationListCreateAPIView.as_view(), name="negotiation_list"),
    path("negotiations/<int:pk>/", api.NegotiationDetailAPIView.as_view(), name="negotiation_detail"),

    path("enquiries/", api.EnquiryListCreateAPIView.as_view(), name="enquiry_list"),
]
