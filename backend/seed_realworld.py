"""
seed_realworld.py — Populates the SQLite dev database with realistic
Karnataka APMC rice-market data for local development and demo.

Run:
    cd RiceMandi/backend
    python seed_realworld.py

Safe to re-run: existing records are detected and skipped.
"""
import os
import sys
import random
from datetime import date, timedelta
from decimal import Decimal

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.db import transaction
from apps.accounts.models import User
from apps.market.models import (
    Booking, Enquiry, Lot, MarketTrend, Mill,
    Negotiation, PriceAlert, PriceRecord, TraderRating, Variety, Watch,
)
from apps.chat.models import Conversation, Message
from apps.notifications.models import Notification

random.seed(42)

# ─────────────────────────────────────────── helpers

import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def p(msg): print(f"  {msg}")

def get_or_create_user(username, password, role, is_approved=True, **kw):
    u, created = User.objects.get_or_create(
        username=username,
        defaults=dict(role=role, is_approved=is_approved, **kw),
    )
    if created:
        u.set_password(password)
        u.save()
        p(f"Created user: {username} ({role})")
    return u

# ─────────────────────────────────────────── 1. USERS

print("\n── Users ──────────────────────────────────")

admin = get_or_create_user(
    "admin", "admin123", User.ROLE_ADMIN,
    email="admin@ricemandi.com", first_name="Admin", last_name="RiceMandi",
    phone="9900000001", is_staff=True, is_superuser=True,
)

MERCHANTS = [
    ("rice_traders",   "pass@1234", "Rice Mill Traders Pvt Ltd",   "29AABCT1332L1Z5", "9845000001"),
    ("krishna_rice",   "pass@1234", "Krishna Rice Industries",      "29AAACK1234M1Z6", "9845000002"),
    ("lakshmi_mills",  "pass@1234", "Lakshmi Mills & Exports",      "29AAACL5678N1Z7", "9845000003"),
    ("raichur_grains", "pass@1234", "Raichur Grains Pvt Ltd",       "29AAACR2345P1Z8", "9845000004"),
    ("vijaya_rice",    "pass@1234", "Vijaya Rice & Food Products",  "29AAACV6789Q1Z9", "9845000005"),
]

merchants = []
for uname, pwd, biz, gst, phone in MERCHANTS:
    m = get_or_create_user(
        uname, pwd, User.ROLE_MERCHANT, is_approved=True,
        business_name=biz, gst_number=gst, phone=phone,
        email=f"{uname}@example.com",
    )
    merchants.append(m)

BUYERS = [
    ("raju_buyer",    "pass@1234", "9900000011", "Raju",    "Reddy"),
    ("priya_buyer",   "pass@1234", "9900000012", "Priya",   "Sharma"),
    ("mohan_buyer",   "pass@1234", "9900000013", "Mohan",   "Kulkarni"),
    ("sunita_buyer",  "pass@1234", "9900000014", "Sunita",  "Nair"),
    ("vikram_buyer",  "pass@1234", "9900000015", "Vikram",  "Hegde"),
    ("ananya_buyer",  "pass@1234", "9900000016", "Ananya",  "Desai"),
    ("ramesh_buyer",  "pass@1234", "9900000017", "Ramesh",  "Patil"),
]

buyers = []
for uname, pwd, phone, fn, ln in BUYERS:
    b = get_or_create_user(
        uname, pwd, User.ROLE_BUYER,
        phone=phone, first_name=fn, last_name=ln,
        email=f"{uname}@example.com",
    )
    buyers.append(b)

# ─────────────────────────────────────────── 2. MILLS

print("\n── Mills ───────────────────────────────────")

MILL_DATA = [
    ("Karnataka Rice Mills Co",         "Raichur",      "Karnataka",  "9080001001", 500),
    ("Andhra Pradesh Rice Mills",        "Kurnool",      "Andhra Pradesh", "9080001002", 400),
    ("Gulbarga Modern Rice Mill",        "Kalaburagi",   "Karnataka",  "9080001003", 300),
    ("Mysore Agro Industries",           "Mysuru",       "Karnataka",  "9080001004", 350),
    ("Bellary Rice Processing Unit",     "Ballari",      "Karnataka",  "9080001005", 450),
    ("Davangere Paddy Mill",             "Davanagere",   "Karnataka",  "9080001006", 280),
    ("Tanjavur Delta Mills",             "Thanjavur",    "Tamil Nadu", "9080001007", 600),
    ("Nellore Export Quality Mill",      "Nellore",      "Andhra Pradesh", "9080001008", 500),
]

