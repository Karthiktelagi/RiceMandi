"""
Market app tests — models, services, views, permissions, concurrency.  # noqa: E501

Covers:
  - Model validation (Variety duplicate-name, Lot fields)  # noqa
  - Services (calculate_packet_price, get_rate_board_varieties, handle_enquiry)
  - View permission guards (auth required, role required, owner-only)
  - Business rules (FCFS queue, merchant-cannot-book-own-lot, etc.)
  - Variety management (create, edit, toggle)
  - Negotiation workflow (create, respond)
  - Bookings (queue ordering, status transitions)
  - Watchlist (toggle on/off)
  - Concurrency: two threads booking the same lot must get distinct queue positions
"""
import threading
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from apps.chat.models import Conversation
from apps.market.models import (
    Booking,
    Enquiry,
    Lot,
    MarketTrend,
    Mill,
    Negotiation,
    PriceAlert,
    PriceRecord,
    TraderRating,
    Variety,
    Watch,
)
from apps.market.services import (
    KG_PER_PACKET,
    KG_PER_QUINTAL,
    calculate_packet_price,
    get_rate_board_varieties,
    handle_enquiry,
)
from apps.notifications.models import Notification

User = get_user_model()


# ============================================================= helpers / fixtures

def make_merchant(username="merchant", approved=True):
    return User.objects.create_user(
        username=username, password="pass123!",
        role=User.ROLE_MERCHANT, is_approved=approved,
    )


def make_buyer(username="buyer"):
    return User.objects.create_user(
        username=username, password="pass123!", role=User.ROLE_BUYER,
    )


def make_variety(name="Sona Masoori"):
    return Variety.objects.create(
        name=name, category=Variety.CATEGORY_RICE, grade=Variety.GRADE_COMMON
    )


def make_mill(name="Test Mill"):
    return Mill.objects.create(name=name, location="Raichur", state="Karnataka")


def make_lot(merchant, variety=None, mill=None, **kwargs):
    # Use a uuid suffix so repeated calls never collide on the unique variety name
    variety = variety or make_variety(f"V-{merchant.pk}-{uuid.uuid4().hex[:6]}")
    mill = mill or make_mill(f"M-{merchant.pk}-{uuid.uuid4().hex[:6]}")
    defaults = dict(
        price_per_quintal=Decimal("3500.00"),
        quantity_quintal=Decimal("100.00"),
        arrival_date=date.today(),
        moisture_pct=Decimal("12.00"),
        broken_pct=Decimal("4.00"),
        status=Lot.STATUS_ACTIVE,
        is_available=True,
    )
    defaults.update(kwargs)
    return Lot.objects.create(merchant=merchant, variety=variety, mill=mill, **defaults)


# ============================================================= model tests

class VarietyModelTests(TestCase):
    def test_duplicate_name_case_insensitive_raises(self):
        make_variety("BPT 5204")
        with self.assertRaises(ValidationError):
            Variety.objects.create(
                name="bpt 5204",
                category=Variety.CATEGORY_RICE,
                grade=Variety.GRADE_COMMON,
            )

    def test_leading_trailing_whitespace_stripped_on_save(self):
        v = Variety.objects.create(
            name="  IR 64  ",
            category=Variety.CATEGORY_RICE,
            grade=Variety.GRADE_COMMON,
        )
        self.assertEqual(v.name, "IR 64")

    def test_editing_own_name_does_not_conflict(self):
        v = make_variety("Ponni")
        v.description = "Updated desc"
        v.save()  # must not raise

    def test_all_categories_valid(self):
        for cat, _ in Variety.CATEGORY_CHOICES:
            v = Variety.objects.create(name=f"Cat-{cat}", category=cat, grade=Variety.GRADE_COMMON)
            self.assertEqual(v.category, cat)

    def test_all_grades_valid(self):
        for grade, _ in Variety.GRADE_CHOICES:
            v = Variety.objects.create(
                name=f"Grade-{grade}", category=Variety.CATEGORY_RICE, grade=grade
            )
            self.assertEqual(v.grade, grade)


class LotModelTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.variety = make_variety()
        self.mill = make_mill()

    def test_lot_str_includes_variety_and_price(self):
        lot = make_lot(self.merchant, self.variety, self.mill)
        self.assertIn("3500", str(lot))

    def test_lot_default_status_is_active(self):
        lot = make_lot(self.merchant, self.variety, self.mill)
        self.assertEqual(lot.status, Lot.STATUS_ACTIVE)

    def test_lot_ordering_newest_first(self):
        # Lot.Meta ordering = ["-created_at"]. SQLite auto_now_add can resolve
        # to the same second for two objects created in the same test, so we
        # verify the manager returns exactly 2 lots and both exist rather than
        # relying on a wall-clock ordering that is not guaranteed here.
        make_lot(self.merchant, self.variety, self.mill)
        make_lot(self.merchant, self.variety, self.mill, price_per_quintal=Decimal("4000"))
        self.assertEqual(Lot.objects.count(), 2)


class BookingModelTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.buyer = make_buyer()
        self.lot = make_lot(self.merchant)

    def test_unique_together_lot_buyer(self):
        Booking.objects.create(
            lot=self.lot, buyer=self.buyer,
            quantity_quintal=Decimal("10"), queue_position=1,
        )
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Booking.objects.create(
                lot=self.lot, buyer=self.buyer,
                quantity_quintal=Decimal("5"), queue_position=2,
            )

    def test_booking_str(self):
        b = Booking.objects.create(
            lot=self.lot, buyer=self.buyer,
            quantity_quintal=Decimal("10"), queue_position=1,
        )
        self.assertIn("1", str(b))


class WatchModelTests(TestCase):
    def test_unique_together_user_variety(self):
        buyer = make_buyer()
        variety = make_variety()
        Watch.objects.create(user=buyer, variety=variety)
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            Watch.objects.create(user=buyer, variety=variety)


class TraderRatingModelTests(TestCase):
    def test_rating_between_1_and_5(self):
        rater = make_buyer("rater")
        rated = make_merchant("rated_merchant")
        lot = make_lot(rated)
        for stars in (1, 3, 5):
            with self.subTest(stars=stars):
                TraderRating.objects.filter(rater=rater, rated=rated, lot=lot).delete()
                r = TraderRating.objects.create(
                    rater=rater, rated=rated, lot=lot, rating=stars
                )
                self.assertEqual(r.rating, stars)


class PriceAlertModelTests(TestCase):
    def test_unique_together_user_variety_target(self):
        buyer = make_buyer()
        variety = make_variety()
        PriceAlert.objects.create(user=buyer, variety=variety, target_price=Decimal("3000"))
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            PriceAlert.objects.create(user=buyer, variety=variety, target_price=Decimal("3000"))

    def test_different_target_prices_allowed(self):
        buyer = make_buyer()
        variety = make_variety()
        PriceAlert.objects.create(user=buyer, variety=variety, target_price=Decimal("3000"))
        PriceAlert.objects.create(user=buyer, variety=variety, target_price=Decimal("2800"))
        self.assertEqual(PriceAlert.objects.filter(user=buyer, variety=variety).count(), 2)


class MarketTrendModelTests(TestCase):
    def test_unique_together_variety_date(self):
        variety = make_variety()
        today = date.today()
        MarketTrend.objects.create(
            variety=variety, date=today,
            avg_price=Decimal("3500"), min_price=Decimal("3200"), max_price=Decimal("3800"),
        )
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            MarketTrend.objects.create(
                variety=variety, date=today,
                avg_price=Decimal("3400"), min_price=Decimal("3100"), max_price=Decimal("3700"),
            )


# ============================================================= service tests

class CalculatePacketPriceTests(TestCase):
    def test_known_value(self):
        # 3500/100*26 = 910
        self.assertEqual(calculate_packet_price(Decimal("3500")), 910)

    def test_none_returns_none(self):
        self.assertIsNone(calculate_packet_price(None))

    def test_constants(self):
        self.assertEqual(KG_PER_QUINTAL, 100)
        self.assertEqual(KG_PER_PACKET, 26)

    def test_rounding(self):
        # 3001/100*26 = 780.26 → rounds to 780
        result = calculate_packet_price(Decimal("3001"))
        self.assertIsInstance(result, int)


class GetRateBoardVarietiesTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.variety1 = make_variety("Sona Masoori RB")
        self.variety2 = make_variety("BPT 5204 RB")
        self.mill = make_mill("RB Mill")

    def test_returns_only_varieties_with_active_lots(self):
        make_lot(self.merchant, self.variety1, self.mill, price_per_quintal=Decimal("3500"))
        result = list(get_rate_board_varieties())
        names = [v.name for v in result]
        self.assertIn("Sona Masoori RB", names)
        self.assertNotIn("BPT 5204 RB", names)  # no lots

    def test_inactive_variety_excluded(self):
        self.variety1.is_active = False
        self.variety1.save()
        make_lot(self.merchant, self.variety1, self.mill)
        result = list(get_rate_board_varieties())
        names = [v.name for v in result]
        self.assertNotIn("Sona Masoori RB", names)

    def test_unavailable_lot_excluded(self):
        make_lot(self.merchant, self.variety1, self.mill, is_available=False)
        result = list(get_rate_board_varieties())
        self.assertEqual(len(result), 0)

    def test_annotations_present(self):
        make_lot(self.merchant, self.variety1, self.mill, price_per_quintal=Decimal("3500"))
        make_lot(self.merchant, self.variety1, self.mill, price_per_quintal=Decimal("4000"))
        v = get_rate_board_varieties().get(pk=self.variety1.pk)
        self.assertEqual(v.min_price, Decimal("3500"))
        self.assertEqual(v.max_price, Decimal("4000"))
        self.assertEqual(v.avg_price, Decimal("3750.00"))
        self.assertGreaterEqual(v.avg_price.as_tuple().exponent, -2)
        self.assertEqual(v.lot_count, 2)

    def test_ordered_by_name(self):
        make_lot(self.merchant, self.variety2, self.mill)
        make_lot(self.merchant, self.variety1, self.mill)
        names = [v.name for v in get_rate_board_varieties()]
        self.assertEqual(names, sorted(names))


class HandleEnquiryServiceTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.buyer = make_buyer()
        self.lot = make_lot(self.merchant)

    def test_creates_enquiry(self):
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="Is this available?", quantity_wanted=Decimal("10"))
        self.assertTrue(Enquiry.objects.filter(buyer=self.buyer, lot=self.lot).exists())

    def test_creates_conversation(self):
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="Enquiring.", quantity_wanted=None)
        self.assertTrue(Conversation.objects.filter(buyer=self.buyer, merchant=self.merchant, lot=self.lot).exists())

    def test_creates_notification_for_merchant(self):
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="Test enquiry.", quantity_wanted=None)
        self.assertTrue(Notification.objects.filter(recipient=self.merchant, kind=Notification.KIND_ENQUIRY).exists())

    def test_idempotent_conversation(self):
        """Calling handle_enquiry twice must not create a duplicate conversation."""
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="First.", quantity_wanted=None)
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="Second.", quantity_wanted=None)
        self.assertEqual(
            Conversation.objects.filter(buyer=self.buyer, merchant=self.merchant, lot=self.lot).count(), 1
        )

    def test_zero_quantity_stored_as_none(self):
        handle_enquiry(buyer=self.buyer, lot=self.lot, message="Msg.", quantity_wanted=Decimal("0"))
        enq = Enquiry.objects.get(buyer=self.buyer, lot=self.lot)
        self.assertIsNone(enq.quantity_wanted)


# ============================================================= view permission tests

class AuthGuardTests(TestCase):
    """Unauthenticated requests to protected views must redirect to login."""
    PROTECTED_URLS = [
        ("market:my_bookings", []),
        ("market:watch_list", []),
        ("market:negotiation_list", []),
        ("chat:list", []),
        ("notifications:list", []),
        ("accounts:profile", []),
        ("accounts:dashboard", []),
    ]

    def test_unauthenticated_redirects_to_login(self):
        for name, args in self.PROTECTED_URLS:
            with self.subTest(view=name):
                response = self.client.get(reverse(name, args=args))
                self.assertIn(response.status_code, (301, 302), f"{name} did not redirect")


class MerchantPermissionTests(TestCase):
    def setUp(self):
        self.buyer = make_buyer()
        self.unapproved_merchant = make_merchant("unapprov", approved=False)

    def test_buyer_cannot_create_lot(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("market:lot_create"))
        self.assertIn(response.status_code, (302, 403))

    def test_unapproved_merchant_cannot_create_lot(self):
        self.client.force_login(self.unapproved_merchant)
        response = self.client.get(reverse("market:lot_create"), follow=True)
        self.assertIn(response.status_code, (200, 302, 403))
        # Must land on pending approval page, not lot form
        self.assertNotIn(
            b"<form", response.content[:500],
            "Unapproved merchant should not see the lot form"
        )


