from rest_framework import serializers

from apps.market.models import Booking, Enquiry, Lot, Mill, Negotiation, Variety


class VarietySerializer(serializers.ModelSerializer):
    class Meta:
        model = Variety
        fields = ("id", "name", "category", "grade", "is_active")


class MillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mill
        fields = ("id", "name", "location", "state", "is_active")


class LotSerializer(serializers.ModelSerializer):
    variety_name = serializers.CharField(source="variety.name", read_only=True)
    mill_name = serializers.CharField(source="mill.name", read_only=True)
    merchant_name = serializers.CharField(source="merchant.business_name", read_only=True)

    class Meta:
        model = Lot
        fields = (
            "id",
            "variety",
            "variety_name",
            "mill",
            "mill_name",
            "merchant",
            "merchant_name",
            "price_per_quintal",
            "quantity_quintal",
            "moisture_pct",
            "broken_pct",
            "status",
            "is_available",
            "is_featured",
            "created_at",
        )


# ---------------------------------------------------------------------- write

class BookingCreateSerializer(serializers.ModelSerializer):
    """Buyer creates a booking (FCFS queue) via the API."""

    class Meta:
        model = Booking
        fields = ("id", "lot", "quantity_quintal", "queue_position", "status", "created_at")
        read_only_fields = ("id", "queue_position", "status", "created_at")

    def validate_lot(self, lot):
        if lot.status != Lot.STATUS_ACTIVE or not lot.is_available:
            raise serializers.ValidationError("This lot is not available for booking.")
        return lot

    def validate(self, attrs):
        request = self.context["request"]
        lot = attrs["lot"]
        if request.user == lot.merchant:
            raise serializers.ValidationError("You cannot book your own lot.")
        qty = attrs.get("quantity_quintal", 0)
        if qty <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        if qty > lot.quantity_quintal:
            raise serializers.ValidationError("Not enough quantity available.")
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    lot_name = serializers.CharField(source="lot.variety.name", read_only=True)
    buyer_username = serializers.CharField(source="buyer.username", read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id", "lot", "lot_name", "buyer", "buyer_username",
            "quantity_quintal", "queue_position", "status", "created_at", "updated_at",
        )
        read_only_fields = ("id", "buyer", "queue_position", "created_at", "updated_at")


class NegotiationCreateSerializer(serializers.ModelSerializer):
    """Buyer opens a negotiation on a lot."""

    class Meta:
        model = Negotiation
        fields = ("id", "lot", "buyer_price", "quantity_quintal", "message", "status", "created_at")
        read_only_fields = ("id", "status", "created_at")

    def validate_lot(self, lot):
        if lot.status != Lot.STATUS_ACTIVE or not lot.is_available:
            raise serializers.ValidationError("This lot is not available for negotiation.")
        return lot

    def validate(self, attrs):
        request = self.context["request"]
        if request.user == attrs["lot"].merchant:
            raise serializers.ValidationError("You cannot negotiate on your own lot.")
        if attrs.get("buyer_price", 0) <= 0:
            raise serializers.ValidationError("Buyer price must be greater than zero.")
        return attrs


class NegotiationSerializer(serializers.ModelSerializer):
    lot_name = serializers.CharField(source="lot.variety.name", read_only=True)
    buyer_username = serializers.CharField(source="buyer.username", read_only=True)
    merchant_username = serializers.CharField(source="merchant.username", read_only=True)

    class Meta:
        model = Negotiation
        fields = (
            "id", "lot", "lot_name", "buyer", "buyer_username",
            "merchant", "merchant_username",
            "buyer_price", "merchant_price", "quantity_quintal",
            "message", "status", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "buyer", "merchant", "merchant_price", "created_at", "updated_at",
        )


class EnquiryCreateSerializer(serializers.ModelSerializer):
    """Buyer sends an enquiry about a lot."""

    class Meta:
        model = Enquiry
        fields = ("id", "lot", "message", "quantity_wanted", "status", "created_at")
        read_only_fields = ("id", "status", "created_at")

    def validate_lot(self, lot):
        if lot.status != Lot.STATUS_ACTIVE or not lot.is_available:
            raise serializers.ValidationError("This lot is not available.")
        return lot

    def validate(self, attrs):
        request = self.context["request"]
        if request.user == attrs["lot"].merchant:
            raise serializers.ValidationError("You cannot enquire about your own lot.")
        if not attrs.get("message", "").strip():
            raise serializers.ValidationError("Message cannot be empty.")
        return attrs


class EnquirySerializer(serializers.ModelSerializer):
    lot_name = serializers.CharField(source="lot.variety.name", read_only=True)
    buyer_username = serializers.CharField(source="buyer.username", read_only=True)

    class Meta:
        model = Enquiry
        fields = (
            "id", "lot", "lot_name", "buyer", "buyer_username",
            "message", "quantity_wanted", "status", "created_at",
        )
        read_only_fields = ("id", "buyer", "created_at")