mills = []
for name, loc, state, phone, cap in MILL_DATA:
    mill, created = Mill.objects.get_or_create(
        name=name,
        defaults=dict(location=loc, state=state, contact_phone=phone, capacity_quintal_per_day=cap),
    )
    if created:
        p(f"Created mill: {name}")
    mills.append(mill)

# ─────────────────────────────────────────── 3. LOTS (realistic APMC prices in Rs/quintal)

print("\n── Lots ────────────────────────────────────")

# (variety_name, merchant_idx, mill_idx, price/q, qty_q, moisture, broken, featured, notes)
LOT_DATA = [
    # Basmati varieties (premium)
    ("Basmati 370",         0, 0, "7800.00", "120", "11.5", "2.0",  True,  "Long grain, aged 1 yr, export quality"),
    ("Pusa Basmati 1121",   0, 1, "7200.00", "200", "12.0", "2.5",  True,  "Fresh crop, good aroma"),
    ("Pusa Basmati 1509",   1, 2, "6400.00", "150", "12.5", "3.0",  True,  "Slim grain, medium aroma"),
    ("Dehraduni Basmati",   1, 0, "8100.00",  "80", "11.0", "1.5",  True,  "Premium quality, direct from mill"),
    # Sona varieties
    ("Sona Masuri",         2, 3, "3400.00", "300", "13.0", "4.0",  False, "South India classic, medium grain"),
    ("Sona Masuri",         3, 4, "3250.00", "400", "13.5", "4.5",  False, "Bulk quantity available"),
    ("HMT Sona",            2, 5, "3600.00", "180", "12.5", "3.5",  False, "HMT variety, good texture"),
    # Short grain / common
    ("Swarna",              4, 6, "3100.00", "500", "14.0", "5.0",  False, "High yield variety, West Bengal origin"),
    ("MTU 7029",            3, 2, "3200.00", "350", "13.5", "4.0",  False, "Uniform grain, moisture checked"),
    ("MTU 1010",            4, 3, "3300.00", "280", "13.0", "3.5",  False, "Popular in Andhra & Telangana markets"),
    ("BPT 5204",            0, 7, "3650.00", "220", "12.0", "3.0",  True,  "BPT rice, restaurant grade"),
    ("BPT 5204",            1, 1, "3550.00", "180", "12.5", "3.5",  False, "Direct from Andhra mill"),
    # Broken & bran
    ("BPT 5204 Paddy",      2, 4, "1800.00", "600", "14.5", "0.0",  False, "Paddy for milling, fresh harvest"),
    # IR varieties
    ("IR 64",               3, 5, "2900.00", "400", "14.0", "6.0",  False, "Parboiled available on request"),
    ("IR 36",               4, 0, "2750.00", "500", "14.5", "7.0",  False, "Mass market variety"),
    # ADT varieties
    ("ADT-36",              1, 6, "3450.00", "160", "12.5", "3.5",  False, "Tamil Nadu ADT, full white"),
    ("ADT-43",              2, 7, "3550.00", "140", "12.0", "3.0",  False, "New crop, good quality"),
    # Ponni varieties
    ("Ponni",               3, 3, "3700.00", "200", "12.0", "3.0",  True,  "Tamil Nadu Ponni, restaurant quality"),
    ("Improved Ponni",      0, 2, "3800.00", "150", "11.5", "2.5",  True,  "Long grain Improved Ponni"),
    # Jeerga samba & specialty
    ("Jeerga Samba",        4, 1, "5200.00",  "60", "11.0", "2.0",  True,  "Small grain specialty rice"),
    ("Gobindobhog",         1, 4, "6800.00",  "40", "10.5", "1.5",  True,  "Aromatic Bengali variety"),
    # Karnataka specific
    ("Sharbati",            2, 5, "7000.00",  "90", "11.5", "2.0",  True,  "MP Sharbati, golden grain"),
    ("CR-1009",             3, 6, "3300.00", "250", "13.0", "4.0",  False, "Central Research variety"),
    ("CO-43",               4, 7, "3150.00", "320", "13.5", "4.5",  False, "Coimbatore variety, medium grain"),
]

