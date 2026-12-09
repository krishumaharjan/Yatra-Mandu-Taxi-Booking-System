"""
Yatra Mandu (यात्रा मण्डु) - taxi app: sign-in plus a Pathao-style customer home, 4K-ready desktop layout.
English by default, Nepali via the switch (top-right). Each role signs in differently:

    Customer  mobile + password   (or a one-time code, or a forgot-password reset)
    Driver    mobile + one-time code, no password
    Admin     admin ID + password, then a 6-digit authenticator code (2-step)

Demo accounts (in memory only; swap AuthService's dict for your database):
    customer 9800000001 / yatra123     driver 9800000002     admin  admin / Yatra@123

Run:  python yatra_mandu.py                  window sized to your screen (about 2560x1600 on 4K)
      python yatra_mandu.py --full           full screen, scaled to fit (Esc to quit)
      YATRA_SCALE=2 python yatra_mandu.py    force a scale (1 = 1280x800)
Standard library only.
"""

import hashlib
import hmac
import math
import os
import random
import re
import secrets
import struct
import sys
import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from tkinter import font as tkfont, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import taxi_core as tc                          # shared data model, text files and booking rules

try:                                            # crisp text on Windows 4K / high-DPI screens
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

CRIMSON, CRIMSON_DARK, CRIMSON_SOFT = "#DC143C", "#B3102F", "#F7B6C2"
DEEP_BLUE, NAVY, GOLD = "#003893", "#0B1B4D", "#F4B400"
CREAM, INK, MUTED, BORDER = "#FFF8EC", "#1E1B2E", "#7E7890", "#E6DCCB"
FLAGS = ("#1E5FD0", "#FFFFFF", "#E5322D", "#2EA04A", "#F4C20D")    # prayer flags: blue, white, red, green, yellow
BASE_W, BASE_H, HERO_W, FW = 1280, 800, 700, 400                    # design size; everything is multiplied by S
OTP_LEN, RESEND_SECONDS = 6, 30
S, NE, FT, FB = 1.0, False, "Helvetica", "Helvetica"                # scale, Nepali on?, title font, body font


def px(n):
    return max(1, round(n * S)) if n > 0 else 0


def fnt(size, weight="normal", title=False):
    return ((FB if NE else FT) if title else FB, -px(size), weight)      # negative size = pixels


def scaled(pk):
    f = lambda v: tuple(px(x) for x in v) if isinstance(v, tuple) else px(v)
    return {k: f(v) if k in ("padx", "pady", "ipadx", "ipady") else v for k, v in pk.items()}


