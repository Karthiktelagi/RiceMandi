"""
Core app tests — home rate board, language toggle, context processors,
dashboard routing, middleware.
"""
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from apps.core.middleware import ContentSecurityPolicyMiddleware

User = get_user_model()


# ------------------------------------------------------------------ home page

class HomePageTests(TestCase):
    def test_home_returns_200(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)

    def test_home_uses_correct_template(self):
        response = self.client.get(reverse("core:home"))
        self.assertTemplateUsed(response, "core/home.html")

    def test_home_exposes_rate_board_context(self):
        response = self.client.get(reverse("core:home"))
        # The home view passes rate-board data as "varieties" (from get_rate_board_varieties)
        self.assertIn("varieties", response.context)

    def test_home_links_in_navbar(self):
        response = self.client.get(reverse("core:home"))
        content = response.content.decode()
        self.assertIn("/varieties/", content)
        self.assertIn("/mills/", content)

    def test_home_rate_board_formats_avg_price(self):
        from datetime import date
        from decimal import Decimal
        from apps.market.models import Lot, Mill, Variety

        merchant = User.objects.create_user(
            username="hbmerchant", password="pass123!", role=User.ROLE_MERCHANT, is_approved=True
        )
        variety = Variety.objects.create(
            name="Home Board Rice", category=Variety.CATEGORY_RICE, grade=Variety.GRADE_COMMON, is_active=True
        )
        mill = Mill.objects.create(name="HB Mill", location="Mysuru", state="Karnataka")
        Lot.objects.create(
            merchant=merchant,
            variety=variety,
            mill=mill,
            price_per_quintal=Decimal("3450.00"),
            quantity_quintal=Decimal("50"),
            arrival_date=date.today(),
            moisture_pct=Decimal("12.00"),
            broken_pct=Decimal("5.00"),
            status=Lot.STATUS_ACTIVE,
            is_available=True,
        )
        response = self.client.get(reverse("core:home"))
        content = response.content.decode()
        self.assertIn("3450.00", content)
        self.assertNotIn("3450.0000000000000000", content)


# ------------------------------------------------------------------ static pages

class StaticPagesTests(TestCase):
    def test_terms_page_ok(self):
        self.assertEqual(self.client.get(reverse("core:terms")).status_code, 200)

    def test_privacy_page_ok(self):
        self.assertEqual(self.client.get(reverse("core:privacy")).status_code, 200)


# ------------------------------------------------------------------ language toggle

class LanguageToggleTests(TestCase):
    def test_set_language_kn_redirects(self):
        response = self.client.get(reverse("core:set_language", args=["kn"]))
        self.assertIn(response.status_code, (301, 302))

    def test_set_language_en_redirects(self):
        response = self.client.get(reverse("core:set_language", args=["en"]))
        self.assertIn(response.status_code, (301, 302))

    def test_set_language_stores_session(self):
        self.client.get(reverse("core:set_language", args=["kn"]))
        self.assertEqual(self.client.session.get("django_language"), "kn")

    def test_set_language_persists_to_authenticated_user(self):
        user = User.objects.create_user(username="languser", password="pass123!")
        self.client.force_login(user)
        self.client.get(reverse("core:set_language", args=["kn"]))
        user.refresh_from_db()
        self.assertEqual(user.preferred_language, "kn")


# ------------------------------------------------------------------ dashboard routing

class DashboardRoutingTests(TestCase):
    def test_dashboard_redirects_anonymous_to_login(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertIn(response.status_code, (301, 302))

    def test_buyer_dashboard_renders(self):
        user = User.objects.create_user(
            username="dashbuyer", password="pass123!", role=User.ROLE_BUYER
        )
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:dashboard"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/dashboard_buyer.html")

    def test_merchant_dashboard_renders(self):
        user = User.objects.create_user(
            username="dashmerchant", password="pass123!",
            role=User.ROLE_MERCHANT, is_approved=True,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:dashboard"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/dashboard_merchant.html")

    def test_admin_dashboard_renders(self):
        user = User.objects.create_user(
            username="dashadmin", password="pass123!", role=User.ROLE_ADMIN
        )
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:dashboard"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/dashboard_admin.html")


# ------------------------------------------------------------------ CSP middleware

class CSPMiddlewareTests(TestCase):
    def test_csp_header_absent_in_debug(self):
        """In DEBUG mode the middleware is not registered — header must be absent."""
        response = self.client.get(reverse("core:home"))
        self.assertNotIn("Content-Security-Policy", response)

    @override_settings(
        CONTENT_SECURITY_POLICY="default-src 'self';",
        MIDDLEWARE=[
            "django.middleware.security.SecurityMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.common.CommonMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.contrib.messages.middleware.MessageMiddleware",
            "apps.core.middleware.ContentSecurityPolicyMiddleware",
            "allauth.account.middleware.AccountMiddleware",
        ],
    )
    def test_csp_header_present_when_middleware_active(self):
        response = self.client.get(reverse("core:home"))
        self.assertIn("Content-Security-Policy", response)
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])

    def test_health_check_endpoint(self):
        for url in ("/healthz", "/health/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"status": "ok"})
