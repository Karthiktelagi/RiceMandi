"""
REST API tests — authentication, read endpoints, write endpoints,
permissions, OpenAPI schema availability.  # noqa: E501

Covers:  # noqa
  - GET /api/v1/            — health check
  - GET /api/v1/varieties/  — public list
  - GET /api/v1/lots/       — public list
  - POST /api/v1/auth/token/ — token auth
  - GET/POST /api/v1/bookings/
  - GET/PATCH /api/v1/negotiations/<pk>/
  - GET/POST /api/v1/enquiries/
  - GET /api/v1/schema/     — OpenAPI YAML available
  - GET /api/v1/docs/       — Swagger UI available
  - Security: unauthenticated access to write endpoints returns 401
"""
import uuid
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.chat.models import Conversation
from apps.market.models import Booking, Enquiry, Lot, Mill, Negotiation, Variety
from apps.notifications.models import Notification

User = get_user_model()


# ============================================================= helpers

def make_user(username, role=None, approved=True, **kw):
    u = User.objects.create_user(username=username, password="pass123!", **kw)
    if role:
        u.role = role
        u.is_approved = approved
        u.save()
    return u


def make_variety(name="API Variety"):
    return Variety.objects.create(name=name, category=Variety.CATEGORY_RICE, grade=Variety.GRADE_COMMON)


def make_mill(name="API Mill"):
    return Mill.objects.create(name=name, location="Bangalore", state="Karnataka")


def make_lot(merchant, variety=None, mill=None, **kwargs):
    variety = variety or make_variety(f"V-api-{merchant.pk}-{uuid.uuid4().hex[:6]}")
    mill = mill or make_mill(f"M-api-{merchant.pk}-{uuid.uuid4().hex[:6]}")
    defaults = dict(
        price_per_quintal=Decimal("3600.00"),
        quantity_quintal=Decimal("80.00"),
        arrival_date=date.today(),
        moisture_pct=Decimal("11.00"),
        broken_pct=Decimal("3.50"),
        status=Lot.STATUS_ACTIVE,
        is_available=True,
    )
    defaults.update(kwargs)
    return Lot.objects.create(merchant=merchant, variety=variety, mill=mill, **defaults)


# ============================================================= public endpoints

class APIRootTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_api_root_returns_200(self):
        response = self.client.get("/api/v1/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_api_root_returns_message(self):
        response = self.client.get("/api/v1/")
        self.assertIn("message", response.json())

    def test_api_root_includes_docs_link(self):
        response = self.client.get("/api/v1/")
        self.assertIn("docs", response.json())


class VarietyAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.v1 = make_variety("API Sona Masoori")
        self.v2 = make_variety("API BPT 5204")
        self.inactive = Variety.objects.create(
            name="Inactive API", category=Variety.CATEGORY_RICE,
            grade=Variety.GRADE_COMMON, is_active=False
        )

    def test_list_returns_200(self):
        response = self.client.get("/api/v1/varieties/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_excludes_inactive(self):
        response = self.client.get("/api/v1/varieties/")
        names = [v["name"] for v in response.json()["results"]]
        self.assertNotIn("Inactive API", names)

    def test_list_includes_active(self):
        response = self.client.get("/api/v1/varieties/")
        names = [v["name"] for v in response.json()["results"]]
        self.assertIn("API Sona Masoori", names)
        self.assertIn("API BPT 5204", names)

    def test_serializer_fields(self):
        response = self.client.get("/api/v1/varieties/")
        first = response.json()["results"][0]
        for field in ("id", "name", "category", "grade", "is_active"):
            self.assertIn(field, first)

    def test_no_auth_required(self):
        response = self.client.get("/api/v1/varieties/")
        self.assertNotEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class LotAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.merchant = make_user("api_merchant", role=User.ROLE_MERCHANT)
        self.lot = make_lot(self.merchant)

    def test_list_returns_200(self):
        response = self.client.get("/api/v1/lots/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_excludes_unavailable_lots(self):
        make_lot(self.merchant, is_available=False)
        response = self.client.get("/api/v1/lots/")
        for lot in response.json()["results"]:
            self.assertTrue(lot["is_available"])

    def test_lot_serializer_has_nested_names(self):
        response = self.client.get("/api/v1/lots/")
        lot = response.json()["results"][0]
        self.assertIn("variety_name", lot)
        self.assertIn("mill_name", lot)
        self.assertIn("merchant_name", lot)

    def test_pagination_present(self):
        response = self.client.get("/api/v1/lots/")
        data = response.json()
        self.assertIn("count", data)
        self.assertIn("results", data)


# ============================================================= token auth

class TokenAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="tokenuser", password="pass123!")

    def test_obtain_token_valid_credentials(self):
        response = self.client.post("/api/v1/auth/token/", {
            "username": "tokenuser", "password": "pass123!"
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.json())

    def test_obtain_token_bad_credentials(self):
        response = self.client.post("/api/v1/auth/token/", {
            "username": "tokenuser", "password": "wrongpassword"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_allows_authenticated_request(self):
        token_response = self.client.post("/api/v1/auth/token/", {
            "username": "tokenuser", "password": "pass123!"
        })
        token = token_response.json()["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)


# ============================================================= bookings API

class BookingAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.merchant = make_user("bk_merchant", role=User.ROLE_MERCHANT)
        self.buyer = make_user("bk_buyer", role=User.ROLE_BUYER)
        self.lot = make_lot(self.merchant)

    def test_unauthenticated_cannot_list_bookings(self):
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthenticated_cannot_create_booking(self):
        response = self.client.post("/api/v1/bookings/", {
            "lot": self.lot.pk, "quantity_quintal": "10"
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_buyer_can_create_booking(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post("/api/v1/bookings/", {
            "lot": self.lot.pk, "quantity_quintal": "15"
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Booking.objects.filter(lot=self.lot, buyer=self.buyer).exists())

    def test_booking_gets_queue_position_1(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post("/api/v1/bookings/", {
            "lot": self.lot.pk, "quantity_quintal": "15"
        })
        self.assertEqual(response.json()["queue_position"], 1)

    def test_second_buyer_gets_position_2(self):
        buyer2 = make_user("bk_buyer2", role=User.ROLE_BUYER)
        self.client.force_authenticate(user=self.buyer)
        self.client.post("/api/v1/bookings/", {"lot": self.lot.pk, "quantity_quintal": "15"})
        self.client.force_authenticate(user=buyer2)
        response = self.client.post("/api/v1/bookings/", {"lot": self.lot.pk, "quantity_quintal": "10"})
        self.assertEqual(response.json()["queue_position"], 2)

    def test_merchant_cannot_book_own_lot(self):
        self.client.force_authenticate(user=self.merchant)
        response = self.client.post("/api/v1/bookings/", {
            "lot": self.lot.pk, "quantity_quintal": "10"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_buyer_can_list_own_bookings(self):
        Booking.objects.create(
            lot=self.lot, buyer=self.buyer,
            quantity_quintal=Decimal("10"), queue_position=1,
            status=Booking.STATUS_PENDING,
        )
        self.client.force_authenticate(user=self.buyer)
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["count"], 1)

    def test_buyer_cannot_see_other_buyers_bookings(self):
        buyer2 = make_user("bk_buyer3", role=User.ROLE_BUYER)
        Booking.objects.create(
            lot=self.lot, buyer=buyer2,
            quantity_quintal=Decimal("10"), queue_position=1,
            status=Booking.STATUS_PENDING,
        )
        self.client.force_authenticate(user=self.buyer)
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.json()["count"], 0)


# ============================================================= negotiations API

class NegotiationAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.merchant = make_user("neg_merchant", role=User.ROLE_MERCHANT)
        self.buyer = make_user("neg_buyer", role=User.ROLE_BUYER)
        self.lot = make_lot(self.merchant)

    def test_unauthenticated_cannot_create_negotiation(self):
        response = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10"
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_buyer_can_create_negotiation(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10", "message": "Best price"
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Negotiation.objects.filter(lot=self.lot, buyer=self.buyer).exists())

    def test_merchant_cannot_negotiate_own_lot(self):
        self.client.force_authenticate(user=self.merchant)
        response = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_merchant_can_accept_via_patch(self):
        self.client.force_authenticate(user=self.buyer)
        create_resp = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10"
        })
        neg_id = create_resp.json()["id"]

        self.client.force_authenticate(user=self.merchant)
        response = self.client.patch(f"/api/v1/negotiations/{neg_id}/", {"action": "accept"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["status"], Negotiation.STATUS_ACCEPTED)

    def test_merchant_can_counter_via_patch(self):
        self.client.force_authenticate(user=self.buyer)
        create_resp = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10"
        })
        neg_id = create_resp.json()["id"]

        self.client.force_authenticate(user=self.merchant)
        response = self.client.patch(f"/api/v1/negotiations/{neg_id}/", {
            "action": "counter", "counter_price": "3450"
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["status"], Negotiation.STATUS_COUNTERED)
        self.assertEqual(Decimal(response.json()["merchant_price"]), Decimal("3450"))

    def test_buyer_cannot_respond_to_own_negotiation(self):
        self.client.force_authenticate(user=self.buyer)
        create_resp = self.client.post("/api/v1/negotiations/", {
            "lot": self.lot.pk, "buyer_price": "3400", "quantity_quintal": "10"
        })
        neg_id = create_resp.json()["id"]
        response = self.client.patch(f"/api/v1/negotiations/{neg_id}/", {"action": "accept"})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


# ============================================================= enquiries API

class EnquiryAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.merchant = make_user("enq_merchant", role=User.ROLE_MERCHANT)
        self.buyer = make_user("enq_buyer", role=User.ROLE_BUYER)
        self.lot = make_lot(self.merchant)

    def test_unauthenticated_cannot_create_enquiry(self):
        response = self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": "Any available?"
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_buyer_can_create_enquiry(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": "Any available stock?"
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Enquiry.objects.filter(lot=self.lot, buyer=self.buyer).exists())

    def test_enquiry_creates_notification(self):
        self.client.force_authenticate(user=self.buyer)
        self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": "Stock enquiry"
        })
        self.assertTrue(Notification.objects.filter(
            recipient=self.merchant, kind=Notification.KIND_ENQUIRY
        ).exists())

    def test_enquiry_creates_conversation(self):
        self.client.force_authenticate(user=self.buyer)
        self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": "Stock enquiry"
        })
        self.assertTrue(Conversation.objects.filter(
            buyer=self.buyer, merchant=self.merchant, lot=self.lot
        ).exists())

    def test_merchant_cannot_enquire_own_lot(self):
        self.client.force_authenticate(user=self.merchant)
        response = self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": "My own lot?"
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_empty_message_rejected(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post("/api/v1/enquiries/", {
            "lot": self.lot.pk, "message": ""
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ============================================================= OpenAPI schema

class OpenAPISchemaTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_schema_endpoint_returns_200(self):
        response = self.client.get("/api/v1/schema/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_swagger_ui_returns_200(self):
        response = self.client.get("/api/v1/docs/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_redoc_returns_200(self):
        response = self.client.get("/api/v1/redoc/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_schema_contains_booking_path(self):
        response = self.client.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi")
        self.assertIn(b"/api/v1/bookings/", response.content)

    def test_schema_contains_negotiation_path(self):
        response = self.client.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi")
        self.assertIn(b"/api/v1/negotiations/", response.content)