lots = []
today = date.today()
for i, (vname, m_idx, mill_idx, price, qty, moisture, broken, featured, notes) in enumerate(LOT_DATA):
    try:
        variety = Variety.objects.get(name=vname)
    except Variety.DoesNotExist:
        p(f"  SKIP lot — variety not found: {vname}")
        continue

    merchant = merchants[m_idx % len(merchants)]
    mill = mills[mill_idx % len(mills)]
    arrival = today - timedelta(days=random.randint(0, 7))

    lot, created = Lot.objects.get_or_create(
        merchant=merchant,
        variety=variety,
        mill=mill,
        price_per_quintal=Decimal(price),
        defaults=dict(
            quantity_quintal=Decimal(qty),
            arrival_date=arrival,
            moisture_pct=Decimal(moisture),
            broken_pct=Decimal(broken),
            grain_length_mm=Decimal(str(round(random.uniform(5.5, 8.5), 1))),
            milling_pct=Decimal(str(round(random.uniform(60, 72), 1))),
            notes=notes,
            is_available=True,
            is_featured=featured,
            status=Lot.STATUS_ACTIVE,
        ),
    )
    if created:
        p(f"Created lot: {variety.name} @ Rs{price}/q by {merchant.business_name}")
    lots.append(lot)

# ─────────────────────────────────────────── 4. BOOKINGS

print("\n── Bookings ────────────────────────────────")

BOOKING_SCENARIOS = [
    # (lot_idx, buyer_idx, qty, status, queue_pos)
    (0,  0, "20", "confirmed", 1),
    (0,  1, "15", "pending",   2),
    (1,  2, "30", "confirmed", 1),
    (1,  3, "25", "pending",   2),
    (2,  4, "10", "confirmed", 1),
    (4,  5, "50", "pending",   1),
    (4,  6, "40", "pending",   2),
    (5,  0, "60", "confirmed", 1),
    (7,  1, "80", "pending",   1),
    (8,  2, "45", "confirmed", 1),
    (9,  3, "35", "pending",   1),
    (10, 4, "25", "confirmed", 1),
    (11, 5, "20", "pending",   2),
    (12, 6, "90", "pending",   1),
    (13, 0, "55", "confirmed", 1),
    (14, 1, "70", "pending",   1),
    (16, 2, "30", "confirmed", 1),
    (17, 3, "20", "completed", 1),
    (18, 4, "15", "completed", 1),
    (19, 5, "10", "confirmed", 1),
]

bookings = []
for lot_idx, buyer_idx, qty, status, qpos in BOOKING_SCENARIOS:
    if lot_idx >= len(lots) or buyer_idx >= len(buyers):
        continue
    lot = lots[lot_idx]
    buyer = buyers[buyer_idx]
    b, created = Booking.objects.get_or_create(
        lot=lot, buyer=buyer,
        defaults=dict(quantity_quintal=Decimal(qty), queue_position=qpos, status=status),
    )
    if created:
        p(f"Created booking: {buyer.username} → {lot.variety.name} #{qpos} ({status})")
    bookings.append(b)

# ─────────────────────────────────────────── 5. NEGOTIATIONS

print("\n── Negotiations ────────────────────────────")

NEG_SCENARIOS = [
    # (lot_idx, buyer_idx, buyer_price, counter, qty, status, msg)
    (0,  2, "7500.00", None,     "25", "pending",   "Can you give 7500? I'll take 25q immediately."),
    (0,  3, "7400.00", "7650.00","20", "countered",  "Minimum I can do is 7650."),
    (1,  4, "6900.00", None,     "30", "pending",   "Market rate is 6900, please consider."),
    (3,  5, "7800.00", "8000.00","15", "countered",  "Quality is export grade, 8000 is fair."),
    (3,  6, "7700.00", None,     "20", "accepted",  "7700 accepted, please confirm booking."),
    (4,  0, "3200.00", "3350.00","50", "countered",  "Best I can offer is 3350."),
    (5,  1, "3100.00", None,     "80", "rejected",  "Sorry, can't go below cost."),
    (10, 2, "3500.00", "3600.00","30", "countered",  "My BPT is restaurant grade, 3600 final."),
    (10, 3, "3600.00", None,     "25", "accepted",  "Agreed at 3600."),
    (17, 0, "5000.00", None,     "10", "pending",   "Jeerga Samba is rare, 5000 is fair value."),
    (21, 4, "6700.00", "6900.00","12", "countered",  "Sharbati from MP is 7000, 6900 final."),
]