def mix(a, b, t):
    a, b = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def rr_pts(x1, y1, x2, y2, r, n=6):
    """Outline of a rounded rectangle: n+1 points on each corner arc."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = []
    for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


def rrect(c, x1, y1, x2, y2, r, **kw):
    return c.create_polygon(rr_pts(x1, y1, x2, y2, r), **kw)


def pick_font(*names):
    have = set(tkfont.families())
    return next((n for n in names if n in have), "Helvetica")


def valid_phone(p):
    return re.fullmatch(r"9[78]\d{8}", p) is not None       # Nepali mobiles: 97/98 + 8 digits


def totp(secret, at=None):
    """6-digit authenticator code (RFC 6238, 30 s steps) - works with Google Authenticator and friends."""
    h = hmac.new(secret, struct.pack(">Q", int((at or time.time()) // 30)), "sha1").digest()
    o = h[-1] & 15
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** 6:06d}"


# ------------------------------------------------------------ text: key -> (English, Nepali)
T = {
    "window": ("Yatra Mandu", "यात्रा मण्डु"), "hello": ("Namaste", "नमस्ते"),
    "brand": ("Yatra Mandu", "यात्रा मण्डु"), "brand_alt": ("यात्रा मण्डु", "Yatra Mandu"),
    "tagline": ("Your ride, right on time", "तपाईंको सवारी, ठीक समयमा"),
    "hero_sub": ("Taxi rides across the whole valley", "उपत्यकाभरि ट्याक्सी सवारी"),
    "role_customer": ("Customer", "ग्राहक"), "role_driver": ("Driver", "चालक"), "role_admin": ("Admin", "प्रशासक"),
    "login_title": ("Welcome back", "फेरि स्वागत छ"),
    "sub_customer": ("Log in with your mobile number and password.", "मोबाइल नम्बर र पासवर्डबाट लगइन गर्नुहोस्।"),
    "sub_driver": ("Drivers sign in with a one-time code. No password needed.",
                   "चालकहरू एकपटकको कोडबाट लगइन गर्छन्। पासवर्ड चाहिँदैन।"),
    "sub_admin": ("Staff only. Sign in with your admin ID, then confirm with your authenticator app.",
                  "कर्मचारी मात्र। एडमिन आईडीले लगइन गरेपछि अथेन्टिकेटर एपबाट पुष्टि गर्नुहोस्।"),
    "phone": ("Mobile number", "मोबाइल नम्बर"), "pw": ("Password", "पासवर्ड"), "admin_id": ("Admin ID", "एडमिन आईडी"),
    "forgot": ("Forgot password?", "पासवर्ड बिर्सनुभयो?"),
    "login_btn": ("Let's go  →", "जाऔँ  →"), "send_code": ("Send code  →", "कोड पठाउनुहोस्  →"),
    "continue_btn": ("Continue  →", "जारी राख्नुहोस्  →"), "or": ("  or  ", "  वा  "),
    "otp_login": ("Log in with a one-time code", "एकपटकको कोडबाट लगइन गर्नुहोस्"),
    "new_here": ("New here?", "नयाँ हुनुहुन्छ?"), "signup_link": (" Sign up", " साइन अप गर्नुहोस्"),
    "drive_with": ("Want to drive with us?", "हामीसँग गाडी चलाउन चाहनुहुन्छ?"),
    "drive_join": (" Join as a driver", " चालकको रूपमा जोडिनुहोस्"),
    "admin_note": ("Admin accounts are created by the Yatra Mandu team. Lost access? Contact the super admin.",
                   "एडमिन खाता यात्रा मण्डु टोलीले बनाउँछ। पहुँच गुमेको भए सुपर एडमिनलाई सम्पर्क गर्नुहोस्।"),
    "terms": ("By continuing, you agree to our Terms of Service and Privacy Policy.",
              "जारी राख्दा तपाईं हाम्रो सेवाका सर्त तथा गोपनीयता नीतिमा सहमत हुनुहुन्छ।"),
    "su_title": ("Create account", "खाता बनाउनुहोस्"),
    "su_sub": ("Sign up as a customer or a driver.", "ग्राहक वा चालकको रूपमा साइन अप गर्नुहोस्।"),
    "name": ("Full name", "पूरा नाम"), "plate": ("Vehicle number", "गाडी नम्बर"), "su_btn": ("Sign up", "साइन अप"),
    "have_acc": ("Already have an account?", "पहिले नै खाता छ?"), "login_link": (" Log in", " लगइन गर्नुहोस्"),
    "otp_title": ("Verify your number", "नम्बर प्रमाणित गर्नुहोस्"),
    "otp_sub": ("Enter the 6-digit code we sent to", "हामीले पठाएको ६ अङ्कको कोड राख्नुहोस्"),
    "tfa_title": ("Two-step check", "दुई-चरणे जाँच"),
    "tfa_sub": ("Open your authenticator app and enter the 6-digit code for",
                "आफ्नो अथेन्टिकेटर एपमा देखिएको ६ अङ्कको कोड राख्नुहोस्:"),
    "change": ("Change", "परिवर्तन"), "verify": ("Verify", "प्रमाणित गर्नुहोस्"),
    "resend_in": ("Resend code in {s}", "कोड फेरि पठाउन {s} पर्खनुहोस्"),
    "resend": ("Resend code", "कोड फेरि पठाउनुहोस्"),
    "demo_code": ("Demo code: {code}", "डेमो कोड: {code}"),
    "demo_tfa": ("Demo authenticator code: {code}", "डेमो अथेन्टिकेटर कोड: {code}"),
    "np_title": ("Set new password", "नयाँ पासवर्ड राख्नुहोस्"),
    "np_sub": ("Pick something strong that you'll remember.", "तपाईंलाई याद हुने बलियो पासवर्ड रोज्नुहोस्।"),
    "np": ("New password", "नयाँ पासवर्ड"), "cp": ("Confirm password", "पासवर्ड पुष्टि गर्नुहोस्"),
    "np_btn": ("Save password", "पासवर्ड सेभ गर्नुहोस्"), "done_btn": ("Continue", "जारी राख्नुहोस्"),
    "show": ("Show", "देखाउनुहोस्"), "hide": ("Hide", "लुकाउनुहोस्"),
    "ok_login": ("You're in, {role}!\nSigned in as {who}", "स्वागत छ, {role}!\n{who} बाट लगइन भयो"),
    "ok_signup": ("Account created.\nWelcome to Yatra Mandu!", "खाता बन्यो।\nयात्रा मण्डुमा स्वागत छ!"),
    "ok_reset": ("Password updated.\nLog in with your new password.", "पासवर्ड परिवर्तन भयो।\nनयाँ पासवर्डले लगइन गर्नुहोस्।"),
    "home_customer": ("Customer home: the ride booking screen opens here (demo).",
                      "ग्राहक होम: यहाँ सवारी बुकिङ स्क्रिन खुल्छ (डेमो)।"),
    "home_driver": ("Driver home: go online and accept rides here (demo).",
                    "चालक होम: यहाँ अनलाइन भएर सवारी स्वीकार गर्नुहोस् (डेमो)।"),
    "home_admin": ("Admin dashboard opens here (demo).", "प्रशासक ड्यासबोर्ड यहाँ खुल्छ (डेमो)।"),
    "err_phone": ("Enter a valid 10-digit mobile number (98XXXXXXXX).", "१० अङ्कको सही मोबाइल नम्बर राख्नुहोस् (98XXXXXXXX)।"),
    "err_pw": ("Password must be at least 6 characters.", "पासवर्ड कम्तीमा ६ अक्षरको हुनुपर्छ।"),
    "err_name": ("Please enter your name.", "कृपया आफ्नो नाम राख्नुहोस्।"),
    "err_plate": ("Enter your vehicle number.", "आफ्नो गाडी नम्बर राख्नुहोस्।"),
    "err_id": ("Enter your admin ID.", "आफ्नो एडमिन आईडी राख्नुहोस्।"),
    "err_otp": ("That code doesn't match. Please try again.", "कोड मिलेन। फेरि प्रयास गर्नुहोस्।"),
    "err_otp_len": ("Enter all 6 digits.", "सबै ६ अङ्क राख्नुहोस्।"),
    "err_2fa": ("That code is wrong or has expired.", "कोड गलत छ वा म्याद सकिएको छ।"),
    "err_match": ("Passwords don't match.", "पासवर्ड मिलेन।"),
    "err_login": ("Wrong ID or password for this role.", "यो भूमिकाको लागि आईडी वा पासवर्ड मिलेन।"),
    "err_locked": ("Too many wrong attempts. Try again in a minute.", "धेरै गलत प्रयास भयो। एक मिनेटपछि फेरि प्रयास गर्नुहोस्।"),
    "err_exists": ("An account with this number already exists.", "यो नम्बरको खाता पहिले नै छ।"),
    "err_noacct": ("No account found for this number.", "यो नम्बरको खाता भेटिएन।"),
    "err_nosignup": ("This role can't sign up here.", "यो भूमिकाले यहाँ साइन अप गर्न मिल्दैन।"),
    # ---- customer home
    "loc_chip": ("Thamel, Kathmandu", "ठमेल, काठमाडौँ"), "namaste_user": ("Namaste, {name}", "नमस्ते, {name}"),
    "where_today": ("Where are you going today?", "आज कहाँ जाने?"), "pickup": ("PICKUP", "पिकअप"),
    "dropoff": ("DROP-OFF", "गन्तव्य"), "current_loc": ("Current location", "हालको स्थान"),
    "where_to": ("Where to?", "कहाँ जाने?"), "choose_ride": ("Choose your ride", "सवारी रोज्नुहोस्"),
    "svc_taxi": ("Taxi", "ट्याक्सी"), "min_away": ("{n} min", "{n} मिनेट"),
    "saved_home": ("Home", "घर"), "saved_work": ("Work", "कार्यालय"),
    "pl_thamel": ("Thamel", "ठमेल"), "pl_durbarmarg": ("Durbar Marg", "दरबारमार्ग"),
    "pl_swayam": ("Swayambhu", "स्वयम्भू"), "pl_pashupati": ("Pashupatinath", "पशुपतिनाथ"),
    "pl_boudha": ("Boudhanath", "बौद्धनाथ"), "pl_airport": ("Airport (TIA)", "विमानस्थल"),
    "pl_baneshwor": ("Baneshwor", "बानेश्वर"), "pl_patan": ("Patan", "पाटन"), "pl_bhaktapur": ("Bhaktapur", "भक्तपुर"),
    "promo1_t": ("50% off your first ride", "पहिलो सवारीमा ५०% छुट"),
    "promo1_s": ("Code YATRA50 · up to Rs 150", "कोड YATRA50 · रु १५० सम्म"),
    "promo2_t": ("Airport rides, fixed fare", "विमानस्थल सवारी, तोकिएको भाडा"),
    "promo2_s": ("Book ahead, no surge", "अगावै बुक गर्नुस्, सर्ज छैन"),
    "promo3_t": ("Ride together, save more", "सँगै यात्रा, बढी बचत"),
    "promo3_s": ("Share a taxi, split the fare", "ट्याक्सी साझा गरी भाडा बाँड्नुहोस्"),
    "recent": ("Recent rides", "हालका सवारी"), "see_all": ("See all", "सबै हेर्नुस्"),
    "d_yesterday": ("Yesterday", "हिजो"), "d_mon": ("Monday", "सोमबार"),
    "rs": ("Rs {v}", "रु {v}"), "km": ("{v} km", "{v} कि.मि."), "mins": ("{v} min", "{v} मिनेट"),
    "dist": ("Distance", "दूरी"), "time": ("Time", "समय"), "fare": ("Fare", "भाडा"), "cash": ("Cash", "नगद"),
    "book": ("Book {svc} · Rs {fare}", "{svc} बुक गर्नुस् · रु {fare}"),
    "t_verified": ("Verified drivers", "प्रमाणित चालक"), "t_share": ("Share your trip", "यात्रा सेयर गर्नुस्"),
    "t_support": ("24/7 support", "२४/७ सहयोग"),
    "finding": ("Finding your {svc}…", "तपाईंको {svc} खोज्दै…"),
    "finding_sub": ("Waiting for a nearby driver to accept", "नजिकको चालकले स्वीकार गर्ने प्रतीक्षा"), "cancel": ("Cancel", "रद्द गर्नुस्"),
    "coming_in": ("Arriving in {n} min", "{n} मिनेटमा आइपुग्छ"), "arrived": ("Your driver has arrived", "चालक आइपुग्यो"),
    "pin": ("PIN {pin}", "पिन {pin}"), "trips": ("{n} trips", "{n} यात्रा"), "call": ("Call", "फोन"),
    "message": ("Message", "सन्देश"), "start_trip": ("Start trip", "यात्रा सुरु गर्नुस्"),
    "on_way": ("On the way to {place}", "{place} तर्फ जाँदै"), "left": ("{n} min left", "{n} मिनेट बाँकी"),
    "share_trip": ("Share", "सेयर"),
    "you_arrived": ("You've arrived!", "तपाईं आइपुग्नुभयो!"), "paid": ("Pay Rs {fare} in cash", "रु {fare} नगद तिर्नुहोस्"),
    "rate": ("Rate your driver", "चालकलाई मूल्याङ्कन गर्नुस्"), "done": ("Done", "सकियो"),
    "nav_home": ("Home", "होम"), "nav_rides": ("Rides", "सवारी"), "nav_wallet": ("Wallet", "वालेट"),
    "nav_offers": ("Offers", "अफर"), "nav_profile": ("Profile", "प्रोफाइल"), "nav_logout": ("Logout", "लगआउट"),
    "soon": ("Coming soon in this demo", "डेमोमा छिट्टै आउँदै छ"),
    "nearby": ("{n} drivers nearby", "{n} चालक नजिकै"), "city": ("KATHMANDU", "काठमाडौँ"),
    # ---- location picker, rides, wallet, offers, profile
    "change": ("Change", "परिवर्तन"), "back": ("Back", "पछाडि"),
    "pick_pickup": ("Set pickup location", "पिकअप स्थान तोक्नुहोस्"), "pick_home": ("Set your home", "घर तोक्नुहोस्"),
    "pick_work": ("Set your workplace", "कार्यालय तोक्नुहोस्"),
    "use_current": ("Use my current location · Thamel", "मेरो हालको स्थान प्रयोग · ठमेल"),
    "saved_ok": ("Saved", "सुरक्षित भयो"), "pickup_set": ("Pickup updated", "पिकअप परिवर्तन भयो"),
    "locked_pick": ("Can't change pickup during a ride", "सवारीमा हुँदा पिकअप बदल्न मिल्दैन"),
    "rides_title": ("Your rides", "तपाईंका सवारी"), "rides_sub": ("{n} rides · Rs {v} spent", "{n} सवारी · रु {v} खर्च"),
    "again": ("Book again", "फेरि बुक"), "ride_live": ("Ride in progress", "सवारी जारी छ"), "view": ("View", "हेर्नुहोस्"),
    "d_today": ("Today", "आज"), "d_sat": ("Saturday", "शनिबार"), "d_fri": ("Friday", "शुक्रबार"),
    "d_thu": ("Thursday", "बिहीबार"), "d_wed": ("Wednesday", "बुधबार"),
    "wallet_title": ("Yatra Wallet", "यात्रा वालेट"), "balance": ("Balance", "ब्यालेन्स"), "wallet": ("Wallet", "वालेट"),
    "pay_with": ("Pay with", "भुक्तानी विधि"), "pay_cash_sub": ("Pay your driver directly", "चालकलाई सिधै तिर्नुहोस्"),
    "pay_wallet_sub": ("Instant, no change needed", "तुरुन्तै, फुटकर चाहिँदैन"),
    "top_up": ("Add money", "पैसा थप्नुहोस्"), "add_money": ("Add Rs {v}", "रु {v} थप्नुहोस्"),
    "activity": ("Recent activity", "हालको गतिविधि"), "txn_topup": ("Wallet top-up", "वालेट टप-अप"),
    "txn_ride": ("Ride to {place}", "{place} को सवारी"), "low_bal": ("Not enough wallet balance", "वालेटमा पर्याप्त ब्यालेन्स छैन"),
    "topped": ("Wallet topped up", "वालेटमा पैसा थपियो"), "paid_wallet": ("Paid Rs {fare} from wallet", "वालेटबाट रु {fare} तिरियो"),
    "offers_title": ("Offers & rewards", "अफर र पुरस्कार"), "apply": ("Apply", "लागू गर्नुहोस्"),
    "applied": ("Applied ✓", "लागू भयो ✓"), "copy_code": ("Copy code", "कोड कपी"), "copied": ("Copied", "कपी भयो"),
    "promo_on": ("{code} applied", "{code} लागू भयो"),
    "invite_t": ("Invite a friend, you both get Rs 100", "साथीलाई बोलाउनुहोस्, दुवैले रु १०० पाउनुहुन्छ"),
    "invite_s": ("Share your link and ride together", "लिङ्क सेयर गरेर सँगै यात्रा गर्नुहोस्"),
    "copy_link": ("Copy invite link", "लिङ्क कपी गर्नुहोस्"),
    "profile_title": ("Your profile", "तपाईंको प्रोफाइल"), "saved_places": ("Saved places", "सुरक्षित स्थान"),
    "language": ("Language", "भाषा"), "rating": ("Rating", "मूल्याङ्कन"),
    # ---- driver application
    "drive_chip": ("Earn with us · Become a driver  →", "हामीसँग कमाउनुहोस् · चालक बन्नुहोस्  →"),
    "drive_banner_t": ("Drive with Yatra Mandu", "यात्रा मण्डुसँग चलाउनुहोस्"),
    "drive_banner_s": ("Earn on your own schedule", "आफ्नै समयमा कमाउनुहोस्"), "join_now": ("Join now", "अहिले जोडिनुहोस्"),
    "join_title": ("Drive with Yatra Mandu", "यात्रा मण्डुसँग चलाउनुहोस्"),
    "join_sub": ("Earn on your own schedule. Join partner drivers across the valley.",
                 "आफ्नै समयमा कमाउनुहोस्। उपत्यकाभरका साझेदार चालकसँग जोडिनुहोस्।"),
    "perk1_t": ("Earn more, keep more", "बढी कमाउनुहोस्, बढी राख्नुहोस्"), "perk1_s": ("Low commission, weekly payouts", "कम कमिसन, साप्ताहिक भुक्तानी"),
    "perk2_t": ("Your time, your rules", "तपाईंको समय, तपाईंको नियम"), "perk2_s": ("Go online whenever you want", "जब चाहे अनलाइन हुनुहोस्"),
    "perk3_t": ("We've got your back", "हामी साथमै छौँ"), "perk3_s": ("24/7 support and ride cover", "२४/७ सहयोग र सवारी सुरक्षा"),
    "st_vehicle": ("Vehicle", "सवारी"), "st_details": ("Details", "विवरण"), "st_docs": ("Documents", "कागजात"),
    "st_review": ("Review", "समीक्षा"), "j_close": ("Close", "बन्द"),
    "j_vehicle_t": ("Drive a taxi with us", "हामीसँग ट्याक्सी चलाउनुहोस्"),
    "j_vehicle_s": ("Yatra Mandu is taxi-only. This is what you can earn.", "यात्रा मण्डु ट्याक्सी मात्र हो। तपाईंको कमाइ यस्तो हुन्छ।"),
    "earn_taxi": ("Earn up to Rs 2,500 a day", "दैनिक रु २,५०० सम्म कमाउनुहोस्"),
    "j_details_t": ("Tell us about you", "तपाईंको बारेमा भन्नुहोस्"),
    "j_details_s": ("Use the name on your licence.", "लाइसेन्समा भएको नाम प्रयोग गर्नुहोस्।"),
    "j_city": ("City", "सहर"), "c_ktm": ("Kathmandu", "काठमाडौँ"), "c_ltp": ("Lalitpur", "ललितपुर"), "c_bkt": ("Bhaktapur", "भक्तपुर"),
    "j_docs_t": ("Upload your documents", "कागजात अपलोड गर्नुहोस्"),
    "j_docs_s": ("Clear photos or PDFs. We keep them private.", "स्पष्ट फोटो वा PDF। हामी गोप्य राख्छौँ।"),
    "doc_licence": ("Driving licence", "सवारी चालक अनुमतिपत्र"), "doc_licence_s": ("Front side, still valid", "अगाडिको भाग, मान्य"),
    "doc_bluebook": ("Vehicle bluebook", "सवारी ब्लुबुक"), "doc_bluebook_s": ("The registration pages", "दर्ताका पाना"),
    "doc_id": ("Citizenship ID", "नागरिकता"), "doc_id_s": ("Front and back", "अगाडि र पछाडि"),
    "doc_photo": ("Profile photo", "प्रोफाइल फोटो"), "doc_photo_s": ("Your face clearly visible", "अनुहार स्पष्ट देखिने"),
    "upload": ("Upload", "अपलोड"), "replace": ("Replace", "फेरि"),
    "j_review_t": ("Review & submit", "समीक्षा र पेश"), "j_review_s": ("Check everything before you send it.", "पठाउनुअघि सबै जाँच्नुहोस्।"),
    "r_vehicle": ("Vehicle", "सवारी"), "r_name": ("Name", "नाम"), "r_phone": ("Mobile", "मोबाइल"),
    "r_plate": ("Plate number", "नम्बर प्लेट"), "r_city": ("City", "सहर"), "r_docs": ("Documents", "कागजात"),
    "r_docs_v": ("{n} of 4 uploaded", "४ मध्ये {n} अपलोड"),
    "agree": ("I agree to the Terms and Privacy Policy", "म सर्त र गोपनीयता नीतिमा सहमत छु"),
    "j_next": ("Continue", "जारी राख्नुहोस्"), "j_submit": ("Submit application", "आवेदन पेश गर्नुहोस्"),
    "je_vehicle": ("Choose a vehicle to continue", "जारी राख्न सवारी रोज्नुहोस्"),
    "je_city": ("Choose your city", "आफ्नो सहर रोज्नुहोस्"),
    "je_docs": ("Upload all four documents to continue", "जारी राख्न सबै चार कागजात अपलोड गर्नुहोस्"),
    "je_agree": ("Please accept the terms to submit", "पेश गर्न सर्त स्वीकार गर्नुहोस्"),
    "sent_t": ("Application received!", "आवेदन प्राप्त भयो!"), "sent_s": ("We'll review your documents within 24 hours.", "हामी २४ घण्टाभित्र कागजात जाँच्छौँ।"),
    "ok_t": ("You're approved!", "तपाईं स्वीकृत हुनुभयो!"), "ok_s": ("Sign in with your phone to start driving.", "चलाउन फोनबाट साइन इन गर्नुहोस्।"),
    "app_id": ("Application ID {id}", "आवेदन नं. {id}"),
    "tl_1": ("Application submitted", "आवेदन पेश भयो"), "tl_2": ("Documents under review", "कागजात जाँचमा"),
    "tl_3": ("Approved, start earning", "स्वीकृत, कमाइ सुरु"),
    "approve_demo": ("Simulate approval (demo)", "स्वीकृति देखाउनुहोस् (डेमो)"),
    "approved_toast": ("Approved! Sign in to start driving", "स्वीकृत भयो! चलाउन साइन इन गर्नुहोस्"),
    "to_signin": ("Go to sign in", "साइन इनमा जानुहोस्"),
    # ---- driver + admin homes
    "nav_trips": ("Trips", "यात्रा"), "nav_earn": ("Earnings", "कमाइ"), "nav_overview": ("Overview", "सारांश"),
    "nav_drivers": ("Drivers", "चालक"), "nav_users": ("Users", "प्रयोगकर्ता"),
    "d_offline": ("You're offline", "तपाईं अफलाइन हुनुहुन्छ"), "d_online": ("You're online", "तपाईं अनलाइन हुनुहुन्छ"),
    "d_go_on": ("Go online", "अनलाइन जानुहोस्"), "d_go_off": ("Go offline", "अफलाइन जानुहोस्"),
    "d_hint_off": ("Switch on to start getting ride requests", "सवारी अनुरोध पाउन अनलाइन गर्नुहोस्"),
    "d_hint_on": ("Looking for riders near you…", "नजिकका यात्रु खोज्दै…"),
    "d_review_t": ("Application under review", "आवेदन समीक्षामा छ"),
    "d_review_s": ("You can go online once the admin approves you.", "प्रशासकले स्वीकृत गरेपछि अनलाइन जान सक्नुहुन्छ।"),
    # ---- bookings, saved in text files
    "address": ("Address", "ठेगाना"), "email": ("Email", "इमेल"),
    "err_addr": ("Please enter your address.", "कृपया आफ्नो ठेगाना राख्नुहोस्।"),
    "err_mail": ("Enter a valid email like name@example.com.", "name@example.com जस्तो मान्य इमेल राख्नुहोस्।"),
    "nav_bookings": ("Bookings", "बुकिङ"),
    "bk_title": ("Book a taxi for later", "पछिको लागि ट्याक्सी बुक गर्नुहोस्"),
    "bk_sub": ("Pick a time. An admin will assign your driver.", "समय रोज्नुहोस्। प्रशासकले चालक तोक्नेछन्।"),
    "bk_pickup": ("Pickup", "पिकअप"), "bk_drop": ("Drop-off", "ड्रप-अफ"),
    "bk_date": ("Date (YYYY-MM-DD)", "मिति (YYYY-MM-DD)"), "bk_time": ("Time (HH:MM)", "समय (HH:MM)"),
    "bk_book": ("Book taxi", "ट्याक्सी बुक गर्नुहोस्"), "bk_save": ("Save changes", "परिवर्तन सुरक्षित गर्नुहोस्"),
    "bk_editing": ("Editing booking {id}", "बुकिङ {id} सच्याउँदै"), "bk_stop": ("Stop editing", "सच्याउन रोक्नुहोस्"),
    "bk_mine": ("My bookings", "मेरा बुकिङ"), "bk_none": ("No bookings yet", "अहिलेसम्म बुकिङ छैन"),
    "bk_more": ("+{n} more", "+{n} थप"), "bk_edit": ("Edit", "सच्याउनुहोस्"),
    "bk_st_cancelled": ("Cancelled", "रद्द"), "bk_st_wait": ("Waiting for a driver", "चालकको प्रतीक्षामा"),
    "bk_st_driver": ("Driver: {name}", "चालक: {name}"),
    "bk_e_place": ("Choose a pickup and a different drop-off.", "पिकअप र फरक ड्रप-अफ रोज्नुहोस्।"),
    "bk_e_fmt": ("Use date YYYY-MM-DD and time HH:MM.", "मिति YYYY-MM-DD र समय HH:MM मा लेख्नुहोस्।"),
    "bk_e_past": ("Pick a time in the future.", "भविष्यको समय रोज्नुहोस्।"),
    "bk_done": ("Booked! An admin will assign a driver.", "बुक भयो! प्रशासकले चालक तोक्नेछन्।"),
    "bk_saved": ("Booking updated", "बुकिङ अपडेट भयो"), "bk_cancelled": ("Booking cancelled", "बुकिङ रद्द भयो"),
    "bk_dropped": ("Updated. The driver clashed, so the admin will assign again.", "अपडेट भयो। चालकको समय मिलेन, प्रशासकले फेरि तोक्नेछन्।"),
    "bk_clash": ("{name} already has {id} at {when}", "{name} को {when} मा {id} पहिले नै छ"),
    "tr_sub": ("{n} upcoming", "{n} आगामी"), "tr_up": ("Assigned trips", "तोकिएका यात्रा"),
    "tr_none": ("No trips assigned yet. The admin assigns them.", "अहिलेसम्म यात्रा तोकिएको छैन। प्रशासकले तोक्छन्।"),
    "tr_done": ("Completed", "सकिएका"),
    "ab_title": ("Bookings", "बुकिङ"), "ab_sub": ("{n} bookings · {u} need a driver", "{n} बुकिङ · {u} मा चालक चाहिन्छ"),
    "ab_none": ("Not assigned", "तोकिएको छैन"), "ac_assign": ("Assign", "तोक्नुहोस्"), "ac_reassign": ("Reassign", "फेरि तोक्नुहोस्"),
    "as_title": ("Assign a driver to {id}", "{id} मा चालक तोक्नुहोस्"), "as_free": ("Free", "खाली"),
    "as_busy": ("Busy · {id} {when}", "व्यस्त · {id} {when}"), "as_done": ("{name} assigned to {id}", "{id} मा {name} तोकियो"),
    "close": ("Close", "बन्द"),
    "nav_switch": ("Switch", "बदल्नुहोस्"), "sw_title": ("Switch to", "यसमा जानुहोस्"),
    "demo_driver": ("No driver around? Use a demo driver", "चालक छैन? डेमो चालक प्रयोग गर्नुहोस्"),
    "d_cancelled": ("The rider cancelled this trip", "यात्रुले यात्रा रद्द गर्नुभयो"),
    "ev_booked": ("Ride requested · {route}", "सवारी अनुरोध · {route}"), "ev_live": ("Ride in progress · {route}", "सवारी चलिरहेको · {route}"),
    "ev_cancel": ("Ride cancelled · {route}", "सवारी रद्द · {route}"),
    "d_online_sub": ("Stay close to the busy areas below", "व्यस्त क्षेत्रनजिक बस्नुहोस्"),
    "d_tearn": ("Today's earnings", "आजको कमाइ"), "d_trips": ("Trips", "यात्रा"), "d_time": ("Online", "अनलाइन"),
    "hm": ("{h}h {m}m", "{h} घण्टा {m} मि."), "d_demand": ("High demand now", "अहिले उच्च माग"),
    "d_req": ("NEW RIDE REQUEST", "नयाँ सवारी अनुरोध"), "d_accept": ("Accept", "स्वीकार"), "d_decline": ("Decline", "अस्वीकार"),
    "d_expired": ("Request expired", "अनुरोधको समय सकियो"), "you_earn": ("You earn Rs {v}", "तपाईंले रु {v} पाउनुहुन्छ"),
    "d_arrived_c": ("You've reached the pickup", "तपाईं पिकअपमा पुग्नुभयो"), "d_to": ("Heading to {place}", "{place} तर्फ जाँदै"),
    "d_done_t": ("Trip complete", "यात्रा सकियो"), "d_earned": ("+Rs {v} earned", "+रु {v} कमाइ"),
    "d_collect": ("Collect Rs {v} in cash from {name}", "{name} बाट रु {v} नगद लिनुहोस्"),
    "e_title": ("Earnings", "कमाइ"), "e_week": ("Last 7 days", "पछिल्लो ७ दिन"), "e_bal": ("Available balance", "उपलब्ध ब्यालेन्स"),
    "e_withdraw": ("Withdraw", "निकाल्नुहोस्"), "e_paid": ("Payout requested", "भुक्तानी अनुरोध गरियो"),
    "e_none": ("Nothing to withdraw yet", "निकाल्ने रकम छैन"), "e_payouts": ("Payouts", "भुक्तानी"),
    "e_payout_row": ("Payout to eSewa", "इसेवामा भुक्तानी"), "e_comm": ("Yatra Mandu keeps 10%", "यात्रा मण्डुले १०% राख्छ"),
    "wd_fri": ("Fri", "शुक्र"), "wd_sat": ("Sat", "शनि"), "wd_sun": ("Sun", "आइत"), "wd_mon": ("Mon", "सोम"),
    "wd_tue": ("Tue", "मंगल"), "wd_today": ("Today", "आज"), "wd_wed": ("Wed", "बुध"),
    "t_title": ("Your trips", "तपाईंका यात्रा"), "t_sub": ("{n} trips · Rs {v} earned", "{n} यात्रा · रु {v} कमाइ"),
    "dp_title": ("Driver profile", "चालक प्रोफाइल"), "dp_verified": ("Verified partner", "प्रमाणित साझेदार"),
    "dp_vehicle": ("Vehicle", "सवारी"), "dp_docs": ("Documents", "कागजात"),
    "drv_rejected": ("Your driver application wasn't approved. Please contact support.",
                     "तपाईंको चालक आवेदन स्वीकृत भएन। सहयोगसँग सम्पर्क गर्नुहोस्।"),
    "drv_suspended": ("Your driver account is suspended. Please contact support.",
                      "तपाईंको चालक खाता निलम्बित छ। सहयोगसँग सम्पर्क गर्नुहोस्।"),
    "err_blocked": ("This account is suspended. Please contact support.", "यो खाता निलम्बित छ। सहयोगसँग सम्पर्क गर्नुहोस्।"),
    "a_title": ("Dashboard", "ड्यासबोर्ड"), "a_welcome": ("Welcome back, {name}", "स्वागत छ, {name}"),
    "k_rides": ("Rides today", "आजका सवारी"), "k_rev": ("Revenue today", "आजको आम्दानी"),
    "k_drivers": ("Active drivers", "सक्रिय चालक"), "k_pending": ("Pending applications", "बाँकी आवेदन"),
    "a_week": ("Rides this week", "यस हप्ताका सवारी"), "a_areas": ("Busiest areas", "व्यस्त क्षेत्र"),
    "a_activity": ("Recent activity", "हालको गतिविधि"),
    "ev_apply": ("New driver application: {name}", "नयाँ चालक आवेदन: {name}"),
    "ev_ride": ("Ride completed · {route}", "सवारी सकियो · {route}"), "ev_signup": ("New customer joined: {name}", "नयाँ ग्राहक जोडियो: {name}"),
    "ev_approved": ("You approved {name}", "तपाईंले {name} लाई स्वीकृत गर्नुभयो"),
    "ev_rejected": ("You rejected {name}", "तपाईंले {name} लाई अस्वीकार गर्नुभयो"),
    "ev_suspended": ("You suspended {name}", "तपाईंले {name} लाई निलम्बित गर्नुभयो"),
    "ev_reinstated": ("You reinstated {name}", "तपाईंले {name} लाई फिर्ता गर्नुभयो"),
    "ad_title": ("Drivers", "चालक"), "ad_sub": ("{p} pending · {a} approved", "{p} बाँकी · {a} स्वीकृत"),
    "s_pending": ("Pending", "बाँकी"), "s_approved": ("Approved", "स्वीकृत"), "s_rejected": ("Rejected", "अस्वीकृत"),
    "s_suspended": ("Suspended", "निलम्बित"), "s_active": ("Active", "सक्रिय"), "s_live": ("Live", "चलिरहेको"),
    "s_done": ("Completed", "सकियो"), "s_cancelled": ("Cancelled", "रद्द"),
    "ac_approve": ("Approve", "स्वीकृत"), "ac_reject": ("Reject", "अस्वीकार"), "ac_suspend": ("Suspend", "निलम्बन"),
    "ac_reinstate": ("Reinstate", "फिर्ता"), "docs_n": ("{n}/4 documents", "{n}/४ कागजात"),
    "ar_title": ("All rides", "सबै सवारी"), "f_all": ("All", "सबै"), "col_id": ("RIDE", "सवारी"), "col_route": ("ROUTE", "बाटो"),
    "col_rider": ("RIDER", "यात्रु"), "col_driver": ("DRIVER", "चालक"), "col_fare": ("FARE", "भाडा"), "col_status": ("STATUS", "अवस्था"),
    "au_title": ("Customers", "ग्राहक"), "au_sub": ("{n} customers", "{n} ग्राहक"),
    "drv_pending": ("Your driver application is still under review. We'll let you know once it's approved.",
                    "तपाईंको चालक आवेदन जाँचमा छ। स्वीकृत भएपछि जानकारी दिनेछौँ।"),
}


# ================================================================ accounts & services
class AuthError(Exception):
    """The message is a key of T, so screens can show it in either language."""


class Account:
    """Base class for everyone who can sign in. Passwords are stored salted + hashed."""
    role, can_signup, by_phone, blocked = "", True, True, False

    def __init__(self, ident, name="", password=None):
        self.ident, self.name, self._hash = ident, name, None
        if password:
            self.set_password(password)

    def set_password(self, password):
        self._salt = os.urandom(16)
        self._hash = self._digest(password)

    def adopt(self, user):
        """Use the salt and hash already stored in the text files, so both programs accept the same password."""
        self._salt = bytes.fromhex(user.salt) if user.salt else b""
        self._hash = bytes.fromhex(user.digest) if user.digest else None
        return self

    def _digest(self, password):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), self._salt, 100_000)

    def check(self, password):
        return self._hash is not None and hmac.compare_digest(self._hash, self._digest(password))

    @property
    def home_key(self):
        return "home_" + self.role

    @property
    def label(self):
        return f"+977 {self.ident}" if self.by_phone else self.ident


class Customer(Account):
    role = "customer"


class Driver(Account):
    role = "driver"                                   # passwordless: signs in with a one-time code

    def __init__(self, ident, name="", plate=""):
        super().__init__(ident, name)
        self.plate, self.vehicle, self.city, self.docs, self.status, self.appid = plate, "taxi", "", {}, "approved", ""


class Admin(Account):
    role, can_signup, by_phone = "admin", False, False    # created by the team, never by sign-up

    def __init__(self, ident, name, password):
        super().__init__(ident, name, password)
        self.secret = os.urandom(20)                  # shared with the admin's authenticator app

    def code_ok(self, code, now=None):
        now = now or time.time()
        return any(hmac.compare_digest(totp(self.secret, now + d * 30), code) for d in (-1, 0, 1))


ROLES = {c.role: c for c in (Customer, Driver, Admin)}


class AuthService:
    """In-memory demo store keyed by (role, id). Swap the dict for your database."""
    MAX_FAILS, LOCK_SECONDS = 5, 60

    def __init__(self, core):
        self.core, self.accounts, self.fails, self.locked = core, {}, {}, {}
        docs = dict.fromkeys(("licence", "bluebook", "id", "photo"), "scan.jpg")
        for c in core.customers.values():
            self.add(self.customer(c))
        for d in core.drivers.values():
            acc = Driver(d.ident, d.name, d.plate).adopt(d)
            acc.city, acc.status, acc.docs, acc.appid = d.city, d.status, dict(docs), "YM-" + d.ident[-5:]
            self.add(acc)
        for a in core.admins.values():
            self.add(Admin(a.ident, a.name, None).adopt(a))

    @staticmethod
    def customer(c):
        acc = Customer(c.ident, c.name).adopt(c)
        acc.address, acc.email = c.address, c.email
        return acc

    def add(self, acc):
        self.accounts[(acc.role, acc.ident)] = acc

    def find(self, role, ident):
        return self.accounts.get((role, ident))

    def login(self, role, ident, password):
        key = (role, ident)
        if self.locked.get(key, 0) > time.time():
            raise AuthError("err_locked")
        acc = self.find(role, ident)
        if acc and acc.check(password):
            self.fails.pop(key, None)
            if acc.blocked:
                raise AuthError("err_blocked")
            return acc
        self.fails[key] = self.fails.get(key, 0) + 1
        if self.fails[key] >= self.MAX_FAILS:
            self.locked[key], self.fails[key] = time.time() + self.LOCK_SECONDS, 0
        raise AuthError("err_login")

    def register(self, role, ident, name, password=None, plate="", address="", email=""):
        if not ROLES[role].can_signup:
            raise AuthError("err_nosignup")
        if self.find(role, ident):
            raise AuthError("err_exists")
        if role == "customer":                            # saved to customers.txt first, then used here
            self.add(self.customer(self.core.register_customer(name, address, ident, email, password)))
        else:
            self.core.add_driver(ident, name, plate)
            self.add(Driver(ident, name, plate))

    def reset(self, role, ident, password):
        self.find(role, ident).set_password(password)
        self.core.set_password(role, ident, password)
        self.find(role, ident).adopt(self.core.accounts(role)[ident])


class OtpService:
    """Demo one-time codes made locally. Replace send() with your SMS provider."""
    TTL = 300

    def __init__(self):
        self.code, self.expires = "", 0

    def send(self, phone):
        self.code, self.expires = f"{secrets.randbelow(10 ** 6):06d}", time.time() + self.TTL
        return self.code

    def check(self, code):
        return bool(self.code) and time.time() < self.expires and hmac.compare_digest(self.code, code)


class Challenge:
    """One verification step shown on the code screen: what to say, how to check, what happens next."""
    title_key, sub_key, demo_key, err_key, resend = "otp_title", "otp_sub", "demo_code", "err_otp", True

    def __init__(self, shown, back, then, prefill=""):
        self.shown, self.back, self.then, self.prefill = shown, back, then, prefill

    def issue(self): ...
    def check(self, code): return False
    def demo(self): return ""          # live demo code; delete when a real SMS / authenticator is connected


class SmsChallenge(Challenge):
    def __init__(self, phone, back, then):
        super().__init__(f"+977 {phone[:2]}{'•' * 6}{phone[-2:]}", back, then, phone)
        self.phone, self.otp = phone, OtpService()

    def issue(self):
        self.otp.send(self.phone)                       # TODO: call your SMS provider here

    def check(self, code):
        return self.otp.check(code)

    def demo(self):
        return self.otp.code


class TotpChallenge(Challenge):
    title_key, sub_key, demo_key, err_key, resend = "tfa_title", "tfa_sub", "demo_tfa", "err_2fa", False

    def __init__(self, admin, back, then):
        super().__init__(admin.ident, back, then, admin.ident)
        self.admin = admin

    def check(self, code):
        return self.admin.code_ok(code)

    def demo(self):
        c = totp(self.admin.secret)
        return f"{c[:3]} {c[3:]}"


# ================================================================ widgets
class Hero(tk.Canvas):
    """Dawn over the Himalaya: a stupa with waving prayer flags, a rising sun, and a taxi driving by."""
    SKY = ((0, "#0B1B5E"), (.38, "#5B1A6B"), (.62, "#DC143C"), (.84, "#FF8A4C"), (1, "#FFD36B"))
    STRINGS = (((350, 474), (0, 330), 40), ((350, 474), (0, 455), 34),
               ((350, 474), (700, 300), 40), ((350, 474), (700, 440), 34))
    PER_STRING = 11

    def __init__(self, parent):
        super().__init__(parent, width=px(HERO_W), height=px(BASE_H), highlightthickness=0, bg=NAVY)
        self.t = 0.0
        self.draw_sky()
        self.draw_land()
        self.draw_stupa()
        self.draw_flags()
        self.draw_road()
        self.draw_taxi(-140, 670)
        self.t_hello, self.t_brand, self.t_alt, self.t_tag, self.t_sub = (
            self.create_text(56, y, anchor="w", fill=c, text="")
            for y, c in ((62, GOLD), (128, "white"), (190, GOLD), (240, CREAM), (278, CRIMSON_SOFT)))
        self.scale("all", 0, 0, S, S)                   # everything above was drawn at 1x
        self.tick()

    def draw_sky(self):
        for y in range(0, 680, 4):
            t = y / 680
            for (a, ca), (b, cb) in zip(self.SKY, self.SKY[1:]):
                if t <= b:
                    self.create_rectangle(0, y, HERO_W, y + 5, fill=mix(ca, cb, (t - a) / (b - a)), outline="")
                    break
        rnd = random.Random(7)
        self.stars = [self.create_oval(x - r, y - r, x + r, y + r, fill="#FFFFFF", outline="")
                      for x, y, r in ((rnd.randint(10, 690), rnd.randint(8, 300), rnd.choice((1, 1.4, 1.8)))
                                      for _ in range(34))]
        for r, col in ((170, "#F2603F"), (130, "#FF7E4A"), (95, "#FF9F5A"), (66, "#FFC46B")):
            self.create_oval(560 - r, 400 - r, 560 + r, 400 + r, fill=col, outline="")
        self.create_oval(514, 354, 606, 446, fill="#FFE28A", outline="")
        for tag, (cx, cy) in (("cloud1", (90, 350)), ("cloud2", (520, 240))):
            for dx, dy, w, h in ((0, 0, 110, 28), (22, -16, 70, 30), (60, -6, 90, 30)):
                self.create_oval(cx + dx, cy + dy, cx + dx + w, cy + dy + h, fill="#E9A3C0", outline="", tags=tag)

    def cap(self, peak, left, right, depth, fill):
        """Snow cap on a peak, following the slopes of its neighbours."""
        (x, y), (lx, ly), (rx, ry) = peak, left, right
        xl, xr = x + (lx - x) * depth / (ly - y), x + (rx - x) * depth / (ry - y)
        self.create_polygon(x, y, xr, y + depth, x + (xr - x) * .55, y + depth * .8, x + (xr - x) * .2, y + depth * 1.12,
                            x + (xl - x) * .25, y + depth * .82, x + (xl - x) * .6, y + depth * 1.1, xl, y + depth,
                            fill=fill, outline="")

    def draw_land(self):
        far = [(0, 520), (60, 470), (110, 500), (200, 380), (280, 470), (350, 430), (420, 490), (520, 400), (610, 470), (700, 440)]
        self.create_polygon(far + [(700, 700), (0, 700)], fill="#A02A66", outline="")
        for i, d in ((3, 46), (7, 44), (1, 22), (5, 26)):
            self.cap(far[i], far[i - 1], far[i + 1], d, "#FFE9EE")
        mid = [(0, 600), (90, 520), (170, 570), (280, 470), (380, 580), (470, 530), (560, 590), (700, 520)]
        self.create_polygon(mid + [(700, 720), (0, 720)], fill="#6E1F5A", outline="")
        for i, d in ((3, 48), (1, 24), (5, 22)):
            self.cap(mid[i], mid[i - 1], mid[i + 1], d, "#F9D6E0")
        self.create_polygon([(0, 690), (110, 640), (240, 680), (400, 630), (560, 690), (700, 650), (700, 800), (0, 800)],
                            fill="#2B1248", outline="")

    def draw_stupa(self):
        for x1, y1, x2, y2, col in ((250, 700, 450, 716, "#EAD7B5"), (266, 684, 434, 700, "#FFF3DC"),
                                    (282, 670, 418, 684, "#EAD7B5")):
            self.create_rectangle(x1, y1, x2, y2, fill=col, outline="")
        self.create_arc(284, 604, 416, 736, start=0, extent=180, style="chord", fill="#FFFFFF",
                        outline="#EAD7B5", width=px(2))
        self.create_rectangle(324, 572, 376, 604, fill=GOLD, outline="#C98F00", width=px(2))
        for ex in (337, 363):                           # the watching eyes
            self.create_oval(ex - 8, 581, ex + 8, 591, fill="white", outline=INK, width=px(1))
            self.create_oval(ex - 3, 582, ex + 3, 590, fill=DEEP_BLUE, outline="")
            self.create_line(ex - 9, 578, ex + 9, 577, fill=INK, width=px(2))
        self.create_oval(347, 573, 353, 579, fill=CRIMSON, outline="")
        self.create_line(350, 590, 350, 600, fill=CRIMSON, width=px(2))
        self.create_polygon(334, 572, 366, 572, 357, 496, 343, 496, fill=GOLD, outline="#C98F00")
        for y in range(504, 572, 8):
            k = (y - 496) / 76
            self.create_line(343 - 9 * k, y, 357 + 9 * k, y, fill="#C98F00", width=px(1))
        self.create_polygon(336, 496, 364, 496, 350, 478, fill="#C98F00", outline="")
        self.create_oval(346, 468, 354, 476, fill=GOLD, outline="")

    def flag_pts(self, string, i, t):
        a, b, sag = string
        u0 = .12 + .86 * i / self.PER_STRING
        u1 = u0 + .86 / self.PER_STRING * .8
        P = lambda u: (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u + sag * math.sin(math.pi * u))
        (x0, y0), (x1, y1) = P(u0), P(u1)
        w1, w2 = math.sin(t * 3 + i * .9), math.sin(t * 3 + i * .9 + .8)
        return [x0, y0, x1, y1, x1 + 3 * w2, y1 + 26 + 2 * w2, x0 + 3 * w1, y0 + 26 + 2 * w1]

    def draw_flags(self):
        self.flags = []
        for string in self.STRINGS:
            a, b, sag = string
            pts = [(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u + sag * math.sin(math.pi * u))
                   for u in (i / 20 for i in range(21))]
            self.create_line(pts, fill="#3A2450", width=px(2), smooth=True)
            self.flags.append((string, [self.create_polygon(self.flag_pts(string, i, 0), fill=FLAGS[i % 5], outline="")
                                        for i in range(self.PER_STRING)]))

    def draw_road(self):
        self.create_rectangle(0, 716, HERO_W, 756, fill=INK, outline="")
        for x in range(0, HERO_W, 56):
            self.create_rectangle(x + 10, 735, x + 38, 738, fill=GOLD, outline="")
        self.create_rectangle(0, 756, HERO_W, 800, fill=DEEP_BLUE, outline="")
        self.create_rectangle(0, 756, HERO_W, 760, fill=GOLD, outline="")
        for x in range(0, HERO_W, 28):                  # dhaka-style border
            self.create_polygon(x, 790, x + 14, 766, x + 28, 790, fill=GOLD if x // 28 % 2 == 0 else "#FFFFFF", outline="")

    def draw_taxi(self, x, y, k=1.5):
        P = lambda *v: [(x if i % 2 == 0 else y) + c * k for i, c in enumerate(v)]
        kw = dict(tags="taxi")
        self.create_rectangle(*P(0, 14, 80, 36), fill=GOLD, outline=INK, width=px(2), **kw)
        self.create_polygon(*P(16, 14, 26, 0, 58, 0, 68, 14), fill=GOLD, outline=INK, width=px(2), **kw)
        self.create_polygon(*P(24, 13, 30, 4, 40, 4, 40, 13), fill="#BFE3FF", outline=INK, **kw)
        self.create_polygon(*P(44, 13, 44, 4, 55, 4, 62, 13), fill="#BFE3FF", outline=INK, **kw)
        self.create_rectangle(*P(34, -8, 50, 0), fill="white", outline=INK, **kw)
        self.create_text(*P(42, -4), text="TAXI", font=fnt(9, "bold"), fill=INK, **kw)
        self.create_oval(*P(75, 19, 83, 27), fill="#FFF3B0", outline="", **kw)
        for wx in (18, 62):
            self.create_oval(*P(wx - 8, 28, wx + 8, 44), fill=INK, outline="", **kw)
            self.create_oval(*P(wx - 3, 33, wx + 3, 39), fill=CREAM, outline="", **kw)

    def tick(self):
        if not self.winfo_ismapped():                   # hidden behind the home screen: just wait
            self.after(200, self.tick)
            return
        self.t += .04
        self.move("taxi", px(5), 0)
        box = self.bbox("taxi")
        if box and box[0] > px(HERO_W + 20):
            self.move("taxi", -px(HERO_W + 170), 0)
        for tag, speed in (("cloud1", .5), ("cloud2", .3)):
            self.move(tag, speed * S, 0)
            box = self.bbox(tag)
            if box and box[0] > px(HERO_W):
                self.move(tag, -(box[2] - box[0] + px(HERO_W)), 0)
        for string, items in self.flags:                # prayer flags ripple in the wind
            for i, item in enumerate(items):
                self.coords(item, *[v * S for v in self.flag_pts(string, i, self.t)])
        if int(self.t * 25) % 12 == 0:                  # a few stars twinkle
            for star in random.sample(self.stars, 4):
                self.itemconfig(star, fill=random.choice(("#FFFFFF", "#C9C2F0", "#8F88C8")))
        self.after(40, self.tick)

    def retext(self, app):
        t = app.t
        self.itemconfig(self.t_hello, text=t("hello").upper(), font=fnt(20, "bold"))
        self.itemconfig(self.t_brand, text=t("brand"), font=fnt(56 if NE else 66, "bold", True))
        self.itemconfig(self.t_alt, text=t("brand_alt"), font=fnt(36, "bold"))
        self.itemconfig(self.t_tag, text=t("tagline"), font=fnt(24))
        self.itemconfig(self.t_sub, text=t("hero_sub"), font=fnt(17))


class PillButton(tk.Canvas):
    """Rounded button with soft shadow, gloss and hover colour. alt=True gives the outlined style."""

    def __init__(self, parent, command, alt=False, size=18):
        w, h = px(FW), px(58)
        super().__init__(parent, width=w, height=h, bg=CREAM, highlightthickness=0, cursor="hand2")
        self.size = size
        bg, hover, fg = (CREAM, "#FFEBC8", DEEP_BLUE) if alt else (CRIMSON, CRIMSON_DARK, "white")
        bottom = h - px(6)
        if not alt:
            rrect(self, px(6), px(8), w - px(6), h - px(1), px(22), fill="#F0B8C2", outline="")
        self.shape = rrect(self, px(2), px(2), w - px(2), bottom, px(22), fill=bg,
                           outline=DEEP_BLUE if alt else bg, width=px(2) if alt else 1)
        if not alt:
            rrect(self, px(12), px(5), w - px(12), bottom * .5, px(18), fill=mix(CRIMSON, "#FFFFFF", .14), outline="")
        self.label = self.create_text(w / 2, bottom / 2 + px(1), text="", fill=fg)
        self.bind("<Enter>", lambda e: self.itemconfig(self.shape, fill=hover))
        self.bind("<Leave>", lambda e: self.itemconfig(self.shape, fill=bg))
        self.bind("<Button-1>", lambda e: command())

    def set_text(self, text):
        self.itemconfig(self.label, text=text)

    def set_font(self):
        self.itemconfig(self.label, font=fnt(self.size, "bold", True))


class Field(tk.Canvas):
    """Rounded input. kind: 'text' | 'phone' (Nepal flag + 977, digits only) | 'pass' (with Show/Hide)."""

    def __init__(self, screen, kind="text"):
        w, h = px(FW), px(54)
        super().__init__(screen.host, width=w, height=h, bg=CREAM, highlightthickness=0)
        self.pack(fill="x", pady=(px(6), 0))
        self.app, self.kind = screen.app, kind
        self.box = rrect(self, 2, 2, w - 2, h - 2, px(16), fill="white", outline=BORDER, width=px(2))
        opts = dict(bd=0, relief="flat", highlightthickness=0, bg="white", fg=INK, insertbackground=CRIMSON, font=fnt(18))
        x0, x1 = px(18), w - px(18)
        if kind == "phone":
            f = lambda *v: [px(18) + v[i] * S if i % 2 == 0 else h / 2 - 9 * S + v[i] * S for i in range(len(v))]
            self.create_polygon(*f(0, 0, 12, 8, 5, 8, 12, 17, 0, 17), fill=CRIMSON, outline=DEEP_BLUE, width=px(2))
            self.create_text(px(46), h / 2, text="+977", anchor="w", fill=DEEP_BLUE, font=fnt(17, "bold"))
            self.create_line(px(112), px(14), px(112), h - px(14), fill=BORDER, width=px(2))
            x0 = px(126)
            digits = self.register(lambda p: p == "" or (p.isascii() and p.isdigit() and len(p) <= 10))
            opts.update(validate="key", validatecommand=(digits, "%P"))
        if kind == "pass":
            opts["show"] = "•"
            x1 = w - px(104)
            self.eye = self.create_text(w - px(18), h / 2, anchor="e", fill=MUTED, font=fnt(14, "bold"), text=self.app.t("show"))
            self.tag_bind(self.eye, "<Button-1>", lambda e: self.toggle())
        self.e = tk.Entry(self, **opts)
        self.create_window(x0, h / 2, window=self.e, anchor="w", width=x1 - x0, height=px(34))
        self.e.bind("<FocusIn>", lambda e: self.itemconfig(self.box, outline=CRIMSON))
        self.e.bind("<FocusOut>", lambda e: self.itemconfig(self.box, outline=BORDER))
        self.e.bind("<Key>", lambda e: screen.fail(None))
        screen.reg.append((self, "", "field"))

    def toggle(self):
        self.e.config(show="" if self.e.cget("show") else "•")
        self.retext()

    def retext(self):
        if self.kind == "pass":
            shown = self.e.cget("show") == ""
            self.itemconfig(self.eye, text=self.app.t("hide" if shown else "show"), fill=CRIMSON if shown else MUTED)

    def get(self):
        return self.e.get() if self.kind == "pass" else self.e.get().strip()

    def set(self, text):
        self.e.delete(0, "end")
        self.e.insert(0, text)

    def clear(self):
        self.e.delete(0, "end")

    def focus_set(self):
        self.e.focus_set()


class RoleBar(tk.Canvas):
    """Segmented Customer | Driver | Admin control. The chosen role lives on the app."""

    def __init__(self, screen, roles, on_change):
        self.w, self.h = px(FW), px(50)
        super().__init__(screen.host, width=self.w, height=self.h, bg=CREAM, highlightthickness=0, cursor="hand2")
        self.pack(pady=(px(10), px(4)))
        self.app, self.roles, self.on_change = screen.app, roles, on_change
        self.bind("<Button-1>", self.click)
        screen.reg.append((self, "", "bar"))
        self.app.bars.append(self)
        self.draw()

    def draw(self):
        self.delete("all")
        rrect(self, 1, 1, self.w - 1, self.h - 1, self.h / 2, fill="#F3E8D6", outline="")
        seg = self.w / len(self.roles)
        for i, role in enumerate(self.roles):
            on = role == self.app.role
            if on:
                rrect(self, i * seg + px(4), px(4), (i + 1) * seg - px(4), self.h - px(4), self.h / 2, fill=CRIMSON, outline="")
            self.create_text(i * seg + seg / 2, self.h / 2, text=self.app.t("role_" + role),
                             fill="white" if on else INK, font=fnt(16, "bold"))

    def click(self, e):
        role = self.roles[min(len(self.roles) - 1, int(e.x // (self.w / len(self.roles))))]
        self.app.set_role(role)
        self.on_change()


class CodeBoxes(tk.Frame):
    """Row of one-digit boxes: auto-advance, paste a whole code, backspace, auto-submit when full."""
    SKIP = {"BackSpace", "Left", "Right", "Tab", "ISO_Left_Tab", "Return", "Shift_L", "Shift_R", "Control_L", "Control_R"}

    def __init__(self, screen, on_full):
        super().__init__(screen.host, bg=CREAM)
        self.owner, self.on_full, self.boxes = screen, on_full, []
        self.pack(pady=(px(16), 0))
        for i in range(OTP_LEN):
            frame = tk.Frame(self, bg="white", highlightthickness=px(2), highlightbackground=BORDER, highlightcolor=CRIMSON)
            frame.pack(side="left", padx=px(5))
            e = tk.Entry(frame, width=2, justify="center", bd=0, bg="white", fg=INK, insertbackground=CRIMSON,
                         highlightthickness=0, font=fnt(28, "bold", True))
            e.pack(ipady=px(10), padx=px(3))
            e.bind("<KeyRelease>", lambda ev, i=i: self.key(ev, i))
            e.bind("<BackSpace>", lambda ev, i=i: self.back(i))
            e.bind("<FocusIn>", lambda ev, f=frame: f.config(highlightbackground=CRIMSON))
            e.bind("<FocusOut>", lambda ev, f=frame: f.config(highlightbackground=BORDER))
            self.boxes.append(e)

    def code(self):
        return "".join(b.get() for b in self.boxes)

    def clear(self):
        for b in self.boxes:
            b.delete(0, "end")

    def focus_set(self):
        self.boxes[0].focus_set()

    def key(self, ev, i):
        if ev.keysym in self.SKIP:
            return
        digits = [c for c in self.boxes[i].get() if c.isascii() and c.isdigit()][:OTP_LEN - i]
        self.boxes[i].delete(0, "end")
        for j, d in enumerate(digits):                  # also handles pasting the whole code
            self.boxes[i + j].delete(0, "end")
            self.boxes[i + j].insert(0, d)
        if digits:
            self.boxes[min(i + len(digits), OTP_LEN - 1)].focus_set()
            self.owner.fail(None)
            if len(self.code()) == OTP_LEN:
                self.after(120, self.on_full)

    def back(self, i):
        if self.boxes[i].get() == "" and i > 0:
            self.boxes[i - 1].delete(0, "end")
            self.boxes[i - 1].focus_set()
            return "break"


# ================================================================ screens
class Screen(tk.Frame):
    """One page of the flow. Subclasses implement build() and, where needed, on_show / submit."""
    back = None          # screen the back arrow returns to
    first = None         # widget focused when the screen opens

    def __init__(self, app):
        super().__init__(app.panel, bg=CREAM)
        self.app, self.reg, self.host, self.err, self.errkey = app, [], self, None, None
        app.screens[type(self)] = self
        self.build()

    def build(self): ...
    def on_show(self, *args): ...
    def on_hide(self): ...
    def submit(self): ...
    def refresh(self): ...                               # extra text updates after a language change
    def go_back(self): self.app.go(self.back)

    def t(self, key):
        return self.app.t(key)

    def retext(self):
        for w, key, kind in self.reg:
            if kind == "btn":
                w.set_text(self.t(key))
                w.set_font()
            elif kind in ("field", "bar"):
                w.retext() if kind == "field" else w.draw()
            else:
                w.config(text=self.t(key), **({"font": fnt(34, "bold", True)} if kind == "title" else {}))
        if self.err:
            self.fail(self.errkey)
        self.refresh()

    # ---- building blocks (all sizes are in design pixels; px() scales them)
    def lbl(self, key, kind="text", size=15, weight="normal", fg=INK, justify="left", parent=None, **pk):
        w = tk.Label(parent or self.host, text=self.t(key), bg=CREAM, fg=fg, justify=justify,
                     wraplength=px(FW), font=fnt(size, weight, kind == "title"))
        self.reg.append((w, key, kind))
        w.pack(**scaled({"anchor": "w", **pk}))
        return w

    def heading(self, key):
        return self.lbl(key, "title", size=34, weight="bold", pady=(0, 4))

    def link(self, key, cmd, fg=DEEP_BLUE, weight="underline", parent=None, **pk):
        w = self.lbl(key, fg=fg, weight=weight, parent=parent, **pk)
        w.config(cursor="hand2")
        w.bind("<Button-1>", lambda e: cmd())
        return w

    def btn(self, key, cmd, alt=False, **pk):
        b = PillButton(self.host, cmd, alt=alt, size=16 if alt else 18)
        b.set_text(self.t(key))
        b.set_font()
        self.reg.append((b, key, "btn"))
        b.pack(**scaled({"pady": (10, 0), **pk}))
        return b

    def error(self):
        self.err = tk.Label(self.host, bg=CREAM, fg=CRIMSON, font=fnt(14), wraplength=px(FW),
                            justify="left", anchor="nw", height=2)      # two lines reserved so nothing jumps
        self.err.pack(fill="x", pady=(px(6), 0))

    def fail(self, key):
        self.errkey = key
        if self.err:
            self.err.config(text=self.t(key) if key else "")

    def divider(self):
        row = tk.Frame(self.host, bg=CREAM)
        row.pack(fill="x", pady=(px(12), px(2)))
        rule = lambda: tk.Frame(row, bg=BORDER, height=px(2)).pack(side="left", fill="x", expand=True)
        rule()
        self.lbl("or", fg=MUTED, parent=row, side="left")
        rule()

    def footer(self, text_key, link_key, cmd):
        row = tk.Frame(self.host, bg=CREAM)
        row.pack(pady=(px(16), 0))
        self.lbl(text_key, fg=MUTED, parent=row, side="left")
        self.link(link_key, cmd, fg=CRIMSON, weight="bold", parent=row, side="left")

    def swap_body(self):
        """Clear the dynamic part of the screen (role-specific forms) and start filling it again."""
        for w in self.body.winfo_children():
            w.destroy()
        del self.reg[self.mark:]
        self.err, self.errkey, self.host = None, None, self.body

    def make_body(self):
        self.body = tk.Frame(self, bg=CREAM)
        self.body.pack(fill="x")
        self.mark = len(self.reg)


class LoginMethod:
    """How one role signs in. Each subclass builds its own form on the login screen."""
    sub = ""

    def build(self, s): ...
    def submit(self, s): ...


class PasswordLogin(LoginMethod):
    """Customer: mobile + password. Also: one-time code, forgot-password reset, sign up."""
    sub = "sub_customer"

    def build(self, s):
        s.lbl(self.sub, fg=MUTED, pady=(14, 8))
        s.lbl("phone", weight="bold")
        s.phone = Field(s, "phone")
        s.lbl("pw", weight="bold", pady=(12, 0))
        s.pw = Field(s, "pass")
        s.error()
        s.link("forgot", lambda: self.reset(s), anchor="e")
        s.btn("login_btn", lambda: self.submit(s))
        s.divider()
        s.btn("otp_login", lambda: self.otp(s), alt=True)
        s.footer("new_here", "signup_link", lambda: s.app.go(SignupScreen))
        s.first = s.phone

    def submit(self, s):
        a, phone, pw = s.app, s.phone.get(), s.pw.get()
        if not valid_phone(phone):
            return s.fail("err_phone")
        if len(pw) < 6:
            return s.fail("err_pw")
        try:
            acc = a.auth.login("customer", phone, pw)
        except AuthError as e:
            return s.fail(str(e))
        s.fail(None)
        a.signed_in(acc)

    def account(self, s):                                # shared by "one-time code" and "forgot password"
        phone = s.phone.get()
        if not valid_phone(phone):
            return s.fail("err_phone")
        acc = s.app.auth.find("customer", phone)
        if not acc:
            return s.fail("err_noacct")
        if acc.blocked:
            return s.fail("err_blocked")
        s.fail(None)
        return acc

    def otp(self, s):
        if acc := self.account(s):
            s.app.go(OtpScreen, SmsChallenge(acc.ident, LoginScreen, lambda: s.app.signed_in(acc)))

    def reset(self, s):
        if acc := self.account(s):
            s.app.go(OtpScreen, SmsChallenge(acc.ident, LoginScreen, lambda: s.app.go(NewPassScreen, acc)))


class OtpLogin(LoginMethod):
    """Driver: mobile + one-time code. No password to remember."""
    sub = "sub_driver"

    def build(self, s):
        s.lbl(self.sub, fg=MUTED, pady=(14, 8))
        s.lbl("phone", weight="bold")
        s.phone = Field(s, "phone")
        s.error()
        s.btn("send_code", lambda: self.submit(s))
        s.footer("drive_with", "drive_join", s.app.show_join)
        s.first = s.phone

    def submit(self, s):
        a, phone = s.app, s.phone.get()
        if not valid_phone(phone):
            return s.fail("err_phone")
        acc = a.auth.find("driver", phone)
        if not acc:
            return s.fail("err_noacct")
        s.fail(None)
        a.go(OtpScreen, SmsChallenge(phone, LoginScreen, lambda: a.signed_in(acc)))


class StaffLogin(LoginMethod):
    """Admin: ID + password, then a code from an authenticator app. Locks after repeated failures."""
    sub = "sub_admin"

    def build(self, s):
        s.lbl(self.sub, fg=MUTED, pady=(14, 8))
        s.lbl("admin_id", weight="bold")
        s.adminid = Field(s)
        s.lbl("pw", weight="bold", pady=(12, 0))
        s.pw = Field(s, "pass")
        s.error()
        s.btn("continue_btn", lambda: self.submit(s))
        s.lbl("admin_note", size=13, fg=MUTED, pady=(18, 0))
        s.first = s.adminid

    def submit(self, s):
        a, who, pw = s.app, s.adminid.get().lower(), s.pw.get()
        if not who:
            return s.fail("err_id")
        if len(pw) < 6:
            return s.fail("err_pw")
        try:
            acc = a.auth.login("admin", who, pw)
        except AuthError as e:
            return s.fail(str(e))
        s.fail(None)
        a.go(OtpScreen, TotpChallenge(acc, LoginScreen, lambda: a.signed_in(acc)))


METHODS = {"customer": PasswordLogin(), "driver": OtpLogin(), "admin": StaffLogin()}


class LoginScreen(Screen):
    def build(self):
        self.phone = self.pw = self.adminid = None
        self.heading("login_title")
        RoleBar(self, tuple(ROLES), self.rebuild)
        self.make_body()
        self.rebuild()

    def rebuild(self):
        self.swap_body()
        self.phone = self.pw = self.adminid = None
        METHODS[self.app.role].build(self)
        self.host = self

    def on_show(self, ident=""):
        self.rebuild()                                   # fresh form, nothing typed is kept
        field = self.phone or self.adminid
        if ident and field:
            field.set(ident)

    def submit(self):
        METHODS[self.app.role].submit(self)


class SignupScreen(Screen):
    def build(self):
        self.heading("su_title")
        RoleBar(self, ("customer", "driver"), self.pick)
        self.make_body()
        self.rebuild()

    def pick(self):
        if self.app.role == "driver":                    # drivers apply through the full 'Drive with us' flow
            self.app.set_role("customer")
            return self.app.show_join()
        self.rebuild()

    def rebuild(self):
        self.swap_body()
        self.lbl("name", weight="bold")
        self.fullname = Field(self)
        self.lbl("phone", weight="bold", pady=(6, 0))
        self.phone = Field(self, "phone")
        self.lbl("address", weight="bold", pady=(6, 0))
        self.address = Field(self)
        self.lbl("email", weight="bold", pady=(6, 0))
        self.email = Field(self)
        self.lbl("pw", weight="bold", pady=(6, 0))
        self.extra = Field(self, "pass")
        self.error()
        self.btn("su_btn", self.submit)
        self.footer("have_acc", "login_link", lambda: self.app.go(LoginScreen))
        self.lbl("terms", size=12, fg=MUTED, justify="center", anchor="center", pady=(14, 0))
        self.host, self.first = self, self.fullname

    def on_show(self):
        self.app.set_role("customer")
        self.rebuild()

    def submit(self):
        a = self.app
        name, phone, pw = self.fullname.get(), self.phone.get(), self.extra.get()
        addr, mail = self.address.get(), self.email.get()
        try:
            tc.check_name(name)
        except tc.TaxiError:
            return self.fail("err_name")
        if not valid_phone(phone):
            return self.fail("err_phone")
        if len(addr) < 3:
            return self.fail("err_addr")
        try:
            tc.check_email(mail)
        except tc.TaxiError:
            return self.fail("err_mail")
        if len(pw) < 6:
            return self.fail("err_pw")
        if a.auth.find("customer", phone):
            return self.fail("err_exists")
        self.fail(None)

        def verified():                                  # runs once the code is right
            a.auth.register("customer", phone, name, password=pw, address=addr, email=mail)
            a.done("ok_signup", to_login)

        def to_login():
            a.go(LoginScreen, phone)

        a.go(OtpScreen, SmsChallenge(phone, SignupScreen, verified))


class OtpScreen(Screen):
    ch, job, left = None, None, 0

    def build(self):
        self.title_w = self.heading("otp_title")
        self.sub_w = self.lbl("otp_sub", fg=MUTED)
        row = tk.Frame(self, bg=CREAM)
        row.pack(anchor="w", pady=(px(4), 0))
        self.shown = tk.Label(row, bg=CREAM, fg=DEEP_BLUE, font=fnt(20, "bold"))
        self.shown.pack(side="left")
        self.link("change", self.go_back, fg=CRIMSON, parent=row, side="left", padx=(14, 0))
        self.boxes = CodeBoxes(self, self.submit)
        self.error()
        self.err.config(anchor="n", justify="center")
        self.demo = tk.Label(self, bg=CREAM, fg=MUTED, font=fnt(14))
        self.demo.pack()
        self.btn("verify", self.submit)
        self.resend = tk.Label(self, bg=CREAM, font=fnt(15))
        self.resend.pack(pady=(px(16), 0))
        self.resend.bind("<Button-1>", lambda e: self.ch.resend and not self.left and self.send())
        self.first = self.boxes

    def go_back(self):
        self.app.go(self.ch.back, self.ch.prefill)

    def on_show(self, ch):
        self.ch, self.back = ch, ch.back
        self.shown.config(text=ch.shown)
        self.send()

    def on_hide(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None

    def send(self):
        self.on_hide()
        self.ch.issue()
        self.boxes.clear()
        self.fail(None)
        self.left = RESEND_SECONDS if self.ch.resend else 0
        self.tick()

    def tick(self):
        self.refresh()
        if self.left or not self.ch.resend:              # authenticator codes keep refreshing while open
            self.job = self.after(1000, self.step)

    def step(self):
        self.left = max(0, self.left - 1)
        self.tick()

    def refresh(self):
        ch = self.ch
        if not ch:
            return
        self.title_w.config(text=self.t(ch.title_key), font=fnt(34, "bold", True))
        self.sub_w.config(text=self.t(ch.sub_key))
        code = ch.demo()
        self.demo.config(text=self.t(ch.demo_key).format(code=code) if code else "")
        if not ch.resend:
            self.resend.config(text="")
        elif self.left:
            self.resend.config(text=self.t("resend_in").format(s=f"0:{self.left:02d}"), fg=MUTED,
                               font=fnt(15), cursor="arrow")
        else:
            self.resend.config(text=self.t("resend"), fg=CRIMSON, font=fnt(15, "bold underline"), cursor="hand2")

    def submit(self):
        if self.app.current is not self:
            return
        code = self.boxes.code()
        if len(code) < OTP_LEN:
            return self.fail("err_otp_len")
        if not self.ch.check(code):
            self.boxes.clear()
            self.boxes.focus_set()
            return self.fail(self.ch.err_key)
        self.ch.then()


class NewPassScreen(Screen):
    acc = None

    def build(self):
        self.heading("np_title")
        self.lbl("np_sub", fg=MUTED, pady=(0, 10))
        self.lbl("np", weight="bold")
        self.p1 = Field(self, "pass")
        self.lbl("cp", weight="bold", pady=(12, 0))
        self.p2 = Field(self, "pass")
        self.error()
        self.btn("np_btn", self.submit)
        self.first = self.p1

    def on_show(self, acc):
        self.acc = acc
        self.p1.clear()
        self.p2.clear()
        self.fail(None)

    def submit(self):
        a, pw = self.app, self.p1.get()
        if len(pw) < 6:
            return self.fail("err_pw")
        if pw != self.p2.get():
            return self.fail("err_match")
        a.auth.reset(self.acc.role, self.acc.ident, pw)
        a.done("ok_reset", lambda: a.go(LoginScreen, self.acc.ident))


class DoneScreen(Screen):
    key, fmt, action = "ok_signup", {}, staticmethod(lambda: None)

    def build(self):
        d = px(150)
        c = tk.Canvas(self, width=d, height=d, bg=CREAM, highlightthickness=0)
        c.create_oval(px(4), px(4), d - px(4), d - px(4), outline=CRIMSON_SOFT, width=px(4))
        c.create_oval(px(20), px(20), d - px(20), d - px(20), fill=GOLD, outline="")
        c.create_line(*(px(v) for v in (46, 78, 68, 100, 106, 54)), fill=CRIMSON_DARK, width=px(10),
                      capstyle="round", joinstyle="round")
        c.pack(pady=(px(60), px(20)))
        self.msg = tk.Label(self, bg=CREAM, fg=INK, font=fnt(22, "bold"), wraplength=px(FW), justify="center")
        self.msg.pack(pady=(0, px(26)))
        self.btn("done_btn", self.submit)

    def on_show(self, key, action, fmt):
        self.key, self.action, self.fmt = key, action, fmt
        self.refresh()

    def refresh(self):
        fmt = dict(self.fmt)
        if "role" in fmt:
            fmt["role"] = self.t("role_" + fmt["role"])
        self.msg.config(text=self.t(self.key).format(**fmt))

    def submit(self):
        self.action()


SignupScreen.back = NewPassScreen.back = LoginScreen


# ================================================================ customer home
KM_PER_PX = .01885                                    # map pixels -> road kilometres (rough)


@dataclass(frozen=True)
class Place:
    key: str
    x: int
    y: int

    @property
    def name_key(self):
        return "pl_" + self.key


@dataclass(frozen=True)
class Service:
    key: str
    base: int
    per_km: int
    kmh: int
    nearby: int
    eta: int

    def fare(self, km):
        return int(5 * round((self.base + self.per_km * km) / 5))

    def minutes(self, km):
        return max(3, round(km / self.kmh * 60))


@dataclass(frozen=True)
class DriverInfo:
    name: str
    plate: str
    rating: float
    trips: int


PLACES = {p.key: p for p in (
    Place("thamel", 690, 372), Place("durbarmarg", 770, 340), Place("swayam", 600, 288),
    Place("pashupati", 950, 330), Place("boudha", 1030, 255), Place("airport", 1120, 385),
    Place("baneshwor", 930, 455), Place("patan", 800, 575), Place("bhaktapur", 1190, 520))}
PICKUP = PLACES["thamel"]
SERVICES = (Service("taxi", 80, 45, 24, 12, 3),)
DRIVERS = (DriverInfo("Ram Bahadur", "Ba 1 Cha 1234", 4.9, 2310), DriverInfo("Sita Gurung", "Ba 2 Pa 7788", 4.8, 1544),
           DriverInfo("Kiran Thapa", "Ba 3 Kha 4521", 4.7, 980))
RIDES = (("thamel", "patan", "taxi", 380, "d_yesterday"), ("baneshwor", "thamel", "taxi", 240, "d_mon"),
         ("thamel", "airport", "taxi", 520, "d_sat"), ("durbarmarg", "boudha", "taxi", 260, "d_fri"),
         ("patan", "bhaktapur", "taxi", 390, "d_thu"), ("thamel", "pashupati", "taxi", 310, "d_wed"))
TXNS = (("txn_topup", "", 1000, "d_mon"), ("txn_ride", "thamel", -140, "d_mon"), ("txn_topup", "", 500, "d_fri"))
@dataclass
class Ride:
    """One booking, shared by the customer who made it, the driver who takes it and the admin who watches it."""
    id: str
    rider: str
    pk: Place
    dp: Place
    fare: int
    km: float
    customer: object = None                 # the customer account (None for walk-in requests)
    status: str = "searching"               # searching, accepted, arrived, trip, done, cancelled
    driver: object = None                   # the driver account (None while searching or for the demo driver)
    dname: str = ""
    pin: str = field(default_factory=lambda: str(random.randint(1000, 9999)))
    declined: set = field(default_factory=set)


class Dispatch:
    def __init__(self):
        self.rides, self.n = [], 20426

    def add(self, **kw):
        self.n += 1
        self.rides.insert(0, Ride(f"R-{self.n}", **kw))
        return self.rides[0]

    def open_for(self, drv):                # oldest customer request this driver hasn't turned down
        return next((r for r in reversed(self.rides) if r.status == "searching" and r.customer and drv.ident not in r.declined), None)


PROMO_CODES = ("YATRA50", "AIRPORT", "GROUP20")
PROMOS = ((CRIMSON, CRIMSON_DARK), (DEEP_BLUE, "#0A2A78"), ("#E08A00", "#B86E00"))


def km_between(a, b):
    return math.hypot(a.x - b.x, a.y - b.y) * KM_PER_PX


def curve(pts, n=12):
    """Sample a smooth path through control points (quadratic blends between mid-points, like Tk's smooth lines)."""
    mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:])]
    out = [pts[0], mids[0]]
    for i in range(1, len(pts) - 1):
        (ax, ay), (cx, cy), (bx, by) = mids[i - 1], pts[i], mids[i]
        for k in range(1, n + 1):
            t = k / n
            out.append(((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t * t * bx,
                        (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t * t * by))
    return out + [pts[-1]]


def along(pts, f):
    """Point a fraction f (0..1) of the way along a polyline."""
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    d = max(0, min(1, f)) * sum(seg)
    for (a, b), n in zip(zip(pts, pts[1:]), seg):
        if n and d <= n:
            return a[0] + (b[0] - a[0]) * d / n, a[1] + (b[1] - a[1]) * d / n
        d -= n
    return pts[-1]


class Car:
    """A little car looping along a road, for the live map."""

    def __init__(self, pts, speed, start=0.0):
        self.pts = pts if pts[0] == pts[-1] else pts + pts[-2::-1]       # open roads: drive there and back
        self.seg = [math.dist(a, b) for a, b in zip(self.pts, self.pts[1:])]
        self.total, self.speed, self.t = sum(self.seg), speed, start

    def pos(self, dt):
        self.t = (self.t + self.speed * dt) % self.total
        d = self.t
        for (a, b), n in zip(zip(self.pts, self.pts[1:]), self.seg):
            if n and d <= n:
                return a[0] + (b[0] - a[0]) * d / n, a[1] + (b[1] - a[1]) * d / n
            d -= n
        return self.pts[-1]


RING = [(894 + 330 * math.cos(a), 430 + 290 * math.sin(a)) for a in (i * math.tau / 40 for i in range(41))]
ROADS = (
    [(770, 150), (770, 330), (765, 480), (780, 650)],                      # Kantipath
    [(560, 372), (690, 372), (770, 345)],                                  # Thamel road
    [(700, 430), (930, 455), (1060, 470), (1190, 520), (1280, 545)],       # Araniko Highway
    [(930, 455), (1000, 420), (1120, 385)],                                # airport road
    [(770, 345), (870, 335), (950, 330), (1050, 300), (1030, 255)],        # Gaushala to Boudha
    [(690, 372), (640, 330), (600, 288)],                                  # Swayambhu road
    [(770, 480), (790, 560), (800, 575), (760, 660)],                      # Patan road
)
BAGMATI = curve([(508, 610), (600, 570), (690, 545), (760, 565), (830, 525), (900, 545), (980, 505),
                 (1060, 545), (1140, 600), (1280, 640)])
BISHNUMATI = curve([(590, 110), (625, 230), (650, 350), (662, 450), (700, 545)])
PARKS = ((900, -10, 330, 110, "#D3E3C0"), (860, 835, 300, 120, "#D3E3C0"), (600, 288, 48, 42, "#C9DDB0"),
         (985, 345, 52, 36, "#C9DDB0"), (805, 432, 36, 15, "#D3E3C0"))
CARS = ((RING, 95, 0), (RING[::-1], 80, 300), (RING, 70, 900), (ROADS[0], 70, 50), (ROADS[0], 60, 300),
        (ROADS[2], 80, 10), (ROADS[2], 65, 400), (ROADS[4], 55, 0), (ROADS[6], 50, 100))


class Kit(tk.Canvas):
    """Canvas with a small drawing kit in design pixels (shapes, text, buttons, icons) and toasts."""
    SOFT = "#9FB0E0"
    toast_text, toast_job = "", None

    def t(self, key):
        return self.app.t(key)

    def X(self, *v):
        return [c * S for c in v]

    @staticmethod
    def tg(tags):
        return ("ui",) + ((tags,) if isinstance(tags, str) else tuple(tags))

    @staticmethod
    def flat(pts):
        return [c for p in pts for c in p] if pts and isinstance(pts[0], (tuple, list)) else list(pts)

    def rect(self, x1, y1, x2, y2, fill, tags=()):
        return self.create_rectangle(*self.X(x1, y1, x2, y2), fill=fill, outline="", tags=self.tg(tags))

    def box(self, x1, y1, x2, y2, r=16, fill="white", outline="", width=1, tags=(), shadow=0, shc="#E4D8C2"):
        if shadow:
            rrect(self, *self.X(x1 + 2, y1 + shadow, x2 - 2, y2 + shadow), px(r), fill=shc, outline="", tags=self.tg(tags))
        kw = dict(outline=outline, width=px(width)) if outline else dict(outline="")
        return rrect(self, *self.X(x1, y1, x2, y2), px(r), fill=fill, tags=self.tg(tags), **kw)

    def oval(self, cx, cy, rx, ry, fill="", outline="", width=1, tags=()):
        kw = dict(outline=outline, width=px(width)) if outline else dict(outline="")
        return self.create_oval(*self.X(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, tags=self.tg(tags), **kw)

    def circle(self, cx, cy, r, fill="", outline="", width=1, tags=()):
        return self.oval(cx, cy, r, r, fill, outline, width, tags)

    def poly(self, pts, fill, tags=()):
        return self.create_polygon(*self.X(*self.flat(pts)), fill=fill, outline="", tags=self.tg(tags))

    def arc(self, x1, y1, x2, y2, start, extent, fill, tags=()):
        return self.create_arc(*self.X(x1, y1, x2, y2), start=start, extent=extent, style="chord", fill=fill,
                               outline="", tags=self.tg(tags))

    def line(self, pts, fill, width=2, tags=(), **kw):
        return self.create_line(*self.X(*self.flat(pts)), fill=fill, width=px(width), tags=self.tg(tags),
                                capstyle="round", joinstyle="round", **kw)

    def text(self, x, y, s, size=15, weight="normal", fill=INK, anchor="w", title=False, tags=(), width=0, **kw):
        if width:
            kw["width"] = px(width)
        return self.create_text(*self.X(x, y), text=s, anchor=anchor, fill=fill, font=fnt(size, weight, title),
                                tags=self.tg(tags), **kw)

    def hit(self, tag, fn):
        self.tag_bind(tag, "<Button-1>", lambda e: fn())
        self.tag_bind(tag, "<Enter>", lambda e: self.config(cursor="hand2"))
        self.tag_bind(tag, "<Leave>", lambda e: self.config(cursor=""))

    def pill(self, x1, y1, x2, y2, label, tag, cmd, primary=True, size=17):
        r = (y2 - y1) / 2
        if primary:
            self.box(x1 + 4, y1 + 6, x2 - 4, y2 + 3, r, fill="#F0B8C2", tags=tag)
            self.box(x1, y1, x2, y2, r, fill=CRIMSON, tags=tag)
            self.box(x1 + 12, y1 + 4, x2 - 12, (y1 + y2) / 2, r - 6, fill=mix(CRIMSON, "#FFFFFF", .14), tags=tag)
        else:
            self.box(x1, y1, x2, y2, r, fill="white", outline=DEEP_BLUE, width=2, tags=tag)
        self.text((x1 + x2) / 2, (y1 + y2) / 2 + 1, label, size, "bold", "white" if primary else DEEP_BLUE,
                  "center", title=True, tags=tag)
        self.hit(tag, cmd)

    def icon(self, name, cx, cy, col, bg="white", tags=()):
        L = lambda pts, w=2.5: self.line([(cx + x, cy + y) for x, y in pts], col, w, tags)
        Lb = lambda pts, w=2: self.line([(cx + x, cy + y) for x, y in pts], bg, w, tags)
        O = lambda x, y, r, **k: self.circle(cx + x, cy + y, r, tags=tags, **k)
        B = lambda x1, y1, x2, y2, r=3, fill=col: self.box(cx + x1, cy + y1, cx + x2, cy + y2, r, fill=fill, tags=tags)
        P = lambda *p, fill=col: self.poly([(cx + p[i], cy + p[i + 1]) for i in range(0, len(p), 2)], fill, tags)
        if name == "taxi":
            B(-20, -1, 20, 12, 5)
            P(-12, -1, -7, -11, 9, -11, 14, -1)
            B(-6, -16, 6, -11, 1)
            P(-9, -2, -6, -9, -1, -9, -1, -2, fill=bg)
            P(2, -2, 2, -9, 8, -9, 11, -2, fill=bg)
            O(-11, 12, 5, fill=col, outline=bg, width=2)
            O(11, 12, 5, fill=col, outline=bg, width=2)
        elif name == "nav_bookings":
            B(-13, -10, 13, 13, 4)
            Lb([(-13, -3), (13, -3)])
            L([(-7, -14), (-7, -8)])
            L([(7, -14), (7, -8)])
            for x, y in ((-7, 3), (0, 3), (7, 3), (-7, 9), (0, 9)):
                B(x - 2, y - 2, x + 2, y + 2, 1, bg)
        elif name == "nav_home":
            P(-14, 0, 0, -13, 14, 0)
            B(-10, 0, 10, 13, 2)
            B(-3, 4, 3, 13, 0, bg)
        elif name == "nav_rides":
            O(0, 0, 13, outline=col, width=2.5)
            L([(0, -8), (0, 0), (6, 4)])
        elif name == "nav_wallet":
            B(-14, -9, 14, 11, 5)
            Lb([(-14, -3), (14, -3)])
            O(8, 4, 2.5, fill=bg)
        elif name == "nav_offers":
            O(0, 0, 13, outline=col, width=2.5)
            self.text(cx, cy + 1, "%", 15, "bold", col, "center", tags=tags)
        elif name == "nav_profile":
            O(0, -7, 6, fill=col)
            self.arc(cx - 12, cy + 2, cx + 12, cy + 26, 0, 180, col, tags)
        elif name == "nav_logout":
            L([(-4, -12), (-12, -12), (-12, 12), (-4, 12)])
            L([(-2, 0), (12, 0)])
            L([(7, -5), (12, 0), (7, 5)])
        elif name == "nav_switch":
            L([(-13, -5), (10, -5)])
            P(6, -11, 15, -5, 6, 1)
            L([(13, 7), (-10, 7)])
            P(-6, 1, -15, 7, -6, 13)
        elif name == "coin":
            O(0, 0, 14, fill=col)
            O(0, 0, 9, outline=bg, width=2)
            Lb([(0, -4), (0, 4)], 2.5)
        elif name == "shield":
            P(-12, -12, 12, -12, 12, 2, 0, 14, -12, 2)
            Lb([(-5, 0), (-1, 5), (6, -5)], 2.5)
        elif name == "doc":
            B(-11, -14, 11, 14, 3)
            Lb([(-6, -6), (6, -6)])
            Lb([(-6, 0), (6, 0)])
            Lb([(-6, 6), (2, 6)])
        elif name == "idcard":
            B(-16, -11, 16, 11, 4)
            O(-7, -1, 4, fill=bg)
            Lb([(0, -4), (10, -4)])
            Lb([(0, 2), (10, 2)])
        elif name == "camera":
            B(-15, -8, 15, 12, 4)
            P(-6, -8, -3, -13, 3, -13, 6, -8)
            O(0, 2, 6, fill=bg)
            O(0, 2, 3, fill=col)
        elif name == "pin":
            O(0, -3, 6, fill=col)
            P(-5, 0, 5, 0, 0, 10)
            O(0, -3, 2.2, fill=bg)
        elif name == "check":
            L([(-8, 0), (-2, 7), (9, -7)], 4)
        elif name == "share":
            for x, y in ((-7, 0), (7, -7), (7, 7)):
                O(x, y, 3.5, fill=col)
            L([(-7, 0), (7, -7)], 1.8)
            L([(-7, 0), (7, 7)], 1.8)

    MAPBG = "#EFE7D6"
    bar, menu, ROLE = None, False, ""

    def place_label(self, name):
        """A place name stored in the text files, shown in the current language."""
        key = next((k for k in PLACES if T["pl_" + k][0] == name), None)
        return self.t("pl_" + key) if key else name

    def draw_valley(self):
        """The Kathmandu valley map: parks, rivers, side streets, ring road and main roads."""
        self.rect(508, 0, 1280, 800, self.MAPBG)
        for cx, cy, rx, ry, col in PARKS:
            self.oval(cx, cy, rx, ry, col)
        for pts, w in ((BAGMATI, 20), (BISHNUMATI, 15)):
            self.line(pts, "#A9CFE8", w + 6)
            self.line(pts, "#C9E4F4", w)
        rnd = random.Random(11)
        for _ in range(44):
            x, y, d = rnd.randint(540, 1240), rnd.randint(70, 730), rnd.randint(50, 130)
            self.line([(x, y), (x + d, y)] if rnd.random() < .5 else [(x, y), (x, y + d)], "#FBF8F1", 4)
        self.text(900, 668, self.t("city"), 54, "bold", "#E3D8C0", "center", title=True)
        self.line(RING, "#E3B866", 17)
        self.line(RING, "#F8DC9B", 12)
        for pts in ROADS:
            c = curve(pts, 6)
            self.line(c, "#D6CCB6", 12)
            self.line(c, "white", 8)

    def pin(self, x, y, col, dot=True):
        self.poly([(x - 10, y - 20), (x + 10, y - 20), (x, y)], col)
        self.circle(x, y - 28, 14, fill=col, outline="white", width=2)
        if dot:
            self.circle(x, y - 28, 5, fill="white")
        else:
            self.rect(x - 5, y - 33, x + 5, y - 23, "white")

    def chip(self, x1, y1, x2, y2, label, fg, bg, tags=()):
        self.box(x1, y1, x2, y2, (y2 - y1) / 2, fill=bg, tags=tags)
        self.text((x1 + x2) / 2, (y1 + y2) / 2, label, 12, "bold", fg, "center", tags=tags)

    def avatar(self, cx, cy, r, letter, fill=CRIMSON, tags=()):
        self.circle(cx, cy, r, fill=fill, tags=tags)
        self.text(cx, cy + 1, letter, int(r * .85), "bold", "white", "center", title=True, tags=tags)

    def card(self, y1, y2):
        self.box(116, y1, 480, y2, 24, fill="white", outline=BORDER, width=1, shadow=3)

    def progress(self, y, f):
        x1, x2 = 136, 460
        self.box(x1, y, x2, y + 8, 4, fill="#F0E6D2")
        self.bar = (self.box(x1, y, x1 + (x2 - x1) * max(f, .02), y + 8, 4, fill=CRIMSON), x1, y, x2)

    def page(self, title, sub=""):
        self.rect(88, 0, 1280, 800, CREAM)
        self.text(140, 74, title, 30, "bold", INK, title=True)
        if sub:
            self.text(140, 108, sub, 15, fill=MUTED)
        for x in range(88, 1280, 24):
            self.poly([(x, 800), (x + 12, 788), (x + 24, 800)], GOLD if x // 24 % 2 == 0 else CRIMSON)

    def rail(self, items, active):
        """Left navigation rail: items are (tab key, icon name, label key)."""
        self.rect(0, 0, 88, 800, NAVY)
        self.circle(44, 52, 24, fill=GOLD, tags="logo")
        self.poly([(30, 63), (39, 43), (44, 51), (50, 40), (59, 63)], INK, "logo")
        self.poly([(37, 49), (39, 43), (41, 47)], "white", "logo")
        self.hit("logo", lambda: self.go_tab(items[0][0]))
        for i, (key, ic, label) in enumerate(items):
            yc, on, tag = 160 + i * (80 if len(items) > 5 else 90), key == active, "nav_" + key
            if on:
                self.box(10, yc - 36, 78, yc + 36, 18, fill=CRIMSON, tags=tag)
            col, bg = ("white", CRIMSON) if on else (self.SOFT, NAVY)
            self.icon(ic, 44, yc - 8, col, bg, tag)
            self.text(44, yc + 24, self.t(label), 11, "bold", col, "center", tags=tag)
            self.hit(tag, lambda k=key: self.go_tab(k))
        self.icon("nav_switch", 44, 628, self.SOFT, NAVY, "nav_switch")
        self.text(44, 656, self.t("nav_switch"), 11, "bold", self.SOFT, "center", tags="nav_switch")
        self.hit("nav_switch", self.toggle_menu)
        self.icon("nav_logout", 44, 722, self.SOFT, NAVY, "nav_logout")
        self.text(44, 752, self.t("nav_logout"), 11, "bold", self.SOFT, "center", tags="nav_logout")
        self.hit("nav_logout", self.app.logout)
        for x in range(0, 88, 16):
            self.poly([(x, 800), (x + 8, 790), (x + 16, 800)], GOLD if x // 16 % 2 == 0 else CRIMSON)

    def toggle_menu(self):
        self.menu = not self.menu
        self.render()

    def draw_menu(self):
        """Pop-up on the rail: jump to the demo customer, driver or admin without signing out."""
        self.box(100, 470, 330, 716, 22, fill="white", outline=BORDER, width=1, shadow=4)
        self.text(124, 500, self.t("sw_title"), 15, "bold", INK)
        for i, role in enumerate(("customer", "driver", "admin")):
            y, on, tag = 524 + i * 62, role == self.ROLE, "swr_" + role
            self.box(114, y, 316, y + 50, 25, fill=CRIMSON if on else "#F7EFE0", tags=tag)
            self.text(215, y + 25, self.t("role_" + role), 15, "bold", "white" if on else INK, "center", tags=tag)
            self.hit(tag, lambda r=role: self.app.switch(r))

    def draw_toast(self, cx=684):
        if self.menu:
            self.draw_menu()
        if self.toast_text:
            w = len(self.toast_text) * 8 + 44
            self.box(cx - w / 2, 722, cx + w / 2, 764, 21, fill=INK)
            self.text(cx, 743, self.toast_text, 14, "bold", "white", "center")

    def toast(self, msg):
        if self.toast_job:
            self.after_cancel(self.toast_job)
        self.toast_text = msg
        self.toast_job = self.after(2200, self.clear_toast)
        self.render()

    def clear_toast(self):
        self.toast_text, self.toast_job = "", None
        if self.active:
            self.render()


class HomeView(Kit):
    """Customer home: live valley map, the taxi booking flow (plan, book, driver, trip, done) and wallet."""
    ROLE = "customer"
    MAPBG, SOFT = "#EFE7D6", "#9FB0E0"
    NAV = (("home", 0), ("bookings", 0), ("rides", 0), ("wallet", 0), ("offers", 0), ("profile", 0))
    SEARCH_SECS, APPROACH_SECS, TRIP_SECS = 2.6, 8.0, 10.0

    def __init__(self, parent, app):
        super().__init__(parent, width=px(BASE_W), height=px(BASE_H), highlightthickness=0, bg=CREAM)
        self.app, self.active, self.user, self.fullname, self.phone = app, False, "", "", ""
        self.acc = self.ride = None
        self.fresh()
        self.svc, self.dest, self.state, self.phase = SERVICES[0], None, "idle", "coming"
        self.promo, self.promo_at, self.stars, self.last = 0, time.time(), 0, time.time()
        self.driver, self.ride_pin, self.t0, self.job = None, "", 0.0, None
        self.ph, self.sugg_on, self.sugg_rect, self.toast_text, self.toast_job = True, False, None, "", None
        self.approach, self.route, self.drv_xy = [], [], (0, 0)
        self.cars = [Car(p, v, t) for p, v, t in CARS]
        self.car_ids, self.rings, self.flow, self.spin, self.bar, self.eta_t = [], [], None, None, None, None
        self.entry = tk.Entry(self, bd=0, relief="flat", highlightthickness=0, bg="white", fg=MUTED,
                              insertbackground=CRIMSON, font=fnt(17))
        self.create_window(*self.X(166, 254), window=self.entry, anchor="w", width=px(272), height=px(30), tags="entry")
        self.entry.bind("<FocusIn>", self.on_focus_in)
        self.entry.bind("<FocusOut>", self.on_focus_out)
        self.entry.bind("<KeyRelease>", self.on_type)
        self.entry.bind("<Return>", self.on_return)
        self.entry.bind("<Escape>", lambda e: self.close_suggestions())
        self.bk_pick = self.bk_drop = self.bk_edit = None
        self.bk_err = ""
        for name, x in (("dentry", 176), ("tentry", 416)):        # date and time boxes of the Bookings tab
            e = tk.Entry(self, bd=0, relief="flat", highlightthickness=0, bg="white", fg=INK, insertbackground=CRIMSON, font=fnt(17))
            e.bind("<Return>", lambda ev: self.bk_submit())
            self.create_window(*self.X(x, 514), window=e, anchor="w", width=px(196), height=px(30), tags="bkw", state="hidden")
            setattr(self, name, e)
        self.bind("<Button-1>", self.on_click)
        self.tick()

    # ------------------------------------------------------------- lifecycle
    def fresh(self):
        """Demo data for a new session: pickup, tab, wallet, saved places, ride history."""
        self.pickup, self.tab, self.picker = PICKUP, "home", None
        self.balance, self.pay, self.topup, self.code, self.last_fare = 1250, "cash", 500, "", 0
        self.saved, self.history, self.txns = {"home": "baneshwor", "work": "durbarmarg"}, list(RIDES), list(TXNS)

    def show(self, acc):
        self.fullname, self.phone = acc.name or acc.ident, acc.ident
        self.user = self.fullname.split()[0]
        self.active, self.last, self.menu = True, time.time(), False
        if acc is not self.acc:                            # the same customer coming back keeps their trip and wallet
            self.acc, self.ride = acc, None
            self.fresh()
            self.reset(render=False)
            self.bk_reset()
        self.tab, self.picker = "home", None
        self.sync()
        self.place(x=0, y=0)
        self.render()

    def sync(self):
        """Catch up with what a driver did to this customer's ride while they were away."""
        r = self.ride
        if not r:
            return
        if self.state == "search" and r.status not in ("searching", "cancelled"):
            if r.driver:
                self.driver = DriverInfo(r.driver.name, r.driver.plate, 4.9, 1241)
            self.begin_pickup(render=False)
        st = r.status
        if self.state == "driver" and st == "arrived":
            self.phase = "arrived"
        if self.state == "driver" and st in ("trip", "done"):
            self.start_trip(render=False)
            r.status = st
        if self.state == "trip" and st == "done":
            self.finish(render=False)

    def suspend(self):
        self.active = False
        self.place_forget()

    def resume(self):
        self.active, self.last = True, time.time()
        self.place(x=0, y=0)
        self.render()

    def hide(self):
        self.active = False
        self.place_forget()
        for job in (self.job, self.toast_job):
            if job:
                self.after_cancel(job)
        self.job = self.toast_job = None
        self.toast_text = ""

    def retext(self):
        if self.ph:
            self.set_placeholder()
        elif self.dest:
            self.set_entry(self.t(self.dest.name_key))
        if self.active:
            self.render()

    @property
    def km(self):
        return km_between(self.pickup, self.dest) if self.dest else 0

    # ------------------------------------------------------------- rendering
    def render(self):
        self.delete("ui")
        self.config(cursor="")
        self.car_ids, self.rings, self.flow, self.spin, self.bar, self.eta_t = [], [], None, None, None, None
        home = self.tab == "home" and not self.picker
        self.itemconfig("entry", state="normal" if home else "hidden")
        self.itemconfig("bkw", state="normal" if self.tab == "bookings" and not self.picker else "hidden")
        self.entry.config(state="normal" if self.state in ("idle", "planned") else "readonly")
        if self.picker:
            self.draw_picker()
            self.rail([(k, "nav_" + k, "nav_" + k) for k, _ in self.NAV], self.tab)
        elif self.tab == "home":
            self.draw_map()
            self.rect(88, 0, 508, 800, CREAM)                # the left panel covers any map overflow
            self.rect(508, 0, 512, 800, "#E6DAC4")
            self.rail([(k, "nav_" + k, "nav_" + k) for k, _ in self.NAV], self.tab)
            self.draw_left()
            self.suggest()
        else:
            getattr(self, "page_" + self.tab)()
            self.rail([(k, "nav_" + k, "nav_" + k) for k, _ in self.NAV], self.tab)
        self.draw_toast()

    def draw_map(self):
        self.draw_valley()
        self.draw_route()
        for car in self.cars:
            x, y = car.pos(0)
            self.car_ids.append((self.circle(x, y, 6, fill=GOLD, outline=INK, width=1.5), self.circle(x, y, 2, fill=INK)))
        self.draw_places()
        self.draw_trip_marker()
        self.draw_pin(self.pickup.x, self.pickup.y, DEEP_BLUE, True)
        if self.dest:
            self.draw_pin(self.dest.x, self.dest.y, CRIMSON, False)
        n = self.svc.nearby
        self.box(532, 22, 722, 58, 18, fill="white", shadow=3, shc="#CFC7B6")
        self.circle(554, 40, 6, fill=GOLD, outline=INK, width=1.5)
        self.text(570, 40, self.t("nearby").format(n=n), 13, "bold")
        self.circle(1236, 100, 19, fill="white", outline="#E1D7C2", width=1)           # compass
        self.poly([(1236, 84), (1230, 100), (1242, 100)], CRIMSON)
        self.poly([(1236, 116), (1230, 100), (1242, 100)], "#B9B0A0")
        for x in range(508, 1280, 24):                                                    # dhaka edge
            self.poly([(x, 800), (x + 12, 786), (x + 24, 800)], GOLD if x // 24 % 2 == 0 else CRIMSON)

    def draw_route(self):
        if not self.dest:
            return
        a, b = self.pickup, self.dest
        mx = (a.x + b.x) / 2
        self.route = curve([(a.x, a.y), (mx, a.y), (mx, b.y), (b.x, b.y)], 10)
        self.line(self.route, "white", 13)
        self.line(self.route, CRIMSON, 7)
        self.flow = self.line(self.route, "white", 2, dash=(px(6), px(10)))
        label = f"{self.t('km').format(v=f'{self.km:.1f}')}  ·  {self.t('mins').format(v=self.svc.minutes(self.km))}"
        w = len(label) * 6.8 + 26
        my = (a.y + b.y) / 2
        self.box(mx - w / 2, my - 15, mx + w / 2, my + 15, 15, fill="white", outline=CRIMSON, width=2)
        self.text(mx, my, label, 12, "bold", CRIMSON, "center")

    def draw_places(self):
        for p in PLACES.values():
            name, on = self.t(p.name_key), p is self.dest
            tag = "mp_" + p.key
            w = len(name) * 7.4 + 20
            if p is self.pickup:
                self.box(p.x - 22 - w, p.y - 52, p.x - 22, p.y - 28, 12, fill=DEEP_BLUE)
                self.text(p.x - 12 - w, p.y - 40, name, 12, "bold", "white")
                continue
            x0 = p.x + 12 if p.x + 12 + w < 1270 else p.x - 12 - w                  # flip to the left near the map edge
            self.circle(p.x, p.y, 7, fill="white", outline=CRIMSON if on else DEEP_BLUE, width=3, tags=tag)
            self.box(x0, p.y - 12, x0 + w, p.y + 12, 12, fill="white", tags=tag, shadow=2, shc="#D8D0BE")
            self.text(x0 + 10, p.y, name, 12, "bold", CRIMSON if on else INK, tags=tag)
            self.hit(tag, lambda p=p: self.choose(p))

    def draw_pin(self, x, y, col, pickup):
        if pickup:
            self.rings = [self.circle(x, y, 12, outline=DEEP_BLUE, width=2) for _ in range(2)]
        self.poly([(x - 10, y - 20), (x + 10, y - 20), (x, y)], col)
        self.circle(x, y - 28, 14, fill=col, outline="white", width=2)
        if pickup:
            self.circle(x, y - 28, 5, fill="white")
        else:
            self.rect(x - 5, y - 33, x + 5, y - 23, "white")

    def draw_trip_marker(self):
        if self.state not in ("driver", "trip"):
            return
        if self.state == "trip":
            f = (time.time() - self.t0) / self.TRIP_SECS
            x, y = along(self.route, f)
        elif self.phase == "arrived":
            x, y = self.pickup.x + 34, self.pickup.y + 6
        else:
            x, y = along(self.approach, (time.time() - self.t0) / self.APPROACH_SECS)
            self.line(self.approach, DEEP_BLUE, 4)
        self.drv_xy = (x, y)
        self.box(x - 17, y - 10, x + 17, y + 10, 7, fill=GOLD, outline=INK, width=2, tags="drv")
        self.box(x - 9, y - 7, x + 9, y + 1, 3, fill="#BFE3FF", tags="drv")
        self.circle(x - 10, y + 10, 4, fill=INK, tags="drv")
        self.circle(x + 10, y + 10, 4, fill=INK, tags="drv")

    # ------------------------------------------------------------- left side: rail + panel
    def draw_left(self):
        pk = self.pickup
        self.box(116, 28, 352, 64, 18, fill="white", outline=BORDER, width=1, tags="locchip")
        self.icon("pin", 138, 47, CRIMSON, "white", "locchip")
        self.text(156, 46, self.t("loc_chip") if pk is PICKUP else self.t(pk.name_key), 14, "bold", tags="locchip")
        self.line([(326, 44), (331, 49), (336, 44)], MUTED, 2, "locchip")
        self.hit("locchip", lambda: self.open_picker("pickup"))
        self.circle(462, 46, 20, fill=CRIMSON, tags="avatar")
        self.text(462, 47, self.user[:1].upper(), 17, "bold", "white", "center", title=True, tags="avatar")
        self.hit("avatar", lambda: self.go_tab("profile"))
        self.text(116, 106, self.t("namaste_user").format(name=self.user), 30, "bold", INK, title=True)
        self.text(116, 138, self.t("where_today"), 15, fill=MUTED)
        # search card: pickup (tap to change) + drop-off (the entry lives on top of this card)
        self.box(116, 160, 480, 288, 22, fill="white", outline=BORDER, width=1, shadow=4)
        self.box(124, 166, 472, 214, 14, fill="white", tags="pickrow")
        self.circle(142, 196, 12, outline="#C9D6F2", width=2, tags="pickrow")
        self.circle(142, 196, 6, fill=DEEP_BLUE, tags="pickrow")
        self.text(166, 177, self.t("pickup"), 10, "bold", MUTED, tags="pickrow")
        name = self.t(pk.name_key)
        self.text(166, 197, f"{self.t('current_loc')}  ·  {name}" if pk is PICKUP else name, 15, "bold", tags="pickrow")
        self.text(464, 197, self.t("change"), 13, "bold", CRIMSON, "e", tags="pickrow")
        self.hit("pickrow", lambda: self.open_picker("pickup"))
        self.line([(142, 210), (142, 244)], "#C9C2B2", 2, dash=(px(2), px(5)))
        self.line([(166, 217), (456, 217)], BORDER, 1)
        self.text(166, 229, self.t("dropoff"), 10, "bold", MUTED)
        self.box(136, 248, 148, 260, 3, fill=CRIMSON)
        if self.dest and self.state in ("idle", "planned"):
            self.circle(458, 254, 11, fill="#F3E8D6", tags="clear")
            self.text(458, 253, "×", 17, "bold", MUTED, "center", tags="clear")
            self.hit("clear", self.clear_dest)
        self.draw_tiles()
        {"idle": self.p_idle, "planned": self.p_planned, "search": self.p_search,
         "driver": self.p_driver, "trip": self.p_trip, "done": self.p_done}[self.state]()

    def draw_tiles(self):
        self.text(116, 314, self.t("choose_ride"), 15, "bold")
        self.box(116, 332, 480, 440, 18, fill="#FFE9ED", outline=CRIMSON, width=2, tags="svc")
        self.circle(172, 386, 30, fill="white", tags="svc")
        self.icon("taxi", 172, 386, CRIMSON, "white", "svc")
        self.text(224, 372, self.t("svc_taxi"), 19, "bold", CRIMSON, title=True, tags="svc")
        self.text(224, 400, self.t("min_away").format(n=self.svc.eta), 13, fill=MUTED, tags="svc")
        if self.dest:
            self.text(460, 386, self.t("rs").format(v=self.price()), 22, "bold", CRIMSON, "e", title=True, tags="svc")

    def p_idle(self):
        x = 116
        for key, saved in ((self.saved["home"], "saved_home"), (self.saved["work"], "saved_work"), ("boudha", ""), ("airport", "")):
            name = self.t(saved or "pl_" + key)
            w, tag = len(name) * 8 + 38, "chip_" + key
            if x + w > 480:
                break
            self.box(x, 456, x + w, 490, 17, fill="white", outline=BORDER, width=1, tags=tag)
            self.circle(x + 17, 473, 4, fill=CRIMSON if saved else DEEP_BLUE, tags=tag)
            self.text(x + 29, 473, name, 13, "bold", INK, tags=tag)
            self.hit(tag, lambda k=key: self.choose(PLACES[k]))
            x += w + 8
        self.draw_promo()
        self.text(116, 630, self.t("recent"), 15, "bold")
        self.text(480, 630, self.t("see_all"), 13, "bold", CRIMSON, "e", tags="seeall")
        self.hit("seeall", lambda: self.go_tab("rides"))
        for i, (a, b, sv, fare, day) in enumerate(self.history[:2]):
            cy, tag = 672 + i * 56, f"recent{i}"
            self.box(116, cy - 26, 480, cy + 26, 14, fill=CREAM, tags=tag)
            self.circle(140, cy, 18, fill="#F3E8D6", tags=tag)
            self.icon("nav_rides", 140, cy, MUTED, "#F3E8D6", tag)
            self.text(170, cy - 9, f"{self.t('pl_' + a)}  →  {self.t('pl_' + b)}", 14, "bold", tags=tag)
            self.text(170, cy + 11, f"{self.t(day)}  ·  {self.t('svc_' + sv)}", 12, fill=MUTED, tags=tag)
            self.text(476, cy, self.t("rs").format(v=fare), 14, "bold", INK, "e", tags=tag)
            self.hit(tag, lambda sv=sv, a=a, b=b: self.rebook(sv, a, b))

    def draw_promo(self):
        self.delete("promo")
        a, b = PROMOS[self.promo]
        n = self.promo + 1
        tag = ("promo",)
        self.box(116, 504, 480, 604, 22, fill=a, tags=tag)
        self.poly([(332, 602), (372, 556), (392, 578), (424, 540), (470, 602)], b, tag)
        self.poly([(424, 540), (413, 556), (424, 551), (433, 558)], "white", tag)
        self.poly([(372, 556), (365, 566), (373, 563), (380, 568)], "white", tag)
        self.text(138, 522, self.t(f"promo{n}_t"), 18, "bold", "white", "nw", title=True, tags=tag, width=215)
        self.text(138, 574, self.t(f"promo{n}_s"), 12, fill="#FFE9D6", tags=tag, width=215)
        for i in range(3):
            self.circle(140 + i * 14, 590, 3.5 if i == self.promo else 2.5, fill=GOLD if i == self.promo else "#FFFFFF", tags=tag)

    def p_planned(self):
        sv, km, d = self.svc, self.km, self.dest
        self.card(454, 566)
        self.text(136, 480, f"{self.t('pl_thamel')}  →  {self.t(d.name_key)}", 15, "bold", width=250)
        self.box(396, 468, 462, 492, 12, fill="#F3E8D6")
        self.text(429, 480, self.t(self.pay), 12, "bold", INK, "center")
        self.line([(136, 502), (460, 502)], BORDER, 1)
        for cx, val, cap in ((190, self.t("km").format(v=f"{km:.1f}"), "dist"),
                             (298, self.t("mins").format(v=sv.minutes(km)), "time"),
                             (406, self.t("rs").format(v=self.price()), "fare")):
            self.text(cx, 527, val, 18, "bold", CRIMSON if cap == "fare" else INK, "center", title=True)
            self.text(cx, 549, self.t("promo_on").format(code=self.code) if cap == "fare" and self.code else self.t(cap), 12, fill=MUTED, anchor="center")
        label = self.t("book").format(svc=self.t("svc_" + sv.key), fare=self.price())
        self.pill(116, 584, 480, 642, label, "book", self.book)
        for cx, ic, key in ((176, "check", "t_verified"), (298, "share", "t_share"), (420, "", "t_support")):
            self.circle(cx, 692, 19, fill="#F3E8D6")
            if ic:
                self.icon(ic, cx, 692, DEEP_BLUE, "#F3E8D6")
            else:
                self.text(cx, 693, "24/7", 10, "bold", DEEP_BLUE, "center")
            self.text(cx, 726, self.t(key), 12, "bold", MUTED, "center", width=112)

    def p_search(self):
        self.card(454, 640)
        cx, cy = 298, 530
        self.circle(cx, cy, 40, fill="#FFE9ED")
        self.spin = self.create_arc(*self.X(cx - 40, cy - 40, cx + 40, cy + 40), start=0, extent=110, style="arc",
                                    outline=CRIMSON, width=px(6), tags=self.tg(()))
        self.icon(self.svc.key, cx, cy, CRIMSON, "#FFE9ED")
        self.text(cx, 594, self.t("finding").format(svc=self.t("svc_" + self.svc.key)), 18, "bold", INK, "center", title=True)
        self.text(cx, 620, self.t("finding_sub"), 13, fill=MUTED, anchor="center")
        self.pill(116, 662, 480, 714, self.t("cancel"), "cancel", self.cancel, primary=False, size=16)
        self.text(298, 744, self.t("demo_driver"), 13, "bold", CRIMSON, "center", tags="demo")
        self.hit("demo", self.demo_driver)

    def driver_row(self, y):
        d = self.driver
        self.circle(156, y, 28, fill=GOLD)
        self.text(156, y + 1, d.name[:1], 24, "bold", INK, "center", title=True)
        self.text(196, y - 11, d.name, 17, "bold", title=True)
        self.text(196, y + 12, f"★ {d.rating}  ·  {self.t('trips').format(n=f'{d.trips:,}')}", 13, fill=MUTED)
        self.box(372, y - 16, 464, y + 6, 11, fill="#FFF3C4", outline=GOLD, width=1)
        self.text(418, y - 5, d.plate, 11, "bold", INK, "center")
        self.text(464, y + 18, self.t("pin").format(pin=self.ride_pin), 12, "bold", CRIMSON, "e")

    def p_driver(self):
        arrived = self.phase == "arrived"
        self.card(454, 706 if arrived else 700)
        self.driver_row(504)
        self.line([(136, 548), (460, 548)], BORDER, 1)
        f = 1 if arrived else min(1, (time.time() - self.t0) / self.APPROACH_SECS)
        left = max(1, math.ceil(self.svc.eta * (1 - f)))
        self.eta_t = self.text(136, 578, self.t("arrived") if arrived else self.t("coming_in").format(n=left), 20, "bold",
                               CRIMSON if arrived else INK, title=True)
        self.progress(598, f)
        if arrived:
            self.pill(136, 628, 460, 678, self.t("start_trip"), "start", self.start_trip)
        else:
            self.pill(136, 624, 252, 668, self.t("call"), "call", lambda: self.toast(self.t("soon")), primary=False, size=15)
            self.pill(262, 624, 378, 668, self.t("message"), "msg", lambda: self.toast(self.t("soon")), primary=False, size=15)
            self.text(460, 646, self.t("cancel"), 14, "bold", CRIMSON, "e", tags="cancel")
            self.hit("cancel", self.cancel)

    def p_trip(self):
        self.card(454, 664)
        self.text(136, 486, self.t("on_way").format(place=self.t(self.dest.name_key)), 17, "bold", title=True, width=330)
        f = min(1, (time.time() - self.t0) / self.TRIP_SECS)
        left = max(1, math.ceil(self.svc.minutes(self.km) * (1 - f)))
        self.eta_t = self.text(136, 526, self.t("left").format(n=left), 20, "bold", CRIMSON, title=True)
        self.progress(548, f)
        self.line([(136, 580), (460, 580)], BORDER, 1)
        d = self.driver
        self.circle(156, 614, 20, fill=GOLD)
        self.text(156, 615, d.name[:1], 17, "bold", INK, "center", title=True)
        self.text(188, 605, d.name, 15, "bold")
        self.text(188, 625, f"{d.plate}  ·  ★ {d.rating}", 12, fill=MUTED)
        self.pill(352, 598, 460, 636, self.t("share_trip"), "share", lambda: self.toast(self.t("soon")), primary=False, size=13)

    def p_done(self):
        self.card(454, 744)
        self.circle(298, 510, 34, fill=GOLD)
        self.icon("check", 298, 511, CRIMSON_DARK, GOLD)
        self.text(298, 568, self.t("you_arrived"), 22, "bold", INK, "center", title=True)
        self.text(298, 594, self.t("paid_wallet" if self.pay == "wallet" else "paid").format(fare=self.last_fare), 15, fill=MUTED, anchor="center")
        self.text(298, 630, self.t("rate"), 13, fill=MUTED, anchor="center")
        for i in range(5):
            tag = f"star{i}"
            self.text(222 + i * 38, 664, "★", 30, "bold", GOLD if i < self.stars else "#DDD3BF", "center", tags=tag)
            self.hit(tag, lambda i=i: self.rate(i + 1))
        self.pill(136, 688, 460, 734, self.t("done"), "done", self.reset)

    # ------------------------------------------------------------- actions
    def locked(self):
        return self.state not in ("idle", "planned")

    def pick(self, sv):
        if not self.locked():
            self.svc = sv
            self.render()

    def rebook(self, svc_key, a, b):
        if self.locked():
            return self.go_tab("home")
        self.svc, self.pickup = next(s for s in SERVICES if s.key == svc_key), PLACES[a]
        self.tab, self.picker = "home", None
        self.choose(PLACES[b])

    def choose(self, place):
        if self.locked() or place is self.pickup:
            return
        self.dest, self.state, self.sugg_on = place, "planned", False
        self.set_entry(self.t(place.name_key))
        self.focus_set()
        self.render()

    def clear_dest(self):
        self.dest, self.state, self.sugg_on = None, "idle", False
        self.set_placeholder()
        self.render()

    def book(self):
        if self.pay == "wallet" and self.balance < self.price():
            return self.toast(self.t("low_bal"))
        self.ride = self.app.dispatch.add(rider=self.fullname, customer=self.acc, pk=self.pickup, dp=self.dest,
                                          fare=self.price(), km=self.km)
        self.state = "search"
        self.render()

    def demo_driver(self):
        if self.state == "search" and not self.job:
            self.job = self.after(int(self.SEARCH_SECS * 1000), self.found)

    def found(self):                                       # a demo driver takes the ride
        self.job = None
        if self.state != "search":
            return
        self.driver = random.choice(DRIVERS)
        self.ride.status, self.ride.dname = "accepted", self.driver.name
        self.begin_pickup()

    def begin_pickup(self, render=True):
        sx, sy = self.pickup.x + 190, self.pickup.y + 170
        self.ride_pin = self.ride.pin
        self.approach = curve([(sx, sy), (sx, self.pickup.y), (self.pickup.x, self.pickup.y)], 10)
        self.state, self.phase, self.t0 = "driver", "coming", time.time()
        if render:
            self.render()

    def cancel(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        if self.ride:
            self.ride.status, self.ride = "cancelled", None
        self.state = "planned"
        self.render()

    def arrive(self):
        self.phase = "arrived"
        self.ride.status = "arrived"
        self.render()

    def start_trip(self, render=True):
        self.state, self.t0 = "trip", time.time()
        self.ride.status = "trip"
        if render:
            self.render()

    def finish(self, render=True):
        self.ride.status = "done"
        fare = self.last_fare = self.price()
        if self.pay == "wallet":
            self.balance -= fare
            self.txns.insert(0, ("txn_ride", self.dest.key, -fare, "d_today"))
        self.history.insert(0, (self.pickup.key, self.dest.key, self.svc.key, fare, "d_today"))
        self.state, self.stars = "done", 0
        if render:
            self.render()

    def rate(self, n):
        self.stars = n
        self.render()

    def reset(self, render=True):
        self.dest, self.state, self.sugg_on, self.stars, self.code, self.ride = None, "idle", False, 0, "", None
        self.entry.config(state="normal")
        self.set_placeholder()
        if render:
            self.render()

    # ------------------------------------------------------------- navigation, location picker, money
    def go_tab(self, key):
        self.tab, self.picker, self.sugg_on = key, None, False
        self.render()

    def open_picker(self, mode):
        if mode == "pickup" and self.locked():
            return self.toast(self.t("locked_pick"))
        self.picker, self.sugg_on = mode, False
        self.render()

    def close_picker(self):
        self.picker = None
        self.render()

    def set_place(self, key):
        mode, self.picker = self.picker, None
        if mode == "pickup":
            self.pickup, self.tab = PLACES[key], "home"
            if self.dest is self.pickup:                      # can't drop off where you start
                self.dest, self.state = None, "idle"
                self.set_placeholder()
        else:
            self.saved[mode] = key
        self.toast(self.t("pickup_set" if mode == "pickup" else "saved_ok"))

    def price(self, sv=None):
        fare = (sv or self.svc).fare(self.km)
        return fare - min(150, fare // 2) if self.code == "YATRA50" and self.dest else fare

    def copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.toast(self.t("copied"))

    def add_money(self):
        self.balance += self.topup
        self.txns.insert(0, ("txn_topup", "", self.topup, "d_today"))
        self.toast(self.t("topped"))

    def set_pay(self, k):
        self.pay = k
        self.render()

    def set_topup(self, v):
        self.topup = v
        self.render()

    def apply_code(self):
        self.code = "" if self.code else PROMO_CODES[0]
        self.render()

    # ------------------------------------------------------------- full-width pages
    def draw_picker(self):
        mode = self.picker
        self.page(self.t("pick_" + mode))
        self.box(1090, 52, 1228, 96, 22, fill="white", outline=BORDER, width=1, tags="pback")
        self.text(1159, 74, "←  " + self.t("back"), 14, "bold", INK, "center", tags="pback")
        self.hit("pback", self.close_picker)
        y0 = 130
        if mode == "pickup":
            on = self.pickup is PICKUP
            self.box(140, 130, 1228, 190, 18, fill="#FFE9ED" if on else "white", outline=CRIMSON if on else BORDER,
                     width=2 if on else 1, tags="usecur")
            self.circle(176, 160, 14, fill=DEEP_BLUE, tags="usecur")
            self.circle(176, 160, 5, fill="white", tags="usecur")
            self.text(206, 160, self.t("use_current"), 16, "bold", CRIMSON if on else INK, tags="usecur")
            self.hit("usecur", lambda: self.set_place("thamel"))
            y0 = 220
        cur = self.pickup.key if mode == "pickup" else self.saved[mode]
        for i, p in enumerate(PLACES.values()):
            x, y, tag, on = 140 + i % 3 * 372, y0 + i // 3 * 100, "pp_" + p.key, p.key == cur
            bg = "#FFE9ED" if on else "white"
            self.box(x, y, x + 344, y + 84, 20, fill=bg, outline=CRIMSON if on else BORDER, width=2 if on else 1,
                     tags=tag, shadow=0 if on else 3)
            self.icon("pin", x + 36, y + 43, CRIMSON, bg, tag)
            self.text(x + 66, y + 42, self.t(p.name_key), 17, "bold", CRIMSON if on else INK, tags=tag)
            self.hit(tag, lambda k=p.key: self.set_place(k))

    # ------------------------------------------------------------- bookings for later (saved in the text files)
    def bk_reset(self):
        self.bk_pick = self.bk_drop = self.bk_edit = None
        self.bk_err = ""
        for e, v in ((self.dentry, (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")), (self.tentry, "09:00")):
            e.delete(0, "end")
            e.insert(0, v)

    def bk_choose(self, which, key):
        if which == "p":
            self.bk_pick = key
        else:
            self.bk_drop = key
        self.bk_err = ""
        self.render()

    def bk_fail(self, key):
        self.bk_err = key
        self.render()

    def bk_submit(self):
        if not self.active or self.tab != "bookings":
            return
        c, date, tm = self.app.core, self.dentry.get().strip(), self.tentry.get().strip()
        if not (self.bk_pick and self.bk_drop) or self.bk_pick == self.bk_drop:
            return self.bk_fail("bk_e_place")
        try:
            when = tc.parse_when(date, tm)
        except tc.TaxiError:
            return self.bk_fail("bk_e_fmt")
        if when <= datetime.now():
            return self.bk_fail("bk_e_past")
        a, b = T["pl_" + self.bk_pick][0], T["pl_" + self.bk_drop][0]
        date, tm = when.strftime("%Y-%m-%d"), when.strftime("%H:%M")
        if self.bk_edit:
            had = c.driver_of(self.bk_edit)
            c.update_booking(self.bk_edit, self.acc.ident, a, b, date, tm)
            note = "bk_dropped" if had and not c.driver_of(self.bk_edit) else "bk_saved"
        else:
            c.book(self.acc.ident, a, b, date, tm)
            note = "bk_done"
        self.bk_reset()
        self.toast(self.t(note))

    def bk_edit_start(self, b):
        self.bk_edit, self.bk_err = b.id, ""
        self.bk_pick = next((k for k in PLACES if T["pl_" + k][0] == b.pickup), None)
        self.bk_drop = next((k for k in PLACES if T["pl_" + k][0] == b.dropoff), None)
        for e, v in ((self.dentry, b.date), (self.tentry, b.time)):
            e.delete(0, "end")
            e.insert(0, v)
        self.render()

    def bk_cancel(self, b):
        self.app.core.cancel(b.id, self.acc.ident)
        if self.bk_edit == b.id:
            self.bk_reset()
        self.toast(self.t("bk_cancelled"))

    def page_bookings(self):
        c = self.app.core
        mine = c.customer_bookings(self.acc.ident)
        self.page(self.t("bk_title"), self.t("bk_sub"))
        self.box(140, 130, 660, 744, 26, fill="white", outline=BORDER, width=1, shadow=3)
        for row, (label, which, sel) in enumerate((("bk_pickup", "p", self.bk_pick), ("bk_drop", "d", self.bk_drop))):
            y0 = 160 + row * 156
            self.text(164, y0, self.t(label), 14, "bold")
            for i, k in enumerate(PLACES):
                x, y, tag, on = 164 + i % 3 * 156, y0 + 20 + i // 3 * 40, f"bk{which}_{k}", k == sel
                self.box(x, y, x + 148, y + 34, 17, fill=CRIMSON if on else "#F7EFE0", tags=tag)
                self.text(x + 74, y + 17, self.t("pl_" + k), 12, "bold", "white" if on else INK, "center", tags=tag)
                self.hit(tag, lambda k=k, w=which: self.bk_choose(w, k))
        self.text(164, 478, self.t("bk_date"), 14, "bold")
        self.text(404, 478, self.t("bk_time"), 14, "bold")
        for x in (164, 404):
            self.box(x, 494, x + 220, 534, 14, fill="white", outline=BORDER, width=2)
        if self.bk_err:
            self.text(164, 558, self.t(self.bk_err), 13, "bold", CRIMSON)
        self.pill(164, 580, 624, 636, self.t("bk_save" if self.bk_edit else "bk_book"), "bkgo", self.bk_submit, size=17)
        if self.bk_edit:
            self.text(164, 668, self.t("bk_editing").format(id=self.bk_edit), 13, fill=MUTED)
            self.text(624, 668, self.t("bk_stop"), 13, "bold", CRIMSON, "e", tags="bkstop")
            self.hit("bkstop", lambda: (self.bk_reset(), self.render()))
        self.text(700, 150, self.t("bk_mine"), 18, "bold", title=True)
        if not mine:
            self.box(700, 176, 1228, 276, 20, fill="white", outline=BORDER, width=1)
            self.text(964, 226, self.t("bk_none"), 15, fill=MUTED, anchor="center")
        for i, b in enumerate(mine[:5]):
            y, drv = 176 + i * 112, c.driver_of(b.id)
            self.box(700, y, 1228, y + 100, 20, fill="white", outline=BORDER, width=1, shadow=2)
            self.text(724, y + 26, b.id, 14, "bold", CRIMSON)
            self.text(724, y + 52, f"{self.place_label(b.pickup)}  →  {self.place_label(b.dropoff)}", 15, "bold")
            self.text(724, y + 78, f"{b.date}   {b.time}", 13, fill=MUTED)
            label, fg, bg = ((self.t("bk_st_cancelled"), "#6B6B7B", "#ECE6D8") if b.status == "cancelled" else
                             (self.t("bk_st_driver").format(name=drv.name), GREEN, "#E3F4E5") if drv else
                             (self.t("bk_st_wait"), "#B86E00", "#FFF3C4"))
            self.chip(1208 - (len(label) * 8 + 30), y + 12, 1208, y + 40, label, fg, bg)
            if b.status == "booked":
                self.pill(1034, y + 54, 1118, y + 88, self.t("bk_edit"), f"bke{i}", lambda b=b: self.bk_edit_start(b), primary=False, size=13)
                self.pill(1126, y + 54, 1208, y + 88, self.t("cancel"), f"bkc{i}", lambda b=b: self.bk_cancel(b), primary=False, size=13)
        if len(mine) > 5:
            self.text(964, 750, self.t("bk_more").format(n=len(mine) - 5), 13, fill=MUTED, anchor="center")

    def page_rides(self):
        total = sum(r[3] for r in self.history)
        self.page(self.t("rides_title"), self.t("rides_sub").format(n=len(self.history), v=f"{total:,}"))
        y = 140
        if self.state in ("search", "driver", "trip"):
            self.box(140, 136, 1228, 196, 18, fill=DEEP_BLUE, tags="live")
            self.text(170, 166, self.t("ride_live"), 17, "bold", "white", title=True, tags="live")
            self.pill(1070, 146, 1208, 186, self.t("view"), "liveview", lambda: self.go_tab("home"), size=15)
            y = 218
        for i, (a, b, sv, fare, day) in enumerate(self.history[:8]):
            x, cy, tag = 140 + i % 2 * 556, y + i // 2 * 118, f"ride{i}"
            self.box(x, cy, x + 532, cy + 100, 20, fill="white", outline=BORDER, width=1, tags=tag, shadow=3)
            self.circle(x + 46, cy + 50, 30, fill="#F3E8D6", tags=tag)
            self.icon(sv, x + 46, cy + 50, INK, "#F3E8D6", tag)
            self.text(x + 94, cy + 34, f"{self.t('pl_' + a)}  →  {self.t('pl_' + b)}", 16, "bold", tags=tag)
            self.text(x + 94, cy + 64, f"{self.t(day)}  ·  {self.t('svc_' + sv)}", 13, fill=MUTED, tags=tag)
            self.text(x + 508, cy + 34, self.t("rs").format(v=fare), 16, "bold", INK, "e", tags=tag)
            self.text(x + 508, cy + 66, self.t("again"), 13, "bold", CRIMSON, "e", tags=tag)
            self.hit(tag, lambda sv=sv, a=a, b=b: self.rebook(sv, a, b))

    def page_wallet(self):
        self.page(self.t("wallet_title"))
        self.box(140, 130, 640, 330, 26, fill=CRIMSON)
        self.poly([(400, 330), (480, 240), (520, 284), (580, 216), (612, 330)], CRIMSON_DARK)
        self.text(172, 168, self.t("balance"), 14, "bold", "#FFD7DE")
        self.text(172, 226, self.t("rs").format(v=f"{self.balance:,}"), 46, "bold", "white", title=True)
        self.text(172, 292, "+977 " + self.phone, 14, fill="#FFD7DE")
        self.text(140, 366, self.t("activity"), 16, "bold")
        for i, (key, place, amt, day) in enumerate(self.txns[:4]):
            cy, plus = 418 + i * 66, amt > 0
            self.box(140, cy - 29, 640, cy + 29, 16, fill="white", outline=BORDER, width=1)
            self.circle(174, cy, 17, fill="#E3F4E5" if plus else "#F3E8D6")
            self.text(174, cy, "+" if plus else "−", 19, "bold", "#2E8B57" if plus else MUTED, "center")
            label = self.t(key).format(place=self.t("pl_" + place)) if place else self.t(key)
            self.text(206, cy - 9, label, 15, "bold")
            self.text(206, cy + 12, self.t(day), 12, fill=MUTED)
            self.text(620, cy, ("+" if plus else "−") + self.t("rs").format(v=f"{abs(amt):,}"), 15, "bold",
                      "#2E8B57" if plus else INK, "e")
        self.text(680, 146, self.t("pay_with"), 16, "bold")
        for i, (k, sub) in enumerate((("cash", "pay_cash_sub"), ("wallet", "pay_wallet_sub"))):
            y, on, tag = 170 + i * 94, self.pay == k, "pay_" + k
            self.box(680, y, 1228, y + 80, 20, fill="#FFE9ED" if on else "white", outline=CRIMSON if on else BORDER,
                     width=2 if on else 1, tags=tag)
            self.circle(722, y + 40, 13, outline=CRIMSON if on else "#C9C2B2", width=2, tags=tag)
            if on:
                self.circle(722, y + 40, 6, fill=CRIMSON, tags=tag)
            self.text(756, y + 30, self.t(k), 17, "bold", tags=tag)
            self.text(756, y + 54, self.t(sub), 13, fill=MUTED, tags=tag)
            self.hit(tag, lambda k=k: self.set_pay(k))
        self.text(680, 392, self.t("top_up"), 16, "bold")
        for i, v in enumerate((200, 500, 1000)):
            x, on, tag = 680 + i * 190, v == self.topup, f"top{v}"
            self.box(x, 418, x + 168, 470, 26, fill="#FFE9ED" if on else "white", outline=CRIMSON if on else BORDER,
                     width=2 if on else 1, tags=tag)
            self.text(x + 84, 444, self.t("rs").format(v=f"{v:,}"), 16, "bold", CRIMSON if on else INK, "center", tags=tag)
            self.hit(tag, lambda v=v: self.set_topup(v))
        self.pill(680, 498, 1228, 556, self.t("add_money").format(v=f"{self.topup:,}"), "addmoney", self.add_money)

    def page_offers(self):
        self.page(self.t("offers_title"))
        for i, (a, b) in enumerate(PROMOS):
            x, tag, code = 140 + i * 370, f"offer{i}", PROMO_CODES[i]
            self.box(x, 130, x + 346, 400, 26, fill=a, tags=tag)
            self.poly([(x + 170, 398), (x + 222, 334), (x + 248, 362), (x + 288, 312), (x + 320, 398)], b, tag)
            self.text(x + 28, 162, self.t(f"promo{i + 1}_t"), 21, "bold", "white", "nw", title=True, tags=tag, width=290)
            self.text(x + 28, 236, self.t(f"promo{i + 1}_s"), 13, fill="#FFE9D6", anchor="nw", tags=tag, width=290)
            self.box(x + 28, 330, x + 160, 372, 21, fill="white", tags=tag)
            self.text(x + 94, 351, code, 14, "bold", a, "center", tags=tag)
            on = i == 0 and bool(self.code)
            label, cmd = (self.t("applied" if on else "apply"), self.apply_code) if i == 0 else \
                (self.t("copy_code"), lambda c=code: self.copy(c))
            self.pill(x + 174, 330, x + 322, 372, label, f"offbtn{i}", cmd, primary=False, size=14)
        self.box(140, 440, 1228, 580, 26, fill=NAVY, tags="invite")
        self.circle(206, 510, 38, fill=GOLD, tags="invite")
        self.icon("share", 206, 510, INK, GOLD, "invite")
        self.text(270, 490, self.t("invite_t"), 22, "bold", "white", title=True, tags="invite")
        self.text(270, 526, self.t("invite_s"), 14, fill=self.SOFT, tags="invite")
        self.pill(930, 482, 1196, 538, self.t("copy_link"), "invitebtn",
                  lambda: self.copy("yatramandu.app/invite/" + self.user.upper()), size=15)

    def page_profile(self):
        self.page(self.t("profile_title"))
        self.box(140, 130, 560, 500, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.circle(350, 224, 54, fill=CRIMSON)
        self.text(350, 226, self.user[:1].upper(), 50, "bold", "white", "center", title=True)
        self.text(350, 310, self.fullname, 22, "bold", INK, "center", title=True)
        self.text(350, 342, "+977 " + self.phone, 15, fill=MUTED, anchor="center")
        self.line([(180, 386), (520, 386)], BORDER, 1)
        for cx, val, cap in ((265, str(len(self.history)), "nav_rides"), (435, "★ 4.9", "rating")):
            self.text(cx, 430, val, 24, "bold", CRIMSON, "center", title=True)
            self.text(cx, 462, self.t(cap), 13, fill=MUTED, anchor="center")
        self.box(600, 130, 1228, 322, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(630, 164, self.t("saved_places"), 16, "bold")
        for i, k in enumerate(("home", "work")):
            cy, tag = 226 + i * 60, "sv_" + k
            self.circle(648, cy, 19, fill="#F3E8D6", tags=tag)
            self.icon("pin", 648, cy + 1, CRIMSON, "#F3E8D6", tag)
            self.text(684, cy - 10, self.t("saved_" + k), 15, "bold", tags=tag)
            self.text(684, cy + 12, self.t(PLACES[self.saved[k]].name_key), 13, fill=MUTED, tags=tag)
            self.text(1198, cy, self.t("change"), 14, "bold", CRIMSON, "e", tags=tag)
            self.hit(tag, lambda k=k: self.open_picker(k))
        self.box(600, 342, 1228, 454, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(630, 376, self.t("language"), 16, "bold")
        for i, (code, label) in enumerate((("en", "English"), ("ne", "नेपाली"))):
            x, on, tag = 630 + i * 190, (code == "ne") == NE, "lang_" + code
            self.box(x, 398, x + 170, 436, 19, fill=CRIMSON if on else "white", outline=CRIMSON if on else BORDER,
                     width=1, tags=tag)
            self.text(x + 85, 417, label, 15, "bold", "white" if on else INK, "center", tags=tag)
            self.hit(tag, lambda c=code: self.app.set_lang(c))
        self.pill(600, 478, 1228, 534, self.t("nav_logout"), "logoutbtn", self.app.logout, primary=False, size=16)
        self.box(140, 570, 1228, 660, 26, fill=NAVY, tags="joinb")
        self.circle(198, 615, 28, fill=GOLD, tags="joinb")
        self.icon("taxi", 198, 615, INK, GOLD, "joinb")
        self.text(248, 602, self.t("drive_banner_t"), 20, "bold", "white", title=True, tags="joinb")
        self.text(248, 632, self.t("drive_banner_s"), 14, fill=self.SOFT, tags="joinb")
        self.hit("joinb", lambda: self.app.show_join(True))
        self.pill(1030, 588, 1208, 642, self.t("join_now"), "joinnow", lambda: self.app.show_join(True), size=15)

    # ------------------------------------------------------------- drop-off entry + suggestions
    def set_placeholder(self):
        self.ph = True
        self.entry.config(state="normal", fg=MUTED)
        self.entry.delete(0, "end")
        self.entry.insert(0, self.t("where_to"))

    def set_entry(self, text):
        self.ph = False
        self.entry.config(state="normal", fg=INK)
        self.entry.delete(0, "end")
        self.entry.insert(0, text)

    def query(self):
        return "" if self.ph else self.entry.get().strip()

    def matches(self):
        q = self.query().lower()
        return [p for p in PLACES.values()
                if p is not self.pickup and (not q or q in T[p.name_key][0].lower() or q in T[p.name_key][1])][:5]

    def on_focus_in(self, e):
        if self.ph:
            self.entry.delete(0, "end")
            self.entry.config(fg=INK)
            self.ph = False
        self.sugg_on = True
        self.suggest()

    def on_focus_out(self, e):
        if not self.entry.get().strip() and self.dest is None:
            self.set_placeholder()

    def on_type(self, e):
        if e.keysym in ("Return", "Escape", "Tab", "Up", "Down", "Left", "Right", "Shift_L", "Shift_R"):
            return
        self.sugg_on = True
        if self.dest and self.entry.get().strip() != self.t(self.dest.name_key):
            self.dest, self.state = None, "idle"                 # editing the drop-off cancels the plan
            self.render()
        self.suggest()

    def on_return(self, e):
        found = self.matches()
        if found and self.state in ("idle", "planned"):
            self.choose(found[0])
        return "break"

    def on_click(self, e):
        r = self.sugg_rect
        if self.sugg_on and not (r and r[0] <= e.x <= r[2] and r[1] <= e.y <= r[3]):
            self.close_suggestions()

    def close_suggestions(self):
        self.sugg_on = False
        self.suggest()

    def suggest(self):
        self.delete("sugg")
        self.sugg_rect = None
        ps = self.matches() if self.sugg_on and not self.locked() else []
        if not ps:
            return
        y0, h = 292, 46 * len(ps) + 14
        self.sugg_rect = tuple(v * S for v in (116, y0, 480, y0 + h))
        self.box(116, y0, 480, y0 + h, 20, outline=BORDER, width=1, shadow=4, tags="sugg")
        for i, p in enumerate(ps):
            cy, tag = y0 + 30 + i * 46, ("sugg", "sugg_" + p.key)
            self.box(122, cy - 21, 474, cy + 21, 14, fill="white", tags=tag)
            self.icon("pin", 146, cy + 1, CRIMSON, "white", tag)
            self.text(170, cy, self.t(p.name_key), 15, "bold", INK, tags=tag)
            self.text(462, cy, self.t("km").format(v=f"{km_between(self.pickup, p):.1f}"), 12, fill=MUTED, anchor="e", tags=tag)
            self.hit("sugg_" + p.key, lambda p=p: self.choose(p))

    # ------------------------------------------------------------- animation
    def tick(self):
        if self.active:
            now = time.time()
            dt, self.last = min(.2, now - self.last), now
            for car, (body, dot) in zip(self.cars, self.car_ids):
                x, y = car.pos(dt)
                self.coords(body, *self.X(x - 6, y - 6, x + 6, y + 6))
                self.coords(dot, *self.X(x - 2, y - 2, x + 2, y + 2))
            for i, ring in enumerate(self.rings):
                ph = (now * .8 + i * .5) % 1
                r = 12 + 30 * ph
                self.coords(ring, *self.X(self.pickup.x - r, self.pickup.y - r, self.pickup.x + r, self.pickup.y + r))
                self.itemconfig(ring, outline=mix(DEEP_BLUE, self.MAPBG, ph))
            if self.flow:
                self.itemconfig(self.flow, dashoffset=int(now * 40 % 16 * S))
            if self.state == "search" and self.spin:
                self.itemconfig(self.spin, start=now * 280 % 360)
            elif self.state == "driver" and self.phase == "coming":
                self.advance(now, self.APPROACH_SECS, self.approach, self.svc.eta, "coming_in", self.arrive)
            elif self.state == "trip":
                self.advance(now, self.TRIP_SECS, self.route, self.svc.minutes(self.km), "left", self.finish)
            elif self.state == "idle" and self.tab == "home" and not self.picker and not self.sugg_on and now - self.promo_at > 4:
                self.promo, self.promo_at = (self.promo + 1) % 3, now
                self.draw_promo()
        self.after(40, self.tick)

    def advance(self, now, secs, path, minutes, key, done):
        f = (now - self.t0) / secs
        x, y = along(path, f)
        self.move("drv", (x - self.drv_xy[0]) * S, (y - self.drv_xy[1]) * S)
        self.drv_xy = (x, y)
        if self.bar:
            item, x1, y1, x2 = self.bar
            self.coords(item, *rr_pts(*self.X(x1, y1, x1 + (x2 - x1) * min(1, max(f, .02)), y1 + 8), px(4)))
        if self.eta_t:
            self.itemconfig(self.eta_t, text=self.t(key).format(n=max(1, math.ceil(minutes * (1 - f)))))
        if f >= 1:
            done()


# ================================================================ driver sign-up
class DriverJoin(Kit):
    """'Drive with Yatra Mandu': four-step partner application (vehicle, details, documents, review) + status page."""
    VEHICLES = (("taxi", "earn_taxi"),)
    DOCS = (("licence", "idcard"), ("bluebook", "taxi"), ("id", "doc"), ("photo", "camera"))
    CITIES = ("c_ktm", "c_ltp", "c_bkt")
    STEPS = ("st_vehicle", "st_details", "st_docs", "st_review")
    PERKS = (("nav_wallet", "perk1"), ("nav_rides", "perk2"), ("shield", "perk3"))
    FIELDS = (("name", 296, 520, 640), ("phone", 392, 592, 570), ("plate", 488, 520, 640))   # key, box top, entry x, width

    def __init__(self, parent, app):
        super().__init__(parent, width=px(BASE_W), height=px(BASE_H), highlightthickness=0, bg=CREAM)
        self.app, self.active, self.from_home, self.pulse, self.pulse_xy, self.ent = app, False, False, None, (0, 0), {}
        for key, top, x, w in self.FIELDS:
            e = tk.Entry(self, bd=0, relief="flat", highlightthickness=0, bg="white", fg=INK,
                         insertbackground=CRIMSON, font=fnt(17))
            self.create_window(*self.X(x, top + 28), window=e, anchor="w", width=px(w), height=px(34), tags="ent_" + key)
            e.bind("<Return>", lambda ev: self.next())
            e.bind("<KeyRelease>", lambda ev: self.clear_err())
            self.ent[key] = e
        self.reset()
        self.tick()

    # ------------------------------------------------------------- lifecycle
    def reset(self):
        self.step, self.vehicle, self.city, self.docs, self.agree, self.err, self.acc = 0, "taxi", None, {}, False, "", None
        for e in self.ent.values():
            e.delete(0, "end")

    def show(self, from_home=False):
        self.from_home, self.active = from_home, True
        if self.acc:                                      # a finished application starts fresh next time
            self.reset()
        self.place(x=0, y=0)
        self.render()
        if self.step == 1:
            self.ent["name"].focus_set()

    def show_sent(self, acc):
        self.reset()
        self.acc, self.step, self.active = acc, 4, True
        self.place(x=0, y=0)
        self.render()

    def hide(self):
        self.active = False
        self.place_forget()
        if self.toast_job:
            self.after_cancel(self.toast_job)
        self.toast_job, self.toast_text = None, ""

    def retext(self):
        if self.active:
            self.render()

    def val(self, key):
        return self.ent[key].get().strip()

    # ------------------------------------------------------------- rendering
    def render(self):
        self.delete("ui")
        self.config(cursor="")
        self.pulse = None
        for key in self.ent:
            self.itemconfig("ent_" + key, state="normal" if self.step == 1 else "hidden")
        self.draw_side()
        self.draw_top()
        (self.s_vehicle, self.s_details, self.s_docs, self.s_review, self.s_sent)[self.step]()
        self.draw_toast(850)

    def draw_side(self):
        tint = lambda f: mix(NAVY, "#FFFFFF", f)
        self.rect(0, 0, 420, 800, NAVY)
        self.circle(64, 60, 24, fill=GOLD)
        self.poly([(50, 71), (59, 51), (64, 59), (70, 48), (79, 71)], INK)
        self.text(100, 60, self.t("brand"), 20, "bold", "white", title=True)
        self.text(48, 150, self.t("join_title"), 34, "bold", "white", "nw", title=True, width=330)
        self.text(48, 292, self.t("join_sub"), 15, fill=self.SOFT, anchor="nw", width=320)
        for i, (ic, key) in enumerate(self.PERKS):
            cy = 420 + i * 82
            self.circle(72, cy, 26, fill=tint(.12))
            self.icon(ic, 72, cy, "white", tint(.12))
            self.text(116, cy - 11, self.t(key + "_t"), 16, "bold", "white")
            self.text(116, cy + 12, self.t(key + "_s"), 13, fill=self.SOFT)
        self.poly([(0, 800), (0, 745), (80, 690), (140, 730), (230, 670), (330, 740), (420, 700), (420, 800)], tint(.07))
        self.poly([(0, 800), (0, 775), (110, 735), (200, 770), (290, 725), (420, 780), (420, 800)], tint(.13))
        for x in range(0, 420, 16):
            self.poly([(x, 800), (x + 8, 790), (x + 16, 800)], GOLD if x // 16 % 2 == 0 else CRIMSON)

    def draw_top(self):
        self.box(460, 32, 590, 72, 20, fill="white", outline=BORDER, width=1, tags="jclose")
        self.text(525, 52, "×  " + self.t("j_close"), 14, "bold", INK, "center", tags="jclose")
        self.hit("jclose", self.app.close_join)
        if self.step > 3:
            return
        for i, key in enumerate(self.STEPS):
            x, done, cur = 530 + i * 206, i < self.step, i == self.step
            if i:
                self.line([(x - 191, 112), (x - 15, 112)], CRIMSON if i <= self.step else BORDER, 3)
            self.circle(x, 112, 15, fill=CRIMSON if done else "white", outline=CRIMSON if done or cur else "#CFC6B2", width=2.5)
            if done:
                self.line([(x - 6, 112), (x - 2, 117), (x + 7, 106)], "white", 3)
            else:
                self.text(x, 112, str(i + 1), 13, "bold", CRIMSON if cur else MUTED, "center")
            self.text(x, 144, self.t(key), 13, "bold", INK if i <= self.step else MUTED, "center")

    def head(self, title, sub):
        self.text(500, 196, self.t(title), 28, "bold", INK, title=True)
        self.text(500, 232, self.t(sub), 15, fill=MUTED)

    def nav(self, primary):
        if self.err:
            self.text(500, 660, self.t(self.err), 14, "bold", CRIMSON)
        if self.step:
            self.pill(500, 684, 640, 738, self.t("back"), "jback", self.back, primary=False, size=16)
            self.pill(660, 684, 1180, 738, self.t(primary), "jnext", self.next)
        else:
            self.pill(500, 684, 1180, 738, self.t(primary), "jnext", self.next)

    def s_vehicle(self):
        self.head("j_vehicle_t", "j_vehicle_s")
        for i, (key, earn) in enumerate(self.VEHICLES):
            x, on, tag = 500, True, "veh_" + key
            bg = "#FFE9ED" if on else "white"
            self.box(x, 280, x + 680, 560, 24, fill=bg, outline=CRIMSON if on else BORDER, width=2.5 if on else 1,
                     tags=tag, shadow=0 if on else 3)
            self.circle(x + 340, 366, 46, fill="white" if on else "#F3E8D6", tags=tag)
            self.icon(key, x + 340, 366, CRIMSON if on else INK, "white" if on else "#F3E8D6", tag)
            self.text(x + 340, 444, self.t("svc_" + key), 20, "bold", CRIMSON if on else INK, "center", title=True, tags=tag)
            self.text(x + 340, 486, self.t(earn), 14, fill=MUTED, anchor="center", tags=tag, width=480)
            if on:
                self.circle(x + 654, 306, 14, fill=CRIMSON, tags=tag)
                self.line([(x + 647, 306), (x + 652, 311), (x + 661, 300)], "white", 3, tag)
            self.hit(tag, lambda k=key: self.set_vehicle(k))
        self.nav("j_next")

    def s_details(self):
        self.head("j_details_t", "j_details_s")
        for key, top, x, w in self.FIELDS:
            self.text(500, top - 20, self.t(key), 13, "bold", MUTED)
            self.box(500, top, 1180, top + 56, 16, fill="white", outline=BORDER, width=1.5)
        self.text(520, 420, "+977", 16, "bold", INK)
        self.line([(574, 404), (574, 436)], BORDER, 1)
        self.text(500, 566, self.t("j_city"), 13, "bold", MUTED)
        for i, key in enumerate(self.CITIES):
            x, on, tag = 500 + i * 172, key == self.city, "city_" + key
            self.box(x, 582, x + 160, 622, 20, fill=CRIMSON if on else "white", outline=CRIMSON if on else BORDER,
                     width=1.5, tags=tag)
            self.text(x + 80, 602, self.t(key), 14, "bold", "white" if on else INK, "center", tags=tag)
            self.hit(tag, lambda k=key: self.set_city(k))
        self.nav("j_next")

    def s_docs(self):
        self.head("j_docs_t", "j_docs_s")
        for i, (key, ic) in enumerate(self.DOCS):
            y, name, tag = 276 + i * 94, self.docs.get(key), "doc_" + key
            self.box(500, y, 1180, y + 80, 20, fill="white", outline="#2E8B57" if name else BORDER,
                     width=2 if name else 1, shadow=0 if name else 2)
            self.circle(544, y + 40, 25, fill="#E3F4E5" if name else "#F3E8D6")
            self.icon(ic, 544, y + 40, "#2E8B57" if name else INK, "#E3F4E5" if name else "#F3E8D6")
            self.text(588, y + 28, self.t("doc_" + key), 16, "bold")
            self.text(588, y + 54, ("✓  " + name[:34]) if name else self.t("doc_" + key + "_s"), 13,
                      fill="#2E8B57" if name else MUTED)
            self.pill(1036, y + 20, 1158, y + 60, self.t("replace" if name else "upload"), tag,
                      lambda k=key: self.upload(k), primary=not name, size=14)
        self.nav("j_next")

    def s_review(self):
        self.head("j_review_t", "j_review_s")
        rows = (("r_vehicle", self.t("svc_" + self.vehicle)), ("r_name", self.val("name")),
                ("r_phone", "+977 " + self.val("phone")), ("r_plate", self.val("plate")), ("r_city", self.t(self.city)),
                ("r_docs", self.t("r_docs_v").format(n=len(self.docs))))
        self.box(500, 270, 1180, 570, 24, fill="white", outline=BORDER, width=1, shadow=3)
        for i, (key, value) in enumerate(rows):
            cy = 306 + i * 46
            if i:
                self.line([(530, cy - 23), (1150, cy - 23)], BORDER, 1)
            self.text(530, cy, self.t(key), 14, fill=MUTED)
            self.text(1150, cy, value, 16, "bold", INK, "e")
        self.box(500, 592, 524, 616, 7, fill=CRIMSON if self.agree else "white", outline=CRIMSON, width=2, tags="agree")
        if self.agree:
            self.line([(506, 604), (511, 609), (519, 598)], "white", 3, "agree")
        self.text(540, 604, self.t("agree"), 14, tags="agree")
        self.hit("agree", self.toggle_agree)
        self.nav("j_submit")

    def s_sent(self):
        a, cx = self.acc, 850
        ok = a.status == "approved"
        self.circle(cx, 150, 62, outline=CRIMSON_SOFT, width=4)
        self.circle(cx, 150, 48, fill=GOLD)
        self.line([(cx - 20, 152), (cx - 6, 166), (cx + 22, 134)], CRIMSON_DARK, 8)
        self.text(cx, 250, self.t("sent_t") if not ok else self.t("ok_t"), 30, "bold", INK, "center", title=True)
        self.text(cx, 290, self.t("sent_s") if not ok else self.t("ok_s"), 15, fill=MUTED, anchor="center")
        self.box(cx - 100, 316, cx + 100, 350, 17, fill="#F3E8D6")
        self.text(cx, 333, self.t("app_id").format(id=a.appid), 13, "bold", INK, "center")
        self.box(560, 376, 1140, 590, 24, fill="white", outline=BORDER, width=1, shadow=3)
        states = ("done", "done" if ok else "active", "done" if ok else "todo")
        for i, state in enumerate(states):
            cy = 424 + i * 66
            if i:
                self.line([(612, cy - 50), (612, cy - 16)], CRIMSON if state != "todo" else BORDER, 3)
            self.circle(612, cy, 14, fill=CRIMSON if state == "done" else "white",
                        outline="#CFC6B2" if state == "todo" else CRIMSON, width=2.5)
            if state == "done":
                self.line([(605, cy), (610, cy + 5), (619, cy - 5)], "white", 3)
            elif state == "active":
                self.circle(612, cy, 5, fill=CRIMSON)
                self.pulse, self.pulse_xy = self.circle(612, cy, 12, outline=CRIMSON, width=2), (612, cy)
            self.text(648, cy, self.t(f"tl_{i + 1}"), 16, "bold", MUTED if state == "todo" else INK)
        self.pill(620, 622, 1080, 676, self.t("to_signin"), "tosign", self.signin)
        if not ok:
            self.text(cx, 712, self.t("approve_demo"), 14, "bold", CRIMSON, "center", tags="approve")
            self.hit("approve", self.approve)

    # ------------------------------------------------------------- steps and checks
    def set_vehicle(self, key):
        self.vehicle, self.err = key, ""
        self.render()

    def set_city(self, key):
        self.city, self.err = key, ""
        self.render()

    def toggle_agree(self):
        self.agree, self.err = not self.agree, ""
        self.render()

    def clear_err(self):
        if self.err:
            self.err = ""
            self.render()

    def upload(self, key):
        from tkinter import filedialog
        path = filedialog.askopenfilename(title=self.t("doc_" + key),
                                          filetypes=[("Photo / PDF", "*.png *.jpg *.jpeg *.pdf"), ("All files", "*.*")])
        if path:
            self.docs[key], self.err = os.path.basename(path), ""
            self.render()

    def check(self):
        if self.step == 0 and not self.vehicle:
            return "je_vehicle"
        if self.step == 1:
            if not self.val("name"):
                return "err_name"
            if not valid_phone(self.val("phone")):
                return "err_phone"
            if len(self.val("plate")) < 4:
                return "err_plate"
            if self.app.auth.find("driver", self.val("phone")):
                return "err_exists"
            if not self.city:
                return "je_city"
        if self.step == 2 and len(self.docs) < len(self.DOCS):
            return "je_docs"
        if self.step == 3 and not self.agree:
            return "je_agree"
        return ""

    def next(self):
        if not self.active or self.step > 3:
            return
        self.err = self.check()
        if self.err:
            return self.render()
        if self.step == 3:
            return self.submit()
        self.step += 1
        self.render()
        if self.step == 1:
            self.ent["name"].focus_set()

    def back(self):
        if self.step:
            self.step, self.err = self.step - 1, ""
            self.render()

    def submit(self):
        a, phone = self.app, self.val("phone")
        info = dict(name=self.val("name"), plate=self.val("plate"), vehicle=self.vehicle, city=self.city, docs=dict(self.docs))

        def verified():                                   # phone confirmed: create the (pending) driver account
            a.auth.register("driver", phone, info["name"], plate=info["plate"])
            acc = a.auth.find("driver", phone)
            acc.vehicle, acc.city, acc.docs = info["vehicle"], info["city"], info["docs"]
            acc.status, acc.appid = "pending", f"YM-{random.randint(10000, 99999)}"
            a.core.drivers[phone].city = info["city"]
            a.core.save()
            a.join_done(acc)

        a.join_otp(SmsChallenge(phone, LoginScreen, verified))

    def approve(self):
        self.acc.status = "approved"
        self.app.core.set_driver_status(self.acc.ident, "approved")
        self.toast(self.t("approved_toast"))

    def signin(self):
        self.app.close_join(self.acc.ident)

    def tick(self):
        if self.active and self.pulse:
            ph = time.time() % 1.2 / 1.2
            r, (x, y) = 12 + 12 * ph, self.pulse_xy
            self.coords(self.pulse, *self.X(x - r, y - r, x + r, y + r))
            self.itemconfig(self.pulse, outline=mix(CRIMSON, "#FFFFFF", ph))
        self.after(40, self.tick)


# ================================================================ driver + admin homes
@dataclass
class Req:
    pk: Place
    dp: Place
    rider: str
    fare: int
    km: float
    ride: object = None


DRIVER_TRIPS = (("thamel", "patan", 342, "d_yesterday"), ("durbarmarg", "boudha", 225, "d_yesterday"),
                ("baneshwor", "thamel", 126, "d_mon"), ("airport", "patan", 410, "d_mon"),
                ("swayam", "pashupati", 198, "d_sat"), ("thamel", "airport", 468, "d_fri"))
ADMIN_RIDES = (("R-20418", "thamel", "patan", "Aarav S.", "Ram B.", 380, "done"),
               ("R-20419", "baneshwor", "airport", "Anita S.", "Suman T.", 520, "live"),
               ("R-20420", "durbarmarg", "boudha", "Bikash T.", "Ram B.", 290, "done"),
               ("R-20421", "patan", "bhaktapur", "Sunita R.", "Suman T.", 410, "live"),
               ("R-20422", "swayam", "thamel", "Rajan M.", "Ram B.", 160, "cancelled"),
               ("R-20423", "airport", "pashupati", "Mina K.", "Suman T.", 470, "done"),
               ("R-20424", "thamel", "baneshwor", "Dipesh L.", "Ram B.", 210, "live"),
               ("R-20425", "boudha", "patan", "Nisha P.", "Suman T.", 540, "done"),
               ("R-20426", "patan", "thamel", "Prakash G.", "Ram B.", 350, "cancelled"))
WEEK_KEYS = ("wd_fri", "wd_sat", "wd_sun", "wd_mon", "wd_tue", "wd_wed", "wd_today")
GREEN = "#2E8B57"


class Dash(Kit):
    """Base for the signed-in driver and admin screens: left rail, tabs, toasts."""
    NAV = ()                                              # (tab key, icon name, label key)

    def __init__(self, parent, app):
        super().__init__(parent, width=px(BASE_W), height=px(BASE_H), highlightthickness=0, bg=CREAM)
        self.app, self.active, self.acc, self.tab, self.last = app, False, None, self.NAV[0][0], time.time()
        self.fresh()
        self.tick()

    def fresh(self): ...

    def show(self, acc):
        self.tab, self.active, self.last, self.menu = self.NAV[0][0], True, time.time(), False
        if acc is not self.acc:                            # the same person coming back keeps their session
            self.acc = acc
            self.fresh()
        self.sync()
        self.place(x=0, y=0)
        self.render()

    def sync(self): ...

    def hide(self):
        self.active = False
        self.place_forget()
        if self.toast_job:
            self.after_cancel(self.toast_job)
        self.toast_job, self.toast_text = None, ""

    def go_tab(self, key):
        self.tab = key
        self.render()

    def retext(self):
        if self.active:
            self.render()

    def render(self):
        self.delete("ui")
        self.config(cursor="")
        getattr(self, "page_" + self.tab)()
        self.rail(self.NAV, self.tab)
        self.draw_toast()

    def tick(self):
        self.after(40, self.tick)

    def rs(self, v):
        return self.t("rs").format(v=f"{v:,}")

    def bars(self, x0, base, vals, labels, w=40, gap=22, tall=190, last=CRIMSON, rest="#C9D6F2"):
        top = max(vals)
        for i, (v, lab) in enumerate(zip(vals, labels)):
            x, h = x0 + i * (w + gap), max(8, tall * v / top)
            self.box(x, base - h, x + w, base, 8, fill=last if i == len(vals) - 1 else rest)
            self.text(x + w / 2, base - h - 12, f"{v / 1000:.1f}k", 11, "bold", MUTED, "center")
            self.text(x + w / 2, base + 20, self.t(lab), 12, fill=MUTED, anchor="center")


class DriverHome(Dash):
    ROLE = "driver"
    """Driver home: go online, get ride requests, pick up, drive, get paid; plus trips, earnings and profile."""
    NAV = (("home", "nav_home", "nav_home"), ("trips", "nav_rides", "nav_trips"),
           ("earn", "nav_wallet", "nav_earn"), ("profile", "nav_profile", "nav_profile"))
    REQ_SECS, APPROACH_SECS, TRIP_SECS = 15.0, 8.0, 10.0
    HOT = (("thamel", "1.4"), ("airport", "1.8"), ("boudha", "1.2"), ("baneshwor", "1.3"))
    RIDERS = ("Sita K.", "Bikash M.", "Anita S.", "Rajan T.", "Mina G.")
    WEEK = (1420, 980, 1750, 1310, 2060, 1680)

    def fresh(self):
        self.state, self.online, self.req, self.t0, self.req_at = "offline", False, None, 0.0, 0.0
        self.today, self.trips_n, self.online_s, self.balance = 1260, 4, 11100.0, 1840
        self.history, self.payouts, self.pos = list(DRIVER_TRIPS), [(2500, "d_mon"), (1900, "d_fri")], (830, 600)
        self.approach, self.route, self.rings, self.spin = [], [], [], None
        self.cd = self.cd_t = self.eta_t = None
        if self.acc and self.acc.status != "approved":         # a new applicant starts with nothing
            self.today = self.trips_n = self.balance = 0
            self.history, self.payouts, self.online_s = [], [], 0.0

    @property
    def svc(self):
        key = (self.acc.vehicle if self.acc else "") or "taxi"
        return next(s for s in SERVICES if s.key == key)

    @staticmethod
    def net(fare):
        return int(round(fare * .9 / 5) * 5)             # Yatra Mandu keeps 10%

    def hm(self):
        sec = int(self.online_s)
        return self.t("hm").format(h=sec // 3600, m=sec % 3600 // 60)

    def render(self):
        self.rings, self.spin, self.bar, self.cd, self.eta_t, self.cd_t = [], None, None, None, None, None
        super().render()

    # ------------------------------------------------------------- home: map
    def page_home(self):
        self.draw_map()
        self.rect(88, 0, 508, 800, CREAM)
        self.rect(508, 0, 512, 800, "#E6DAC4")
        self.draw_panel()

    def draw_map(self):
        self.draw_valley()
        for key, _ in self.HOT:                           # demand hotspots
            p = PLACES[key]
            for r, col in ((62, "#F8E6D0"), (42, "#F5D2A8"), (24, "#F0B577")):
                self.circle(p.x, p.y, r, fill=col)
        r = self.req
        if r and self.state in ("request", "pickup", "arrived", "trip"):
            if self.state == "pickup":
                self.line(self.approach, "white", 11)
                self.line(self.approach, DEEP_BLUE, 5)
            else:
                self.line(self.route, "white", 13)
                self.line(self.route, CRIMSON, 7)
            if self.state != "trip":
                self.pin(r.pk.x, r.pk.y, DEEP_BLUE)
            self.pin(r.dp.x, r.dp.y, CRIMSON, False)
        for p in PLACES.values():
            name = self.t(p.name_key)
            w = len(name) * 7.4 + 20
            x0 = p.x + 12 if p.x + 12 + w < 1270 else p.x - 12 - w
            self.circle(p.x, p.y, 7, fill="white", outline=DEEP_BLUE, width=3)
            self.box(x0, p.y - 12, x0 + w, p.y + 12, 12, fill="white", shadow=2, shc="#D8D0BE")
            self.text(x0 + 10, p.y, name, 12, "bold", INK)
        for key, mult in self.HOT:
            p = PLACES[key]
            self.chip(p.x - 26, p.y - 62, p.x + 26, p.y - 40, "×" + mult, CRIMSON, "white")
        x, y = self.pos
        if self.state == "online":
            self.rings = [self.circle(x, y, 12, outline=GREEN, width=2) for _ in range(2)]
        self.box(x - 17, y - 10, x + 17, y + 10, 7, fill=GOLD, outline=INK, width=2, tags="me")
        self.box(x - 9, y - 7, x + 9, y + 1, 3, fill="#BFE3FF", tags="me")
        self.circle(x - 10, y + 10, 4, fill=INK, tags="me")
        self.circle(x + 10, y + 10, 4, fill=INK, tags="me")
        on = self.online
        self.box(532, 22, 722, 58, 18, fill="white", shadow=3, shc="#CFC7B6")
        self.circle(554, 40, 6, fill=GREEN if on else "#B9B0A0")
        self.text(570, 40, self.t("d_online" if on else "d_offline"), 13, "bold")
        for gx in range(508, 1280, 24):
            self.poly([(gx, 800), (gx + 12, 786), (gx + 24, 800)], GOLD if gx // 24 % 2 == 0 else CRIMSON)

    # ------------------------------------------------------------- home: left panel
    def draw_panel(self):
        a, st, on = self.acc, self.state, self.online
        first = (a.name or a.ident).split()[0]
        self.box(116, 28, 352, 64, 18, fill="white", outline=BORDER, width=1)
        self.icon(self.svc.key, 142, 46, DEEP_BLUE, "white")
        self.text(172, 46, a.plate or "—", 14, "bold")
        self.avatar(462, 46, 20, first[0].upper(), tags="avatar")
        self.hit("avatar", lambda: self.go_tab("profile"))
        self.text(116, 106, self.t("namaste_user").format(name=first), 30, "bold", INK, title=True)
        self.text(116, 138, self.t("d_online" if on else "d_offline"), 15, "bold", GREEN if on else MUTED)
        if a.status != "approved":                         # still waiting for the admin
            self.box(116, 160, 480, 290, 24, fill="#FFF3C4", outline=GOLD, width=1, shadow=4)
            self.text(140, 192, self.t("d_review_t"), 19, "bold", INK, title=True)
            self.text(140, 218, self.t("d_review_s"), 13, fill=MUTED, anchor="nw", width=320)
            self.text(140, 262, self.t("approve_demo"), 14, "bold", CRIMSON, tags="selfok")
            self.hit("selfok", self.self_approve)
        else:
            self.go_card(a, st, on)
        self.stats(st)

    def self_approve(self):
        self.acc.status = "approved"
        self.app.core.set_driver_status(self.acc.ident, "approved")
        self.render()

    def go_card(self, a, st, on):
        self.box(116, 160, 480, 290, 24, fill=NAVY if on else "white", outline="" if on else BORDER, width=1, shadow=4)
        self.text(140, 198, self.t("d_go_off" if on else "d_go_on"), 20, "bold", "white" if on else INK, title=True)
        self.text(140, 228, self.t("d_online_sub" if on else "d_hint_off"), 13, fill=self.SOFT if on else MUTED,
                  anchor="nw", width=210)
        self.box(372, 200, 456, 244, 22, fill=GREEN if on else "#D9CFBA", tags="sw")
        self.circle(434 if on else 394, 222, 17, fill="white", tags="sw")
        if st in ("offline", "online"):
            self.hit("sw", self.toggle_online)

    def stats(self, st):
        for i, (cap, val) in enumerate((("d_tearn", self.rs(self.today)), ("d_trips", str(self.trips_n)),
                                        ("d_time", self.hm()))):
            x = 116 + i * 126
            self.box(x, 310, x + 112, 394, 18, fill="white", outline=BORDER, width=1)
            self.text(x + 56, 344, val, 16, "bold", CRIMSON if i == 0 else INK, "center", title=True,
                      tags="t_online" if i == 2 else ())
            self.text(x + 56, 374, self.t(cap), 11, fill=MUTED, anchor="center", width=100)
        {"offline": self.p_idle, "online": self.p_idle, "request": self.p_request, "pickup": self.p_pickup,
         "arrived": self.p_pickup, "trip": self.p_trip, "done": self.p_done}[st]()

    def p_idle(self):
        self.text(116, 430, self.t("d_demand"), 15, "bold")
        for i, (key, mult) in enumerate(self.HOT):
            cy = 474 + i * 52
            self.box(116, cy - 22, 480, cy + 22, 14, fill="white", outline=BORDER, width=1)
            self.icon("pin", 142, cy + 1, CRIMSON, "white")
            self.text(168, cy, self.t("pl_" + key), 14, "bold")
            self.chip(404, cy - 13, 464, cy + 13, "×" + mult, CRIMSON, "#FFE9ED")
        self.box(116, 686, 480, 750, 18, fill="#F3E8D6")
        if self.online:
            self.spin = self.create_arc(*self.X(136, 702, 168, 734), start=0, extent=110, style="arc", outline=CRIMSON,
                                        width=px(4), tags=self.tg(()))
            self.text(184, 718, self.t("d_hint_on"), 14, "bold")
        else:
            self.icon("nav_wallet", 152, 718, MUTED, "#F3E8D6")
            self.text(184, 718, self.t("d_hint_off"), 13, fill=MUTED, width=280)

    def p_request(self):
        r = self.req
        left = max(0, self.REQ_SECS - (time.time() - self.t0))
        self.card(412, 752)
        self.text(136, 440, self.t("d_req"), 13, "bold", CRIMSON)
        self.cd_t = self.text(460, 440, f"{math.ceil(left)}s", 13, "bold", MUTED, "e")
        self.box(136, 456, 460, 464, 4, fill="#F0E6D2")
        self.cd = (self.box(136, 456, 136 + 324 * max(.02, left / self.REQ_SECS), 464, 4, fill=CRIMSON), 136, 456, 460)
        self.avatar(160, 512, 24, r.rider[0], fill=DEEP_BLUE)
        self.text(196, 502, r.rider, 17, "bold", title=True)
        self.text(196, 524, "★ 4.8", 13, fill=MUTED)
        self.text(460, 502, self.t("rs").format(v=r.fare), 26, "bold", CRIMSON, "e", title=True)
        self.text(460, 530, self.t("you_earn").format(v=self.net(r.fare)), 12, fill=MUTED, anchor="e")
        self.line([(136, 552), (460, 552)], BORDER, 1)
        self.circle(148, 584, 7, fill=DEEP_BLUE)
        self.text(170, 584, self.t(r.pk.name_key), 15, "bold")
        self.line([(148, 596), (148, 620)], "#C9C2B2", 2, dash=(px(2), px(5)))
        self.box(142, 626, 154, 638, 3, fill=CRIMSON)
        self.text(170, 632, self.t(r.dp.name_key), 15, "bold")
        self.text(460, 608, f"{self.t('km').format(v=f'{r.km:.1f}')}  ·  {self.t('mins').format(v=self.svc.minutes(r.km))}",
                  13, "bold", MUTED, "e")
        self.pill(136, 672, 290, 728, self.t("d_decline"), "decline", self.decline, primary=False, size=16)
        self.pill(302, 672, 460, 728, self.t("d_accept"), "accept", self.accept, size=16)

    def rider_row(self, y):
        r = self.req
        self.avatar(160, y, 24, r.rider[0], fill=DEEP_BLUE)
        self.text(196, y - 10, r.rider, 17, "bold", title=True)
        self.text(196, y + 12, "★ 4.8", 13, fill=MUTED)

    def p_pickup(self):
        r, arrived = self.req, self.state == "arrived"
        self.card(412, 672)
        self.rider_row(462)
        self.text(460, 462, self.t(r.pk.name_key), 14, "bold", MUTED, "e")
        self.line([(136, 504), (460, 504)], BORDER, 1)
        f = 1 if arrived else min(1, (time.time() - self.t0) / self.APPROACH_SECS)
        left = max(1, math.ceil(self.svc.eta * (1 - f)))
        self.eta_t = self.text(136, 536, self.t("d_arrived_c") if arrived else self.t("coming_in").format(n=left), 19, "bold",
                               CRIMSON if arrived else INK, title=True)
        self.progress(556, f)
        if arrived:
            self.pill(136, 590, 460, 644, self.t("start_trip"), "start", self.start_trip)
        else:
            self.pill(136, 586, 290, 636, self.t("call"), "call", lambda: self.toast(self.t("soon")), primary=False, size=15)
            self.pill(302, 586, 460, 636, self.t("message"), "msg", lambda: self.toast(self.t("soon")), primary=False, size=15)

    def p_trip(self):
        r = self.req
        self.card(412, 660)
        self.text(136, 444, self.t("d_to").format(place=self.t(r.dp.name_key)), 17, "bold", title=True, width=330)
        f = min(1, (time.time() - self.t0) / self.TRIP_SECS)
        left = max(1, math.ceil(self.svc.minutes(r.km) * (1 - f)))
        self.eta_t = self.text(136, 492, self.t("left").format(n=left), 20, "bold", CRIMSON, title=True)
        self.progress(514, f)
        self.line([(136, 548), (460, 548)], BORDER, 1)
        self.rider_row(598)
        self.text(460, 590, self.t("rs").format(v=r.fare), 18, "bold", CRIMSON, "e", title=True)
        self.text(460, 614, self.t("cash"), 12, fill=MUTED, anchor="e")

    def p_done(self):
        r = self.req
        self.card(412, 720)
        self.circle(298, 472, 34, fill=GOLD)
        self.icon("check", 298, 473, CRIMSON_DARK, GOLD)
        self.text(298, 530, self.t("d_done_t"), 22, "bold", INK, "center", title=True)
        self.text(298, 566, self.t("d_earned").format(v=self.net(r.fare)), 26, "bold", GREEN, "center", title=True)
        self.text(298, 610, self.t("d_collect").format(v=r.fare, name=r.rider), 13, fill=MUTED, anchor="center", width=300)
        self.pill(136, 648, 460, 700, self.t("done"), "done", self.next_ride)

    # ------------------------------------------------------------- home: actions
    def toggle_online(self):
        if self.acc.status != "approved":
            return self.toast(self.t("drv_pending"))
        self.online = not self.online
        self.state = "online" if self.online else "offline"
        self.req_at = time.time() + 3.5
        self.render()

    def sync(self):
        """Catch up with what the customer did to our ride while we were away."""
        r = self.req.ride if self.req else None
        if not r:
            return
        if self.state == "request" and r.status != "searching":
            self.req, self.state, self.req_at = None, "online", time.time() + 2
        elif self.state in ("pickup", "arrived", "trip"):
            if r.status == "cancelled":
                self.req, self.state, self.req_at = None, "online", time.time() + 4
                self.toast(self.t("d_cancelled"))
            elif r.status == "done":
                self.finish()
            elif r.status == "trip" and self.state != "trip":
                self.start_trip()
            elif r.status == "arrived" and self.state == "pickup":
                self.arrive()

    def new_request(self):
        r = self.app.dispatch.open_for(self.acc)            # a real customer's booking comes first
        if r:
            self.req = Req(r.pk, r.dp, r.rider, r.fare, r.km, r)
            a, b = r.pk, r.dp
        else:
            a, b = random.sample(list(PLACES.values()), 2)
            km = km_between(a, b)
            self.req = Req(a, b, random.choice(self.RIDERS), self.svc.fare(km), km)
        mx = (a.x + b.x) / 2
        self.route = curve([(a.x, a.y), (mx, a.y), (mx, b.y), (b.x, b.y)], 10)
        self.state, self.t0 = "request", time.time()
        self.render()

    def decline(self, expired=False):
        if self.req and self.req.ride:
            self.req.ride.declined.add(self.acc.ident)
        self.req, self.state, self.req_at = None, "online", time.time() + 4
        if expired:
            return self.toast(self.t("d_expired"))
        self.render()

    def accept(self):
        q = self.req
        if not q.ride:                                      # a walk-in request: record it so the admin can see it
            q.ride = self.app.dispatch.add(rider=q.rider, pk=q.pk, dp=q.dp, fare=q.fare, km=q.km)
        q.ride.status, q.ride.driver, q.ride.dname = "accepted", self.acc, self.acc.name
        r, (sx, sy) = self.req, self.pos
        self.approach = curve([(sx, sy), (sx, r.pk.y), (r.pk.x, r.pk.y)], 10)
        self.state, self.t0 = "pickup", time.time()
        self.render()

    def arrive(self):
        self.pos, self.state = (self.req.pk.x + 34, self.req.pk.y + 6), "arrived"
        self.req.ride.status = "arrived"
        self.render()

    def start_trip(self):
        self.state, self.t0 = "trip", time.time()
        self.req.ride.status = "trip"
        self.render()

    def finish(self):
        r = self.req
        r.ride.status = "done"
        net = self.net(r.fare)
        self.today, self.balance, self.trips_n = self.today + net, self.balance + net, self.trips_n + 1
        self.history.insert(0, (r.pk.key, r.dp.key, net, "d_today"))
        self.pos, self.state = (r.dp.x, r.dp.y), "done"
        self.render()

    def next_ride(self):
        self.req, self.state, self.req_at = None, "online", time.time() + 4
        self.render()

    def withdraw(self):
        if not self.balance:
            return self.toast(self.t("e_none"))
        self.payouts.insert(0, (self.balance, "d_today"))
        self.balance = 0
        self.toast(self.t("e_paid"))

    # ------------------------------------------------------------- other tabs
    def page_trips(self):
        c = self.app.core
        mine = c.driver_trips(self.acc.ident)
        total = sum(t[2] for t in self.history)
        self.page(self.t("t_title"), self.t("tr_sub").format(n=len(mine)))
        self.text(140, 150, self.t("tr_up"), 18, "bold", title=True)
        if not mine:
            self.box(140, 176, 660, 276, 20, fill="white", outline=BORDER, width=1)
            self.text(400, 226, self.t("tr_none"), 14, fill=MUTED, anchor="center", width=460)
        for i, b in enumerate(mine[:6]):
            y = 176 + i * 96
            self.box(140, y, 660, y + 84, 20, fill="white", outline=BORDER, width=1, shadow=3)
            self.text(164, y + 28, f"{self.place_label(b.pickup)}  →  {self.place_label(b.dropoff)}", 15, "bold")
            self.text(164, y + 58, f"{b.date}   {b.time}   ·   {c.customers[b.customer].name}", 13, fill=MUTED)
            self.chip(584, y + 12, 636, y + 38, b.id, CRIMSON, "#FFE9ED")
        self.text(700, 150, self.t("tr_done"), 18, "bold", title=True)
        for i, (a, b, net, day) in enumerate(self.history[:5]):
            y = 176 + i * 96
            self.box(700, y, 1228, y + 84, 20, fill="white", outline=BORDER, width=1, shadow=3)
            self.text(724, y + 28, f"{self.t('pl_' + a)}  →  {self.t('pl_' + b)}", 15, "bold")
            self.text(724, y + 58, self.t(day), 13, fill=MUTED)
            self.text(1204, y + 34, "+" + self.t("rs").format(v=net), 17, "bold", GREEN, "e", title=True)
            self.text(1204, y + 60, self.t("cash"), 12, fill=MUTED, anchor="e")

    def page_earn(self):
        self.page(self.t("e_title"))
        self.box(140, 130, 640, 330, 26, fill=CRIMSON)
        self.poly([(400, 330), (480, 240), (520, 284), (580, 216), (612, 330)], CRIMSON_DARK)
        self.text(172, 168, self.t("d_tearn"), 14, "bold", "#FFD7DE")
        self.text(172, 226, self.rs(self.today), 46, "bold", "white", title=True)
        self.text(172, 292, self.t("e_comm"), 14, fill="#FFD7DE")
        self.box(140, 356, 640, 720, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(168, 388, self.t("e_week"), 16, "bold")
        self.bars(176, 668, list(self.WEEK) + [self.today], WEEK_KEYS)
        self.box(680, 130, 1228, 280, 26, fill=NAVY)
        self.text(712, 166, self.t("e_bal"), 14, "bold", self.SOFT)
        self.text(712, 222, self.rs(self.balance), 40, "bold", "white", title=True)
        self.pill(1000, 190, 1196, 248, self.t("e_withdraw"), "withdraw", self.withdraw, size=16)
        self.text(680, 316, self.t("e_payouts"), 16, "bold")
        for i, (amt, day) in enumerate(self.payouts[:5]):
            cy = 372 + i * 66
            self.box(680, cy - 29, 1228, cy + 29, 16, fill="white", outline=BORDER, width=1)
            self.circle(714, cy, 17, fill="#E3F4E5")
            self.text(714, cy, "↑", 18, "bold", GREEN, "center")
            self.text(746, cy - 9, self.t("e_payout_row"), 15, "bold")
            self.text(746, cy + 12, self.t(day), 12, fill=MUTED)
            self.text(1208, cy, self.rs(amt), 16, "bold", INK, "e")

    def page_profile(self):
        a = self.acc
        self.page(self.t("dp_title"))
        self.box(140, 130, 560, 500, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.avatar(350, 224, 54, (a.name or a.ident)[0].upper())
        self.text(350, 310, a.name or a.ident, 22, "bold", INK, "center", title=True)
        self.text(350, 342, "+977 " + a.ident, 15, fill=MUTED, anchor="center")
        self.chip(262, 366, 438, 394, "✓ " + self.t("dp_verified"), GREEN, "#E3F4E5")
        self.line([(180, 424), (520, 424)], BORDER, 1)
        for cx, val, cap in ((265, "★ 4.9", "rating"), (435, f"{self.trips_n + 1236:,}", "d_trips")):
            self.text(cx, 454, val, 22, "bold", CRIMSON, "center", title=True)
            self.text(cx, 482, self.t(cap), 13, fill=MUTED, anchor="center")
        self.box(600, 130, 1228, 376, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(630, 164, self.t("dp_vehicle"), 16, "bold")
        self.icon(self.svc.key, 660, 214, INK, "white")
        self.text(702, 206, self.t("svc_" + self.svc.key), 16, "bold")
        self.text(702, 228, a.plate or "—", 13, fill=MUTED)
        self.text(630, 270, self.t("dp_docs"), 14, "bold", MUTED)
        for i, (key, _) in enumerate(DriverJoin.DOCS):
            x, y = 630 + i % 2 * 292, 288 + i // 2 * 44
            self.chip(x, y, x + 272, y + 38, "✓  " + self.t("doc_" + key), GREEN, "#E3F4E5")
        self.box(600, 396, 1228, 506, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(630, 430, self.t("language"), 16, "bold")
        for i, (code, label) in enumerate((("en", "English"), ("ne", "नेपाली"))):
            x, on, tag = 630 + i * 190, (code == "ne") == NE, "lang_" + code
            self.box(x, 452, x + 170, 490, 19, fill=CRIMSON if on else "white", outline=CRIMSON if on else BORDER, width=1, tags=tag)
            self.text(x + 85, 471, label, 15, "bold", "white" if on else INK, "center", tags=tag)
            self.hit(tag, lambda c=code: self.app.set_lang(c))
        self.pill(600, 528, 1228, 584, self.t("nav_logout"), "logoutbtn", self.app.logout, primary=False, size=16)

    # ------------------------------------------------------------- animation
    def tick(self):
        if self.active:
            now = time.time()
            dt, self.last = min(.2, now - self.last), now
            home = self.tab == "home"
            if self.online:
                self.online_s += dt
                if home:
                    self.itemconfig("t_online", text=self.hm())
            for i, ring in enumerate(self.rings):
                ph, r = (now * .8 + i * .5) % 1, 12 + 30 * ((now * .8 + i * .5) % 1)
                self.coords(ring, *self.X(self.pos[0] - r, self.pos[1] - r, self.pos[0] + r, self.pos[1] + r))
                self.itemconfig(ring, outline=mix(GREEN, self.MAPBG, ph))
            if self.spin:
                self.itemconfig(self.spin, start=now * 280 % 360)
            if self.state == "online" and home and now >= self.req_at:
                self.new_request()
            elif self.state == "request":
                left = self.REQ_SECS - (now - self.t0)
                if left <= 0:
                    self.decline(expired=True)
                elif self.cd:
                    item, x1, y1, x2 = self.cd
                    self.coords(item, *rr_pts(*self.X(x1, y1, x1 + (x2 - x1) * max(.02, left / self.REQ_SECS), y1 + 8), px(4)))
                    self.itemconfig(self.cd_t, text=f"{math.ceil(left)}s")
            elif self.state in ("pickup", "trip"):
                self.advance(now)
        self.after(40, self.tick)

    def advance(self, now):
        pickup = self.state == "pickup"
        path, secs = (self.approach, self.APPROACH_SECS) if pickup else (self.route, self.TRIP_SECS)
        f = (now - self.t0) / secs
        x, y = along(path, f)
        if self.tab == "home":
            self.move("me", (x - self.pos[0]) * S, (y - self.pos[1]) * S)
        self.pos = (x, y)
        if self.tab == "home":
            if self.bar:
                item, x1, y1, x2 = self.bar
                self.coords(item, *rr_pts(*self.X(x1, y1, x1 + (x2 - x1) * min(1, max(f, .02)), y1 + 8), px(4)))
            if self.eta_t:
                mins = self.svc.eta if pickup else self.svc.minutes(self.req.km)
                self.itemconfig(self.eta_t, text=self.t("coming_in" if pickup else "left").format(n=max(1, math.ceil(mins * (1 - f)))))
        if f >= 1:
            self.arrive() if pickup else self.finish()


class AdminHome(Dash):
    ROLE = "admin"
    """Admin: platform overview, driver approvals, all rides, customers. Works on the real demo accounts."""
    NAV = (("overview", "nav_home", "nav_overview"), ("bookings", "nav_bookings", "nav_bookings"), ("drivers", "taxi", "nav_drivers"),
           ("rides", "nav_rides", "nav_rides"), ("users", "nav_profile", "nav_users"))
    STATUS = {"pending": ("s_pending", "#B86E00", "#FFF3C4"), "approved": ("s_approved", GREEN, "#E3F4E5"),
              "rejected": ("s_rejected", CRIMSON, "#FFE9ED"), "suspended": ("s_suspended", CRIMSON, "#FFE9ED"),
              "live": ("s_live", DEEP_BLUE, "#E3ECFF"), "done": ("s_done", GREEN, "#E3F4E5"),
              "cancelled": ("s_cancelled", "#6B6B7B", "#ECE6D8"), "active": ("s_active", GREEN, "#E3F4E5")}
    WEEK = (2140, 2310, 2050, 2480, 2690, 2830, 2418)
    AREAS = (("thamel", 86), ("airport", 72), ("baneshwor", 58), ("patan", 44))
    FILTERS = (("all", "f_all"), ("live", "s_live"), ("done", "s_done"), ("cancelled", "s_cancelled"))
    ORDER = ("pending", "approved", "rejected", "suspended")

    def fresh(self):
        self.log, self.filter, self.assigning = [], "all", None

    def drivers(self):
        ds = [a for a in self.app.auth.accounts.values() if a.role == "driver"]
        return sorted(ds, key=lambda d: self.ORDER.index(d.status))

    def customers(self):
        return [a for a in self.app.auth.accounts.values() if a.role == "customer"]

    def badge(self, x2, cy, key):
        label, fg, bg = self.STATUS[key]
        text = self.t(label)
        self.chip(x2 - (len(text) * 8 + 30), cy - 14, x2, cy + 14, text, fg, bg)

    @staticmethod
    def short(name):
        p = name.split()
        return f"{p[0]} {p[-1][0]}." if len(p) > 1 else name

    def all_rides(self):
        real = [(r.id, r.pk.key, r.dp.key, self.short(r.rider), self.short(r.dname) if r.dname else "—", r.fare,
                 "live" if r.status in ("searching", "accepted", "arrived", "trip") else r.status) for r in self.app.dispatch.rides]
        return real + list(ADMIN_RIDES)

    def events(self):
        route = lambda r: f"{self.t('pl_' + r.pk.key)} → {self.t('pl_' + r.dp.key)}"
        out = [self.t({"searching": "ev_booked", "done": "ev_ride", "cancelled": "ev_cancel"}.get(r.status, "ev_live")).format(
            route=route(r)) for r in self.app.dispatch.rides[:3]]
        out += [self.t(k).format(name=n) for k, n in reversed(self.log)]
        out += [self.t("ev_apply").format(name=d.name) for d in self.drivers() if d.status == "pending"]
        out += [self.t("ev_ride").format(route=f"{self.t('pl_thamel')} → {self.t('pl_patan')}"),
                self.t("ev_signup").format(name="Anita Shrestha"),
                self.t("ev_ride").format(route=f"{self.t('pl_airport')} → {self.t('pl_baneshwor')}")]
        return out[:3]

    # ------------------------------------------------------------- overview
    def page_overview(self):
        ds = self.drivers()
        pend = sum(d.status == "pending" for d in ds)
        act = 1240 + sum(d.status == "approved" for d in ds)
        real = self.app.dispatch.rides
        rides_n = 2418 + len(real)
        revenue = 684200 + sum(r.fare for r in real if r.status == "done")
        self.page(self.t("a_title"), self.t("a_welcome").format(name=self.acc.name or self.acc.ident))
        kpis = (("k_rides", "nav_rides", f"{rides_n:,}", INK), ("k_rev", "nav_wallet", self.rs(revenue), INK),
                ("k_drivers", "taxi", f"{act:,}", INK), ("k_pending", "doc", str(pend), CRIMSON if pend else INK))
        for i, (cap, ic, val, col) in enumerate(kpis):
            x, tag = 140 + i * 274, f"kpi{i}"
            self.box(x, 134, x + 254, 254, 22, fill="white", outline=BORDER, width=1, shadow=3, tags=tag)
            self.circle(x + 44, 176, 22, fill="#F3E8D6", tags=tag)
            self.icon(ic, x + 44, 176, INK, "#F3E8D6", tag)
            self.text(x + 24, 218, val, 24, "bold", col, title=True, tags=tag)
            self.text(x + 24, 240, self.t(cap), 12, fill=MUTED, tags=tag)
            if i == 3:
                self.hit(tag, lambda: self.go_tab("drivers"))
        self.box(140, 280, 760, 540, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(168, 310, self.t("a_week"), 16, "bold")
        self.bars(184, 506, list(self.WEEK), WEEK_KEYS, w=52, gap=28, tall=140)
        self.box(780, 280, 1228, 540, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(808, 310, self.t("a_areas"), 16, "bold")
        for i, (key, pct) in enumerate(self.AREAS):
            y = 352 + i * 46
            self.text(808, y, self.t("pl_" + key), 14, "bold")
            self.text(1200, y, f"{pct}%", 13, "bold", MUTED, "e")
            self.box(808, y + 16, 1200, y + 26, 5, fill="#F0E6D2")
            self.box(808, y + 16, 808 + 392 * pct / 100, y + 26, 5, fill=CRIMSON if i == 0 else DEEP_BLUE)
        self.box(140, 562, 1228, 764, 26, fill="white", outline=BORDER, width=1, shadow=3)
        self.text(168, 590, self.t("a_activity"), 16, "bold")
        for i, line in enumerate(self.events()):
            cy = 632 + i * 44
            self.circle(176, cy, 6, fill=CRIMSON if i == 0 else DEEP_BLUE)
            self.text(200, cy, line, 14, "bold" if i == 0 else "normal")

    # ------------------------------------------------------------- bookings from the text files
    def page_bookings(self):
        c = self.app.core
        bks = c.all_bookings()
        self.page(self.t("ab_title"), self.t("ab_sub").format(n=len(bks), u=sum(b.status == "booked" and not c.driver_of(b.id) for b in bks)))
        for i, b in enumerate(bks[:7]):
            y, drv = 136 + i * 88, c.driver_of(b.id)
            self.box(140, y, 1228, y + 76, 18, fill="white", outline=BORDER, width=1, shadow=2)
            self.text(164, y + 28, f"{b.id}  ·  {c.customers[b.customer].name}", 16, "bold")
            self.text(164, y + 52, f"{self.place_label(b.pickup)} → {self.place_label(b.dropoff)}  ·  {b.date}  {b.time}", 13, fill=MUTED)
            label, fg, bg = ((self.t("s_cancelled"), "#6B6B7B", "#ECE6D8") if b.status == "cancelled" else
                             (drv.name, GREEN, "#E3F4E5") if drv else (self.t("ab_none"), "#B86E00", "#FFF3C4"))
            self.chip(1040 - (len(label) * 8 + 30), y + 24, 1040, y + 52, label, fg, bg)
            if b.status == "booked":
                self.pill(1060, y + 18, 1208, y + 58, self.t("ac_reassign" if drv else "ac_assign"), f"asg{i}",
                          lambda b=b: self.open_assign(b), primary=not drv, size=13)
        if self.assigning:
            self.draw_assign(next(b for b in bks if b.id == self.assigning))

    def open_assign(self, b):
        self.assigning = b.id
        self.render()

    def close_assign(self):
        self.assigning = None
        self.render()

    def draw_assign(self, b):
        c = self.app.core
        drivers = [d for d in c.drivers.values() if d.status == "approved"][:5]
        bottom = 214 + len(drivers) * 84 + 80
        self.box(300, 110, 1100, bottom, 28, fill="white", outline=CRIMSON, width=2, shadow=6, shc="#BDB3A0")
        self.text(340, 152, self.t("as_title").format(id=b.id), 22, "bold", title=True)
        self.text(340, 184, f"{self.place_label(b.pickup)} → {self.place_label(b.dropoff)}  ·  {b.date}  {b.time}", 14, fill=MUTED)
        for i, d in enumerate(drivers):
            y, clash = 214 + i * 84, c.conflict(b, d.ident)
            self.box(332, y, 1068, y + 72, 18, fill="#FBF5E8", outline=BORDER, width=1)
            self.avatar(374, y + 36, 22, d.name[:1].upper(), fill=DEEP_BLUE)
            self.text(412, y + 26, d.name, 15, "bold")
            self.text(412, y + 50, d.plate, 12, fill=MUTED)
            label, fg, bg = ((self.t("as_busy").format(id=clash.id, when=clash.time), CRIMSON, "#FFE9ED") if clash else
                             (self.t("as_free"), GREEN, "#E3F4E5"))
            self.chip(920 - (len(label) * 8 + 30), y + 22, 920, y + 50, label, fg, bg)
            self.pill(936, y + 16, 1052, y + 56, self.t("ac_assign"), f"pick{i}", lambda d=d: self.do_assign(b, d), primary=not clash, size=13)
        self.pill(340, bottom - 60, 1060, bottom - 16, self.t("close"), "asgclose", self.close_assign, primary=False, size=15)

    def do_assign(self, b, d):
        c = self.app.core
        try:
            c.assign(b.id, d.ident)
        except tc.TaxiError as e:
            clash = c.conflict(b, d.ident)
            return self.toast(self.t("bk_clash").format(name=d.name, id=clash.id, when=f"{clash.date} {clash.time}") if clash else str(e))
        self.assigning = None
        self.toast(self.t("as_done").format(name=d.name, id=b.id))

    # ------------------------------------------------------------- drivers
    def page_drivers(self):
        ds = self.drivers()
        self.page(self.t("ad_title"), self.t("ad_sub").format(p=sum(d.status == "pending" for d in ds),
                                                                 a=sum(d.status == "approved" for d in ds)))
        for i, d in enumerate(ds[:7]):
            y = 136 + i * 88
            self.box(140, y, 1228, y + 76, 18, fill="white", outline=BORDER, width=1, shadow=2)
            self.avatar(184, y + 38, 24, d.name[:1].upper(), fill=DEEP_BLUE)
            self.text(224, y + 28, d.name, 16, "bold")
            self.text(224, y + 52, f"+977 {d.ident}  ·  {self.t('svc_' + (d.vehicle or 'taxi'))}  ·  {d.plate}"
                      + (f"  ·  {self.t(d.city)}" if d.city else ""), 13, fill=MUTED)
            self.text(640, y + 38, self.t("docs_n").format(n=len(d.docs)), 13, "bold", MUTED)
            self.badge(960, y + 38, d.status)
            acts = {"pending": (("ac_reject", "rejected", "ev_rejected", False), ("ac_approve", "approved", "ev_approved", True)),
                    "approved": (("ac_suspend", "suspended", "ev_suspended", False),),
                    "rejected": (("ac_approve", "approved", "ev_approved", True),),
                    "suspended": (("ac_reinstate", "approved", "ev_reinstated", True),)}[d.status]
            for j, (label, new, ev, primary) in enumerate(reversed(acts)):
                x2 = 1208 - j * 130
                self.pill(x2 - 118, y + 18, x2, y + 58, self.t(label), f"drv{i}_{j}",
                          lambda d=d, new=new, ev=ev: self.set_status(d, new, ev), primary=primary, size=13)

    def set_status(self, d, new, ev):
        d.status = new
        self.app.core.set_driver_status(d.ident, new)
        self.log.append((ev, d.name))
        self.toast(self.t(ev).format(name=d.name))

    # ------------------------------------------------------------- rides
    def page_rides(self):
        rows = [r for r in self.all_rides() if self.filter in ("all", r[6])][:9]
        self.page(self.t("ar_title"))
        for i, (key, label) in enumerate(self.FILTERS):
            x, on, tag = 140 + i * 134, key == self.filter, "flt_" + key
            self.box(x, 116, x + 120, 154, 19, fill=CRIMSON if on else "white", outline=CRIMSON if on else BORDER, width=1, tags=tag)
            self.text(x + 60, 135, self.t(label), 13, "bold", "white" if on else INK, "center", tags=tag)
            self.hit(tag, lambda k=key: self.set_filter(k))
        self.box(140, 176, 1228, 756, 24, fill="white", outline=BORDER, width=1, shadow=3)
        for x, key, anchor in ((168, "col_id", "w"), (290, "col_route", "w"), (590, "col_rider", "w"),
                               (750, "col_driver", "w"), (1030, "col_fare", "e"), (1196, "col_status", "e")):
            self.text(x, 204, self.t(key), 12, "bold", MUTED, anchor)
        for i, (rid, a, b, rider, drv, fare, st) in enumerate(rows):
            cy = 252 + i * 54
            self.line([(168, cy - 27), (1200, cy - 27)], BORDER, 1)
            self.text(168, cy, rid, 14, "bold")
            self.text(290, cy, f"{self.t('pl_' + a)}  →  {self.t('pl_' + b)}", 14)
            self.text(590, cy, rider, 14)
            self.text(750, cy, drv, 14)
            self.text(1030, cy, self.rs(fare), 14, "bold", INK, "e")
            self.badge(1200, cy, st)

    def set_filter(self, key):
        self.filter = key
        self.render()

    # ------------------------------------------------------------- customers
    def page_users(self):
        cs = self.customers()
        self.page(self.t("au_title"), self.t("au_sub").format(n=len(cs)))
        for i, c in enumerate(cs[:7]):
            y = 136 + i * 88
            self.box(140, y, 1228, y + 76, 18, fill="white", outline=BORDER, width=1, shadow=2)
            self.avatar(184, y + 38, 24, (c.name or c.ident)[0].upper())
            self.text(224, y + 28, c.name or c.ident, 16, "bold")
            self.text(224, y + 52, "+977 " + c.ident, 13, fill=MUTED)
            self.badge(960, y + 38, "suspended" if c.blocked else "active")
            self.pill(1090, y + 18, 1208, y + 58, self.t("ac_reinstate" if c.blocked else "ac_suspend"), f"usr{i}",
                      lambda c=c: self.toggle_block(c), primary=c.blocked, size=13)

    def toggle_block(self, c):
        c.blocked = not c.blocked
        ev = "ev_reinstated" if not c.blocked else "ev_suspended"
        self.log.append((ev, c.name))
        self.toast(self.t(ev).format(name=c.name))


# ================================================================ app shell
class App(tk.Tk):
    def __init__(self, full=False):
        super().__init__()
        global S, FT, FB
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        auto = min(sw / BASE_W, sh / BASE_H) if full else sh / 1080
        S = max(.6, min(3.0, float(os.environ.get("YATRA_SCALE") or auto)))
        FT = pick_font("Poppins", "Montserrat", "Segoe UI", "Helvetica Neue", "Helvetica")
        FB = pick_font("Mukta", "Noto Sans Devanagari", "Nirmala UI", "Segoe UI", "Helvetica")
        self.configure(bg=NAVY)
        w, h = px(BASE_W), px(BASE_H)
        if full:
            self.attributes("-fullscreen", True)
            self.bind("<Escape>", lambda e: self.destroy())
        else:
            self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - px(20))}")
            self.resizable(False, False)
        self.core = tc.TaxiSystem(os.environ.get("YATRA_DATA") or os.path.join(HERE, "taxi_data"))
        self.auth, self.role, self.screens, self.bars, self.current = AuthService(self.core), "customer", {}, [], None

        stage = tk.Frame(self, bg=CREAM)
        stage.place(relx=.5, rely=.5, anchor="center", width=w, height=h)
        self.hero = Hero(stage)
        self.hero.place(x=0, y=0)
        self.panel = tk.Frame(stage, bg=CREAM)
        self.panel_geo = dict(x=px(HERO_W), y=0, width=px(BASE_W - HERO_W), height=h)
        self.panel.place(**self.panel_geo)
        ew, eh = px(BASE_W - HERO_W), px(20)             # dhaka-style edge along the bottom of the form side
        edge = tk.Canvas(self.panel, width=ew, height=eh, bg=CREAM, highlightthickness=0)
        for i in range(0, BASE_W - HERO_W, 20):
            edge.create_polygon(px(i), eh, px(i + 10), px(4), px(i + 20), eh,
                                fill=GOLD if i // 20 % 2 == 0 else CRIMSON, outline="")
        edge.place(x=0, y=h - eh)
        for cls in (LoginScreen, SignupScreen, OtpScreen, NewPassScreen, DoneScreen):
            cls(self)
        self.home = HomeView(stage, self)
        self.join = DriverJoin(stage, self)
        self.dispatch = Dispatch()
        self.drv, self.adm = DriverHome(stage, self), AdminHome(stage, self)

        self.drive_chip = tk.Label(self.hero, bg=GOLD, fg=INK, font=fnt(15, "bold"), padx=px(20), pady=px(10), cursor="hand2")
        self.drive_chip.bind("<Button-1>", lambda e: self.show_join())
        self.hero.create_window(px(56), px(322), window=self.drive_chip, anchor="nw")

        self.back_btn = tk.Label(stage, text="←", bg=CREAM, fg=INK, font=fnt(34, "bold"), cursor="hand2")
        self.back_btn.bind("<Button-1>", lambda e: self.current.go_back())
        pill = self.lang_pill = tk.Frame(stage, bg="#F1E5CF", padx=px(3), pady=px(3))
        pill.place(x=px(BASE_W - 28), y=px(24), anchor="ne")
        self.lang_btns = {}
        for code, text in (("en", "EN"), ("ne", "नेपाली")):
            b = tk.Label(pill, text=text, font=fnt(14, "bold"), padx=px(14), pady=px(5), cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, c=code: self.set_lang(c))
            self.lang_btns[code] = b

        self.bind("<Return>", lambda e: None if any(v.active for v in (self.home, self.join, self.drv, self.adm)) else self.current.submit())
        self.set_lang("en")
        self.go(LoginScreen)

    def t(self, key):
        return T[key][NE]

    def set_role(self, role):
        self.role = role
        for bar in self.bars:
            bar.draw()

    def set_lang(self, lang):
        global NE
        NE = lang == "ne"
        self.title(self.t("window"))
        self.hero.retext(self)
        for screen in self.screens.values():
            screen.retext()
        self.home.retext()
        self.join.retext()
        self.drv.retext()
        self.adm.retext()
        self.drive_chip.config(text=self.t("drive_chip"))
        for code, b in self.lang_btns.items():
            b.config(bg=CRIMSON if code == lang else "#F1E5CF", fg="white" if code == lang else INK)

    def go(self, cls, *args):
        """Show a screen (class), passing any arguments to its on_show()."""
        if self.current:
            self.current.on_hide()
        for s in self.screens.values():
            s.pack_forget()
        screen = self.current = self.screens[cls]
        screen.on_show(*args)
        screen.pack(fill="both", expand=True, padx=px(90), pady=(px(78), 0))
        if screen.back:
            self.back_btn.place(x=px(HERO_W + 26), y=px(14))
        else:
            self.back_btn.place_forget()
        if screen.first:
            screen.first.focus_set()

    def done(self, key, action, **fmt):
        self.go(DoneScreen, key, action, fmt)

    def signed_in(self, acc):
        self.done("ok_login", lambda: self.open_home(acc), role=acc.role, who=acc.label)

    def open_home(self, acc):
        if acc.role == "customer":
            return self.show_home(acc)
        if acc.role == "admin":
            return self.show_dash(self.adm, acc)
        if acc.status in ("approved", "pending"):          # applicants can sign in; they just can't go online yet
            return self.show_dash(self.drv, acc)
        messagebox.showinfo(self.t("window"), self.t("drv_" + acc.status))      # pending / rejected / suspended

    def switch(self, role):
        """Demo shortcut: hop to another role's home, keeping everyone's session and rides as they are."""
        for v in (self.home, self.drv, self.adm):
            v.menu = False
            if v.active:
                v.suspend() if v is self.home else v.hide()
        self.open_home(self.auth.find(role, {"customer": "9800000001", "driver": "9800000002", "admin": "admin"}[role]))

    def show_dash(self, view, acc):
        self.hero.place_forget()
        self.panel.place_forget()
        self.back_btn.place_forget()
        view.show(acc)
        self.lang_pill.lift()

    def show_home(self, acc):
        self.hero.place_forget()
        self.panel.place_forget()
        self.back_btn.place_forget()
        self.home.show(acc)
        self.lang_pill.lift()

    def show_join(self, from_home=False):
        if from_home:
            self.home.suspend()
        self.hero.place_forget()
        self.panel.place_forget()
        self.back_btn.place_forget()
        self.join.show(from_home)
        self.lang_pill.lift()

    def join_otp(self, challenge):                        # confirm the applicant's phone on the normal code screen
        self.join.hide()
        self.hero.place(x=0, y=0)
        self.panel.place(**self.panel_geo)
        self.go(OtpScreen, challenge)

    def join_done(self, acc):
        self.hero.place_forget()
        self.panel.place_forget()
        self.back_btn.place_forget()
        self.join.show_sent(acc)
        self.lang_pill.lift()

    def close_join(self, phone=None):
        """Leave the application: back to the customer home it was opened from, or to the sign-in page."""
        resume = self.join.from_home and not phone
        self.join.hide()
        if resume:
            self.home.resume()
            self.lang_pill.lift()
            return
        self.home.hide()
        self.hero.place(x=0, y=0)
        self.panel.place(**self.panel_geo)
        self.set_role("driver" if phone else "customer")
        self.go(LoginScreen, phone or "")

    def logout(self):
        for view in (self.home, self.join, self.drv, self.adm):
            view.hide()
        self.hero.place(x=0, y=0)
        self.panel.place(**self.panel_geo)
        self.set_role("customer")
        self.go(LoginScreen)


if __name__ == "__main__":
    App(full="--full" in sys.argv).mainloop()
