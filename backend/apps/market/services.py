from decimal import Decimal

from django.db.models import Avg, Count, Max, Min, Q
from django.urls import reverse

from apps.market.models import Lot, Variety


KG_PER_QUINTAL = 100
KG_PER_PACKET = 26


def calculate_packet_price(price_per_quintal):
    if price_per_quintal is None:
        return None
    return round(price_per_quintal / Decimal(KG_PER_QUINTAL) * Decimal(KG_PER_PACKET))


def get_rate_board_varieties():
    return (
        Variety.objects.filter(is_active=True)
        .annotate(
            min_price=Min("lots__price_per_quintal", filter=Q(lots__status=Lot.STATUS_ACTIVE, lots__is_available=True)),
            max_price=Max("lots__price_per_quintal", filter=Q(lots__status=Lot.STATUS_ACTIVE, lots__is_available=True)),
            avg_price=Avg("lots__price_per_quintal", filter=Q(lots__status=Lot.STATUS_ACTIVE, lots__is_available=True)),
            lot_count=Count("lots", filter=Q(lots__status=Lot.STATUS_ACTIVE, lots__is_available=True)),
        )
        .filter(lot_count__gt=0)
        .order_by("name")
    )


def handle_enquiry(*, buyer, lot, message, quantity_wanted):
    """Create an Enquiry, open (or reuse) a Conversation, seed the first
    Message, and notify the merchant — all in one place.

    Returns the created ``Enquiry`` instance.
    Previously these three side-effects lived inline inside the view, making
    them invisible to tests and impossible to reuse.
    """
    from apps.chat.models import Conversation, Message
    from apps.market.models import Enquiry
    from apps.notifications.models import Notification

    enquiry = Enquiry.objects.create(
        buyer=buyer,
        lot=lot,
        message=message,
        quantity_wanted=quantity_wanted if quantity_wanted and quantity_wanted > 0 else None,
    )

    conversation, created = Conversation.objects.get_or_create(
        buyer=buyer,
        merchant=lot.merchant,
        lot=lot,
    )
    if created:
        Message.objects.create(
            conversation=conversation,
            sender=buyer,
            body=message,
        )

    Notification.objects.create(
        recipient=lot.merchant,
        kind=Notification.KIND_ENQUIRY,
        title="New Enquiry",
        body=f"{buyer.username} enquired about {lot.variety.name}",
        url=reverse("market:lot_detail", args=[lot.pk]),
    )

    return enquiry