negotiations = []
for lot_idx, buyer_idx, b_price, m_price, qty, status, msg in NEG_SCENARIOS:
    if lot_idx >= len(lots) or buyer_idx >= len(buyers):
        continue
    lot = lots[lot_idx]
    buyer = buyers[buyer_idx]
    n, created = Negotiation.objects.get_or_create(
        lot=lot, buyer=buyer,
        defaults=dict(
            merchant=lot.merchant,
            buyer_price=Decimal(b_price),
            merchant_price=Decimal(m_price) if m_price else None,
            quantity_quintal=Decimal(qty),
            message=msg,
            status=status,
        ),
    )
    if created:
        p(f"Created negotiation: {buyer.username} ↔ {lot.merchant.business_name} @ {b_price} ({status})")
    negotiations.append(n)

# ─────────────────────────────────────────── 6. ENQUIRIES + CONVERSATIONS + MESSAGES

print("\n── Enquiries / Chat ────────────────────────")

ENQUIRY_SCENARIOS = [
    # (lot_idx, buyer_idx, message, qty_wanted)
    (0,  5, "Is the Basmati 370 export certified? Do you have FSSAI certificate?", "30"),
    (1,  6, "Can you arrange delivery to Bangalore? What is loading charge?", "50"),
    (2,  0, "What is the current moisture level? Need below 12% for my requirement.", "20"),
    (3,  1, "Is Dehraduni Basmati available in vacuum pack? Need 80q urgently.", "80"),
    (4,  2, "Sona Masuri required for hotel chain. Can you supply weekly 100q?", "100"),
    (7,  3, "Swarna rice for export — do you have phyto-sanitary certificate?", "200"),
    (10, 4, "BPT 5204 for restaurant — can you send 5 kg sample first?", "0"),
    (13, 5, "IR 64 parboiled — when can you dispatch from Raichur?", "60"),
    (17, 6, "Ponni rice for South Indian restaurant chain — ongoing supply?", "150"),
    (19, 0, "Jeerga Samba — do you do retail packaging of 5 kg and 10 kg?", "20"),
]

for lot_idx, buyer_idx, message, qty_w in ENQUIRY_SCENARIOS:
    if lot_idx >= len(lots) or buyer_idx >= len(buyers):
        continue
    lot = lots[lot_idx]
    buyer = buyers[buyer_idx]
    merchant = lot.merchant

    enq, e_created = Enquiry.objects.get_or_create(
        lot=lot, buyer=buyer,
        defaults=dict(
            message=message,
            quantity_wanted=Decimal(qty_w) if qty_w and qty_w != "0" else None,
            status=Enquiry.STATUS_OPEN,
        ),
    )
    if e_created:
        p(f"Created enquiry: {buyer.username} → {lot.variety.name}")

    conv, c_created = Conversation.objects.get_or_create(
        buyer=buyer, merchant=merchant, lot=lot
    )

    # Seed conversation thread
    if c_created:
        Message.objects.create(conversation=conv, sender=buyer,    body=message)
        replies = [
            f"Hello {buyer.first_name}, thank you for your interest in {lot.variety.name}.",
            "Yes, we can arrange the quality certificate. Please share your requirement details.",
        ]
        for reply in replies:
            Message.objects.create(conversation=conv, sender=merchant, body=reply)
        Message.objects.create(
            conversation=conv, sender=buyer,
            body="Thank you! I will confirm my final order by tomorrow evening."
        )
        p(f"Created conversation + 4 messages: {buyer.username} ↔ {merchant.business_name}")

# ─────────────────────────────────────────── 7. TRADER RATINGS

print("\n── Trader Ratings ──────────────────────────")

RATING_SCENARIOS = [
    # (booking_idx, stars, comment) — only completed or confirmed bookings
    (17, 5, "Excellent quality Ponni rice. Delivery on time. Highly recommended."),
    (18, 5, "Improved Ponni was exactly as described. Great aroma and texture."),
    (2,  4, "Good quality Pusa Basmati. Slight delay in dispatch but quality was good."),
    (7,  4, "Sona Masuri confirmed. Mill is responsive and professional."),
    (14, 3, "IR 64 quality was average. Expected better moisture content."),
]

for b_idx, stars, comment in RATING_SCENARIOS:
    if b_idx >= len(bookings):
        continue
    booking = bookings[b_idx]
    r, created = TraderRating.objects.get_or_create(
        rater=booking.buyer,
        rated=booking.lot.merchant,
        lot=booking.lot,
        defaults=dict(rating=stars, comment=comment),
    )
    if created:
        p(f"Created rating: {booking.buyer.username} → {booking.lot.merchant.business_name} ★{stars}")

