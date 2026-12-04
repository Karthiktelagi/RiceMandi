from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, permissions, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.market.models import Booking, Enquiry, Lot, Negotiation, Variety
from apps.market.serializers import (
    BookingCreateSerializer,
    BookingSerializer,
    EnquiryCreateSerializer,
    EnquirySerializer,
    LotSerializer,
    NegotiationCreateSerializer,
    NegotiationSerializer,
    VarietySerializer,
)
from apps.market.services import handle_enquiry


# ----------------------------------------------------------------- public read

@extend_schema(
    tags=["auth"],
    responses={
        200: inline_serializer(
            name="APIRoot",
            fields={"message": serializers.CharField(), "docs": serializers.CharField()},
        )
    },
)
@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def api_root(request):
    """API health check and version."""
    return Response({"message": "RiceMandi API v1", "docs": "/api/v1/docs/"})


@extend_schema(tags=["varieties"])
class VarietyListAPIView(generics.ListAPIView):
    """List all active rice varieties with live price annotations."""
    queryset = Variety.objects.filter(is_active=True)
    serializer_class = VarietySerializer
    permission_classes = [permissions.AllowAny]


@extend_schema(tags=["lots"])
class LotListAPIView(generics.ListAPIView):
    """List all active, available lots."""
    queryset = (
        Lot.objects.filter(status=Lot.STATUS_ACTIVE, is_available=True)
        .select_related("variety", "mill", "merchant")
    )
    serializer_class = LotSerializer
    permission_classes = [permissions.AllowAny]


# ---------------------------------------------------------------- auth write

@extend_schema(tags=["bookings"])
class BookingListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  — list the authenticated buyer's bookings.
    POST — join the FCFS queue for a lot (atomic, select_for_update).
    """
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        return BookingCreateSerializer if self.request.method == "POST" else BookingSerializer

    def get_queryset(self):
        return (
            Booking.objects.filter(buyer=self.request.user)
            .select_related("lot", "lot__variety", "lot__mill")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        lot = serializer.validated_data["lot"]
        with transaction.atomic():
            locked_lot = Lot.objects.select_for_update().get(pk=lot.pk)
            last = (
                Booking.objects.filter(lot=locked_lot)
                .order_by("-queue_position")
                .first()
            )
            next_position = (last.queue_position + 1) if last else 1
            serializer.save(
                buyer=self.request.user,
                lot=locked_lot,
                queue_position=next_position,
                status=Booking.STATUS_PENDING,
            )


@extend_schema(tags=["bookings"])
class BookingDetailAPIView(generics.RetrieveAPIView):
    """Retrieve a single booking (owner only)."""
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Booking.objects.filter(buyer=self.request.user).select_related(
            "lot", "lot__variety"
        )


# ---------------------------------------------------------------- negotiations

@extend_schema(tags=["negotiations"])
class NegotiationListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  — list negotiations where the user is buyer or merchant.
    POST — buyer opens a new negotiation on a lot.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        return NegotiationCreateSerializer if self.request.method == "POST" else NegotiationSerializer

    def get_queryset(self):
        return (
            Negotiation.objects.filter(
                Q(buyer=self.request.user) | Q(merchant=self.request.user)
            )
            .select_related("lot", "lot__variety", "buyer", "merchant")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        lot = serializer.validated_data["lot"]
        serializer.save(
            buyer=self.request.user,
            merchant=lot.merchant,
            status=Negotiation.STATUS_PENDING,
        )


@extend_schema(tags=["negotiations"])
class NegotiationDetailAPIView(generics.RetrieveUpdateAPIView):
    """
    GET    — retrieve a negotiation.
    PATCH  — merchant responds: `{"action": "accept"|"reject"|"counter", "counter_price": 3200}`.
    """
    serializer_class = NegotiationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Negotiation.objects.filter(
            Q(buyer=self.request.user) | Q(merchant=self.request.user)
        ).select_related("lot", "buyer", "merchant")

    @extend_schema(
        request={"application/json": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["accept", "reject", "counter"]},
            "counter_price": {"type": "number"},
        }, "required": ["action"]}},
        responses={200: NegotiationSerializer},
    )
    def patch(self, request, *args, **kwargs):
        negotiation = self.get_object()
        if negotiation.merchant != request.user:
            return Response({"detail": "Only the merchant can respond."}, status=status.HTTP_403_FORBIDDEN)
        if negotiation.status != Negotiation.STATUS_PENDING:
            return Response({"detail": "Negotiation is no longer pending."}, status=status.HTTP_400_BAD_REQUEST)

        action = request.data.get("action")
        if action == "accept":
            negotiation.status = Negotiation.STATUS_ACCEPTED
            negotiation.merchant_price = negotiation.buyer_price
        elif action == "reject":
            negotiation.status = Negotiation.STATUS_REJECTED
        elif action == "counter":
            try:
                counter = Decimal(str(request.data.get("counter_price", "0")))
            except (ValueError, ArithmeticError):
                return Response({"detail": "Invalid counter_price."}, status=status.HTTP_400_BAD_REQUEST)
            if counter <= 0:
                return Response({"detail": "counter_price must be > 0."}, status=status.HTTP_400_BAD_REQUEST)
            negotiation.merchant_price = counter
            negotiation.status = Negotiation.STATUS_COUNTERED
        else:
            return Response({"detail": "action must be accept, reject, or counter."}, status=status.HTTP_400_BAD_REQUEST)

        negotiation.save()
        return Response(NegotiationSerializer(negotiation, context={"request": request}).data)


# ------------------------------------------------------------------ enquiries

@extend_schema(tags=["enquiries"])
class EnquiryListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  — list the buyer's enquiries.
    POST — submit a new enquiry (also opens a chat conversation and notifies the merchant).
    """
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        return EnquiryCreateSerializer if self.request.method == "POST" else EnquirySerializer

    def get_queryset(self):
        return (
            Enquiry.objects.filter(buyer=self.request.user)
            .select_related("lot", "lot__variety")
            .order_by("-created_at")
        )

    def perform_create(self, serializer):
        # Delegate side-effects (chat + notification) to the service layer.
        handle_enquiry(
            buyer=self.request.user,
            lot=serializer.validated_data["lot"],
            message=serializer.validated_data["message"],
            quantity_wanted=serializer.validated_data.get("quantity_wanted"),
        )