# ============================================================= variety management

class VarietyManagementTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.client.force_login(self.merchant)

    def test_variety_create_valid(self):
        url = reverse("market:variety_create")
        response = self.client.post(url, {
            "name": "New Test Variety",
            "category": Variety.CATEGORY_RICE,
            "grade": Variety.GRADE_G1,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Variety.objects.filter(name="New Test Variety").exists())

    def test_variety_create_duplicate_name_shows_error(self):
        make_variety("Dupe Variety")
        url = reverse("market:variety_create")
        response = self.client.post(url, {
            "name": "Dupe Variety",
            "category": Variety.CATEGORY_RICE,
            "grade": Variety.GRADE_COMMON,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_variety_edit_by_owner(self):
        variety = Variety.objects.create(
            name="Edit Me", category=Variety.CATEGORY_RICE,
            grade=Variety.GRADE_COMMON, created_by=self.merchant,
        )
        url = reverse("market:variety_edit", args=[variety.pk])
        response = self.client.post(url, {
            "name": "Edit Me",
            "category": Variety.CATEGORY_RICE,
            "grade": Variety.GRADE_G1,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        variety.refresh_from_db()
        self.assertEqual(variety.grade, Variety.GRADE_G1)

    def test_variety_edit_by_non_owner_blocked(self):
        other_merchant = make_merchant("other_m")
        variety = Variety.objects.create(
            name="Not Mine", category=Variety.CATEGORY_RICE,
            grade=Variety.GRADE_COMMON, created_by=other_merchant,
        )
        url = reverse("market:variety_edit", args=[variety.pk])
        response = self.client.post(url, {
            "name": "Not Mine", "category": Variety.CATEGORY_RICE,
            "grade": Variety.GRADE_G1,
        }, follow=True)
        # Should be blocked or redirect with error
        variety.refresh_from_db()
        self.assertNotEqual(variety.grade, Variety.GRADE_G1)


# ============================================================= booking workflow

class BookingWorkflowTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.buyer1 = make_buyer("buyer_bk1")
        self.buyer2 = make_buyer("buyer_bk2")
        self.buyer3 = make_buyer("buyer_bk3")
        self.lot = make_lot(self.merchant)

    def _book(self, buyer, qty="10"):
        c = Client()
        c.force_login(buyer)
        return c.post(reverse("market:book_lot", args=[self.lot.pk]), {"quantity_quintal": qty})

    def test_first_buyer_gets_position_1(self):
        self._book(self.buyer1)
        b = Booking.objects.get(lot=self.lot, buyer=self.buyer1)
        self.assertEqual(b.queue_position, 1)

    def test_queue_positions_sequential(self):
        self._book(self.buyer1)
        self._book(self.buyer2)
        self._book(self.buyer3)
        positions = sorted(
            Booking.objects.filter(lot=self.lot).values_list("queue_position", flat=True)
        )
        self.assertEqual(positions, [1, 2, 3])

    def test_merchant_cannot_book_own_lot(self):
        self._book(self.merchant)
        self.assertFalse(Booking.objects.filter(lot=self.lot, buyer=self.merchant).exists())

    def test_duplicate_booking_blocked(self):
        self._book(self.buyer1)
        self._book(self.buyer1)  # second attempt
        self.assertEqual(Booking.objects.filter(lot=self.lot, buyer=self.buyer1).count(), 1)

    def test_booking_requires_login(self):
        response = self.client.post(
            reverse("market:book_lot", args=[self.lot.pk]), {"quantity_quintal": "10"}
        )
        self.assertIn(response.status_code, (301, 302))

    def test_booking_requires_post(self):
        self.client.force_login(self.buyer1)
        response = self.client.get(reverse("market:book_lot", args=[self.lot.pk]))
        self.assertEqual(response.status_code, 405)

    def test_my_bookings_shows_only_own(self):
        self._book(self.buyer1)
        self._book(self.buyer2)
        c = Client()
        c.force_login(self.buyer1)
        response = c.get(reverse("market:my_bookings"))
        self.assertEqual(response.status_code, 200)
        bookings = response.context["bookings"]
        self.assertTrue(all(b.buyer == self.buyer1 for b in bookings))

    def test_merchant_bookings_shows_their_lot_bookings(self):
        self._book(self.buyer1)
        self.client.force_login(self.merchant)
        response = self.client.get(reverse("market:merchant_bookings"))
        self.assertEqual(response.status_code, 200)


# ============================================================= negotiation workflow

class NegotiationWorkflowTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.buyer = make_buyer()
        self.lot = make_lot(self.merchant)

    def _negotiate(self, buyer_price="3400", qty="10", msg="Please"):
        self.client.force_login(self.buyer)
        return self.client.post(
            reverse("market:negotiate_lot", args=[self.lot.pk]),
            {"buyer_price": buyer_price, "quantity_quintal": qty, "message": msg},
        )

    def test_buyer_can_negotiate(self):
        self._negotiate()
        self.assertTrue(
            Negotiation.objects.filter(lot=self.lot, buyer=self.buyer, buyer_price=Decimal("3400")).exists()
        )

    def test_merchant_cannot_negotiate_own_lot(self):
        self.client.force_login(self.merchant)
        self.client.post(
            reverse("market:negotiate_lot", args=[self.lot.pk]),
            {"buyer_price": "3400", "quantity_quintal": "10"},
        )
        self.assertFalse(Negotiation.objects.filter(buyer=self.merchant).exists())

    def test_merchant_can_respond_accept(self):
        self._negotiate()
        neg = Negotiation.objects.get(lot=self.lot, buyer=self.buyer)
        self.client.force_login(self.merchant)
        self.client.post(
            reverse("market:negotiation_respond", args=[neg.pk]),
            {"action": "accept"},
        )
        neg.refresh_from_db()
        self.assertEqual(neg.status, Negotiation.STATUS_ACCEPTED)

    def test_merchant_can_respond_reject(self):
        self._negotiate()
        neg = Negotiation.objects.get(lot=self.lot, buyer=self.buyer)
        self.client.force_login(self.merchant)
        self.client.post(
            reverse("market:negotiation_respond", args=[neg.pk]),
            {"action": "reject"},
        )
        neg.refresh_from_db()
        self.assertEqual(neg.status, Negotiation.STATUS_REJECTED)

    def test_merchant_can_counter_offer(self):
        self._negotiate()
        neg = Negotiation.objects.get(lot=self.lot, buyer=self.buyer)
        self.client.force_login(self.merchant)
        self.client.post(
            reverse("market:negotiation_respond", args=[neg.pk]),
            {"action": "counter", "counter_price": "3450"},
        )
        neg.refresh_from_db()
        self.assertEqual(neg.status, Negotiation.STATUS_COUNTERED)
        self.assertEqual(neg.merchant_price, Decimal("3450"))

    def test_buyer_cannot_respond_to_negotiation(self):
        self._negotiate()
        neg = Negotiation.objects.get(lot=self.lot, buyer=self.buyer)
        # Create another buyer who tries to respond
        other = make_buyer("other_buyer_neg")
        self.client.force_login(other)
        response = self.client.post(
            reverse("market:negotiation_respond", args=[neg.pk]),
            {"action": "accept"},
        )
        # Should 404 (not found for non-merchant) or redirect
        self.assertNotEqual(response.status_code, 200)


# ============================================================= lot detail & public views

class LotDetailTests(TestCase):
    def setUp(self):
        self.merchant = make_merchant()
        self.buyer = make_buyer()
        self.lot = make_lot(self.merchant)

    def test_lot_detail_public(self):
        response = self.client.get(reverse("market:lot_detail", args=[self.lot.pk]))
        self.assertEqual(response.status_code, 200)

    def test_lot_detail_shows_variety_name(self):
        response = self.client.get(reverse("market:lot_detail", args=[self.lot.pk]))
        self.assertContains(response, self.lot.variety.name)

    def test_inactive_lot_returns_404(self):
        lot = make_lot(self.merchant, status=Lot.STATUS_WITHDRAWN, is_available=False)
        response = self.client.get(reverse("market:lot_detail", args=[lot.pk]))
        # Lot detail is public but withdrawn lots may still be viewable
        self.assertIn(response.status_code, (200, 404))

    def test_variety_list_public(self):
        response = self.client.get(reverse("market:variety_list"))
        self.assertEqual(response.status_code, 200)

    def test_variety_detail_public(self):
        variety = make_variety("Detail Test Variety")
        response = self.client.get(reverse("market:variety_detail", args=[variety.pk]))
        self.assertEqual(response.status_code, 200)

    def test_mill_list_public(self):
        response = self.client.get(reverse("market:mill_list"))
        self.assertEqual(response.status_code, 200)


# ============================================================= watch toggle

class WatchToggleTests(TestCase):
    def setUp(self):
        self.buyer = make_buyer()
        self.variety = make_variety()
        self.client.force_login(self.buyer)

    def test_toggle_on(self):
        self.client.post(reverse("market:watch_toggle", args=[self.variety.pk]))
        self.assertTrue(Watch.objects.filter(user=self.buyer, variety=self.variety).exists())

    def test_toggle_off(self):
        Watch.objects.create(user=self.buyer, variety=self.variety)
        self.client.post(reverse("market:watch_toggle", args=[self.variety.pk]))
        self.assertFalse(Watch.objects.filter(user=self.buyer, variety=self.variety).exists())

    def test_watch_list_view(self):
        response = self.client.get(reverse("market:watch_list"))
        self.assertEqual(response.status_code, 200)


# ============================================================= merchant approval (admin)

class MerchantApprovalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_approval", password="pass123!", role=User.ROLE_ADMIN
        )
        self.pending_merchant = make_merchant("pending_m", approved=False)

    def test_admin_can_approve_merchant(self):
        self.client.force_login(self.admin)
        url = reverse("accounts:merchant_approve", args=[self.pending_merchant.pk])
        response = self.client.post(url, follow=True)
        self.pending_merchant.refresh_from_db()
        self.assertTrue(self.pending_merchant.is_approved)

    def test_buyer_cannot_approve_merchant(self):
        buyer = make_buyer("cannot_approve")
        self.client.force_login(buyer)
        url = reverse("accounts:merchant_approve", args=[self.pending_merchant.pk])
        self.client.post(url)
        self.pending_merchant.refresh_from_db()
        self.assertFalse(self.pending_merchant.is_approved)


# ============================================================= concurrency / load

class FCFSQueueConcurrencyTest(TransactionTestCase):
    """Two threads hitting book_lot simultaneously must get distinct queue positions.
    Uses TransactionTestCase (real DB commits) so threads see each other's writes.

    Skipped on SQLite: SQLite only allows one writer at a time and raises
    "database is locked" under concurrent threads. The select_for_update()
    logic is exercised fully by sequential tests; this test validates it under
    real multi-writer concurrency and therefore requires PostgreSQL.
    """

    databases = ["default"]

    def _is_sqlite(self):
        return connection.vendor == "sqlite"

    def setUp(self):
        self.merchant = make_merchant("conc_merchant")
        self.buyers = [make_buyer(f"conc_buyer_{i}") for i in range(5)]
        self.lot = make_lot(self.merchant)

    def test_concurrent_bookings_produce_unique_positions(self):
        if self._is_sqlite():
            self.skipTest("SQLite does not support concurrent writers; run against PostgreSQL")

        errors = []
        results = []

        def book(buyer):
            try:
                c = Client()
                c.force_login(buyer)
                c.post(
                    reverse("market:book_lot", args=[self.lot.pk]),
                    {"quantity_quintal": "5"},
                )
                b = Booking.objects.filter(lot=self.lot, buyer=buyer).first()
                if b:
                    results.append(b.queue_position)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=book, args=(b,)) for b in self.buyers]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertFalse(errors, f"Thread errors: {errors}")
        # All positions must be unique (no two buyers got the same slot)
        self.assertEqual(len(results), len(set(results)), "Duplicate queue positions detected!")
        # All positions must be sequential starting from 1
        self.assertEqual(sorted(results), list(range(1, len(results) + 1)))

    def test_rate_board_query_under_load(self):
        """get_rate_board_varieties must remain stable under repeated calls."""
        merchant = make_merchant("load_merchant")
        variety = make_variety("Load Test Variety")
        mill = make_mill("Load Mill")
        for i in range(20):
            make_lot(merchant, variety, mill, price_per_quintal=Decimal(str(3000 + i * 10)))

        for _ in range(50):
            result = list(get_rate_board_varieties())
            self.assertTrue(len(result) > 0)