# ─────────────────────────────────────────── 8. WATCHLIST

print("\n── Watchlist ───────────────────────────────")

WATCH_DATA = [
    ("raju_buyer",   "Basmati 370",      "7500.00"),
    ("raju_buyer",   "Sona Masuri",      "3200.00"),
    ("priya_buyer",  "Pusa Basmati 1121","7000.00"),
    ("priya_buyer",  "BPT 5204",         "3400.00"),
    ("mohan_buyer",  "Ponni",            "3600.00"),
    ("mohan_buyer",  "Jeerga Samba",     "5000.00"),
    ("sunita_buyer", "Dehraduni Basmati","7900.00"),
    ("vikram_buyer", "Swarna",           "3000.00"),
    ("vikram_buyer", "IR 64",            "2800.00"),
    ("ananya_buyer", "Gobindobhog",      "6500.00"),
    ("ramesh_buyer", "MTU 7029",         "3100.00"),
    ("ramesh_buyer", "Sharbati",         "6800.00"),
]

for uname, vname, target in WATCH_DATA:
    try:
        user = User.objects.get(username=uname)
        variety = Variety.objects.get(name=vname)
        w, created = Watch.objects.get_or_create(
            user=user, variety=variety,
            defaults=dict(target_price=Decimal(target)),
        )
        if created:
            p(f"Watch: {uname} → {vname} (target Rs{target})")
    except (User.DoesNotExist, Variety.DoesNotExist):
        pass

# ─────────────────────────────────────────── 9. PRICE ALERTS

print("\n── Price Alerts ────────────────────────────")

ALERT_DATA = [
    ("raju_buyer",   "Basmati 370",       "7400.00"),
    ("priya_buyer",  "Pusa Basmati 1121", "6800.00"),
    ("mohan_buyer",  "Sona Masuri",       "3100.00"),
    ("sunita_buyer", "BPT 5204",          "3400.00"),
    ("vikram_buyer", "Swarna",            "2900.00"),
    ("ananya_buyer", "IR 64",             "2700.00"),
    ("ramesh_buyer", "Ponni",             "3500.00"),
]

from apps.market.models import PriceAlert
for uname, vname, target in ALERT_DATA:
    try:
        user = User.objects.get(username=uname)
        variety = Variety.objects.get(name=vname)
        a, created = PriceAlert.objects.get_or_create(
            user=user, variety=variety, target_price=Decimal(target),
        )
        if created:
            p(f"Alert: {uname} → {vname} @ Rs{target}")
    except (User.DoesNotExist, Variety.DoesNotExist):
        pass

# ─────────────────────────────────────────── 10. MARKET TREND HISTORY (30 days)

print("\n── Market Trend History (30 days) ──────────")

TREND_VARIETIES = [
    ("Basmati 370",       7200, 8200, 350),
    ("Pusa Basmati 1121", 6600, 7600, 420),
    ("Sona Masuri",       3000, 3700, 900),
    ("BPT 5204",          3300, 3900, 600),
    ("Swarna",            2800, 3400, 1100),
    ("Ponni",             3400, 4000, 500),
    ("MTU 7029",          3000, 3600, 700),
    ("IR 64",             2600, 3200, 800),
    ("Sharbati",          6400, 7400, 200),
    ("Jeerga Samba",      4800, 5600, 150),
]

created_trends = 0
for vname, base_low, base_high, base_vol in TREND_VARIETIES:
    try:
        variety = Variety.objects.get(name=vname)
    except Variety.DoesNotExist:
        continue

    for days_ago in range(30, 0, -1):
        trend_date = today - timedelta(days=days_ago)
        if MarketTrend.objects.filter(variety=variety, date=trend_date).exists():
            continue

        # Simulate realistic daily price movement (±2% random walk)
        noise = random.uniform(-0.02, 0.02)
        mid = (base_low + base_high) / 2 * (1 + noise)
        spread = (base_high - base_low) * 0.3
        avg = Decimal(str(round(mid, 2)))
        min_p = Decimal(str(round(mid - spread / 2, 2)))
        max_p = Decimal(str(round(mid + spread / 2, 2)))
        vol = Decimal(str(round(base_vol * random.uniform(0.7, 1.3), 2)))

        MarketTrend.objects.create(
            variety=variety, date=trend_date,
            avg_price=avg, min_price=min_p, max_price=max_p, volume_quintal=vol,
        )
        created_trends += 1

p(f"Created {created_trends} trend records across {len(TREND_VARIETIES)} varieties × 30 days")

# ─────────────────────────────────────────── 11. NOTIFICATIONS

print("\n── Notifications ───────────────────────────")

NOTIF_DATA = [
    ("raju_buyer",    "approval",   "Welcome to RiceMandi!",       "Your account has been verified. Start exploring live rates.", "/"),
    ("priya_buyer",   "new_lot",    "New Ponni Lot Posted",         "Vijaya Rice posted 200q Ponni at Rs3700/q — act fast!",       "/lots/"),
    ("mohan_buyer",   "price_drop", "Price Drop: Swarna",          "Swarna is now available at Rs3100/q — your target is Rs3000.", "/varieties/"),
    ("sunita_buyer",  "enquiry",    "Reply to your Basmati enquiry","Rice Mill Traders replied to your enquiry.",                  "/chat/"),
    ("vikram_buyer",  "message",    "New message from Krishna Rice","You have 2 unread messages.",                                 "/chat/"),
    ("ananya_buyer",  "new_lot",    "New Gobindobhog Lot",          "Fresh Gobindobhog from Bengal — only 40q available.",        "/lots/"),
    ("ramesh_buyer",  "price_drop", "Price Drop: IR 64",           "IR 64 dropped to Rs2750/q in Raichur APMC.",                 "/varieties/"),
    ("rice_traders",  "enquiry",    "New Enquiry on Basmati 370",  "raju_buyer enquired about your Basmati 370 lot.",            "/merchant/lots/"),
    ("krishna_rice",  "enquiry",    "New Enquiry on Pusa 1509",    "mohan_buyer wants 20q Pusa Basmati 1509.",                   "/merchant/lots/"),
    ("lakshmi_mills", "approval",   "Merchant Account Approved",   "Your merchant account has been approved. Start posting lots!","/"),
]

for uname, kind, title, body, url in NOTIF_DATA:
    try:
        user = User.objects.get(username=uname)
        n, created = Notification.objects.get_or_create(
            recipient=user, kind=kind, title=title,
            defaults=dict(body=body, url=url, is_read=False),
        )
        if created:
            p(f"Notification → {uname}: {title[:40]}")
    except User.DoesNotExist:
        pass

# ─────────────────────────────────────────── FINAL SNAPSHOT

print("\n═══════════════════════════════════════════════")
print("DATABASE SNAPSHOT AFTER SEED")
print("═══════════════════════════════════════════════")
from apps.market.models import PriceAlert
print(f"  Users:          {User.objects.count():>5}  (buyers={User.objects.filter(role='buyer').count()}, merchants={User.objects.filter(role='merchant').count()}, admin={User.objects.filter(role='admin').count()})")
print(f"  Varieties:      {Variety.objects.count():>5}  ({Variety.objects.filter(is_active=True).count()} active)")
print(f"  Mills:          {Mill.objects.count():>5}")
print(f"  Lots:           {Lot.objects.count():>5}  ({Lot.objects.filter(status='active', is_available=True).count()} live, {Lot.objects.filter(is_featured=True).count()} featured)")
print(f"  Bookings:       {Booking.objects.count():>5}")
print(f"  Negotiations:   {Negotiation.objects.count():>5}")
print(f"  Enquiries:      {Enquiry.objects.count():>5}")
print(f"  Conversations:  {Conversation.objects.count():>5}")
print(f"  Messages:       {Message.objects.count():>5}")
print(f"  Watches:        {Watch.objects.count():>5}")
print(f"  Price Alerts:   {PriceAlert.objects.count():>5}")
print(f"  Trader Ratings: {TraderRating.objects.count():>5}")
print(f"  Market Trends:  {MarketTrend.objects.count():>5}")
print(f"  Notifications:  {Notification.objects.count():>5}")
print("\n── Login credentials ──────────────────────────")
print("  admin    / admin123   (superuser)")
for uname, pwd, biz, *_ in MERCHANTS:
    print(f"  {uname:<16} / pass@1234  (merchant — {biz})")
for uname, pwd, *_ in BUYERS:
    print(f"  {uname:<16} / pass@1234  (buyer)")
print()
