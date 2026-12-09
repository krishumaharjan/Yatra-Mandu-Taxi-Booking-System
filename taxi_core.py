"""Taxi Booking System - core.  Data model, text-file storage and every business rule.

No screens in here: the text menu (taxi_cli.py) and the Tkinter app (yatra_mandu.py) both call this one module,
so a booking made in either shows up in the other.  Data lives in plain text files, one record per line:

    customers.txt     phone | name | address | email | salt | password-hash
    drivers.txt       phone | name | plate | city | status | salt | password-hash
    admins.txt        username | name | salt | password-hash
    bookings.txt      id | customer phone | pickup | drop-off | date | time | status | created
    assignments.txt   booking id | driver phone
"""
import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import ClassVar

TRIP_MINUTES = 60                     # abstraction: every trip keeps its driver busy for one hour
SEP = "|"
STAMP = "%Y-%m-%d %H:%M"


class TaxiError(Exception):
    """A rule was broken. The message is written for the person using the system."""


def clean(value):
    """Keep a field storable on one line: no separators, no line breaks, no stray spaces."""
    return re.sub(r"[|\r\n]+", " ", str(value)).strip()


# ----------------------------------------------------------------------------------------------- passwords
def make_hash(password, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex(), hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000).hex()


def check_hash(password, salt, digest):
    return bool(digest) and hmac.compare_digest(make_hash(password, bytes.fromhex(salt))[1], digest)


# ----------------------------------------------------------------------------------------------- people
@dataclass
class User:
    """Everything customers, drivers and administrators have in common (so login is written once)."""
    ROLE: ClassVar[str] = ""
    ident: str                        # phone number, or the username for an administrator
    name: str
    salt: str = ""
    digest: str = ""

    def set_password(self, password):
        self.salt, self.digest = make_hash(password)

    def check(self, password):
        return check_hash(password, self.salt, self.digest)


@dataclass
class Customer(User):
    ROLE: ClassVar[str] = "customer"
    address: str = ""
    email: str = ""

    def to_row(self):
        return [self.ident, self.name, self.address, self.email, self.salt, self.digest]

    @classmethod
    def from_row(cls, r):
        return cls(r[0], r[1], r[4], r[5], r[2], r[3])


@dataclass
class Driver(User):
    ROLE: ClassVar[str] = "driver"
    plate: str = ""
    city: str = ""
    status: str = "approved"          # pending, approved, rejected, suspended

    def to_row(self):
        return [self.ident, self.name, self.plate, self.city, self.status, self.salt, self.digest]

    @classmethod
    def from_row(cls, r):
        return cls(r[0], r[1], r[5], r[6], r[2], r[3], r[4])


@dataclass
class Admin(User):
    ROLE: ClassVar[str] = "admin"

    def to_row(self):
        return [self.ident, self.name, self.salt, self.digest]

    @classmethod
    def from_row(cls, r):
        return cls(r[0], r[1], r[2], r[3])


# ----------------------------------------------------------------------------------------------- trips
@dataclass
class Booking:
    id: str
    customer: str                     # the customer's phone number
    pickup: str
    dropoff: str
    date: str                         # YYYY-MM-DD
    time: str                         # HH:MM
    status: str = "booked"            # booked or cancelled
    created: str = ""

    @property
    def start(self):
        return datetime.strptime(f"{self.date} {self.time}", STAMP)

    @property
    def end(self):
        return self.start + timedelta(minutes=TRIP_MINUTES)

    def overlaps(self, other):
        """Two trips clash when each starts before the other ends."""
        return self.start < other.end and other.start < self.end

    def to_row(self):
        return [self.id, self.customer, self.pickup, self.dropoff, self.date, self.time, self.status, self.created]

    @classmethod
    def from_row(cls, r):
        return cls(*r[:8])


@dataclass
class Assignment:
    booking: str
    driver: str

    def to_row(self):
        return [self.booking, self.driver]

    @classmethod
    def from_row(cls, r):
        return cls(r[0], r[1])


# ----------------------------------------------------------------------------------------------- storage
class TextTable:
    """One text file = one table. Every record type is stored the same way, so load/save is written once."""

    def __init__(self, path, record):
        self.path, self.record = path, record

    def load(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [self.record.from_row(line.rstrip("\n").split(SEP)) for line in f if line.strip() and not line.startswith("#")]

    def save(self, records):
        tmp = self.path + ".tmp"                       # write a temp file, then swap: a crash never leaves half a file
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(SEP.join(clean(v) for v in rec.to_row()) + "\n" for rec in records)
        os.replace(tmp, self.path)


# ----------------------------------------------------------------------------------------------- validation
def need(ok, message):
    if not ok:
        raise TaxiError(message)


def check_name(v):
    need(re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,59}", v), "Enter a real name (letters only, at least 2).")


def check_phone(v):
    need(re.fullmatch(r"9[78]\d{8}", v), "Phone number must be 10 digits starting with 97 or 98.")


def check_email(v):
    need(re.fullmatch(r"[^@\s|]+@[^@\s|]+\.[A-Za-z]{2,}", v), "Enter a valid email like name@example.com.")


def parse_when(date, time):
    try:
        return datetime.strptime(f"{date} {time}", STAMP)
    except ValueError:
        raise TaxiError("Use the date as YYYY-MM-DD and the time as HH:MM (24-hour).") from None


# ----------------------------------------------------------------------------------------------- the system
class TaxiSystem:
    """All the rules. Every change is saved straight away, and everything is reloaded when the program starts."""

    def __init__(self, folder, now=None):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        names = (("customers", Customer), ("drivers", Driver), ("admins", Admin), ("bookings", Booking), ("assignments", Assignment))
        self.tables = {n: TextTable(os.path.join(folder, n + ".txt"), c) for n, c in names}
        first_run = not os.path.exists(self.tables["customers"].path)
        self.load()
        if first_run:
            self.seed(now or datetime.now())

    # -- load / save
    def load(self):
        t = self.tables
        self.customers = {c.ident: c for c in t["customers"].load()}
        self.drivers = {d.ident: d for d in t["drivers"].load()}
        self.admins = {a.ident: a for a in t["admins"].load()}
        self.bookings = t["bookings"].load()
        self.assigned = {a.booking: a.driver for a in t["assignments"].load()}

    def save(self):
        t = self.tables
        t["customers"].save(self.customers.values())
        t["drivers"].save(self.drivers.values())
        t["admins"].save(self.admins.values())
        t["bookings"].save(self.bookings)
        t["assignments"].save(Assignment(b, d) for b, d in self.assigned.items())

    # -- people (login is the same for all three roles)
    def accounts(self, role):
        return {"customer": self.customers, "driver": self.drivers, "admin": self.admins}[role]

    def login(self, role, ident, password):
        user = self.accounts(role).get(clean(ident))
        if not user or not user.check(password):
            raise TaxiError("Wrong ID or password.")
        return user

    def register_customer(self, name, address, phone, email, password):
        name, address, phone, email = clean(name), clean(address), clean(phone), clean(email)
        check_name(name)
        need(len(address) >= 3, "Enter your address.")
        check_phone(phone)
        check_email(email)
        need(len(password) >= 6, "Password must be at least 6 characters.")
        need(phone not in self.customers, "That phone number is already registered.")
        customer = Customer(phone, name, address=address, email=email)
        customer.set_password(password)
        self.customers[phone] = customer
        self.save()
        return customer

    def add_driver(self, phone, name, plate, city="", status="pending", password=None):
        need(phone not in self.drivers, "That phone number is already a driver.")
        driver = Driver(phone, clean(name), plate=clean(plate), city=clean(city), status=status)
        if password:
            driver.set_password(password)
        self.drivers[phone] = driver
        self.save()
        return driver

    def set_driver_status(self, phone, status):
        self.drivers[phone].status = status
        if status != "approved":                       # a driver who can't drive keeps no future trips
            for bid in [b for b, d in self.assigned.items() if d == phone]:
                del self.assigned[bid]
        self.save()

    def set_password(self, role, ident, password):
        need(len(password) >= 6, "Password must be at least 6 characters.")
        self.accounts(role)[ident].set_password(password)
        self.save()

    # -- bookings
    def _next_id(self):
        return "B%03d" % (1 + max((int(b.id[1:]) for b in self.bookings), default=0))

    def _find(self, booking_id, customer=None):
        b = next((b for b in self.bookings if b.id == booking_id.upper().strip()), None)
        need(b, f"There is no booking {booking_id}.")
        need(customer is None or b.customer == customer, "That booking belongs to someone else.")
        return b

    @staticmethod
    def _check_trip(pickup, dropoff, date, time, now):
        need(pickup and dropoff, "Enter both a pickup and a drop-off location.")
        need(pickup.lower() != dropoff.lower(), "Pickup and drop-off can't be the same place.")
        need(parse_when(date, time) > now, "Pick a date and time in the future.")

    def book(self, customer, pickup, dropoff, date, time, now=None):
        now = now or datetime.now()
        pickup, dropoff, date, time = clean(pickup), clean(dropoff), clean(date), clean(time)
        need(customer in self.customers, "Unknown customer.")
        self._check_trip(pickup, dropoff, date, time, now)
        b = Booking(self._next_id(), customer, pickup, dropoff, date, time, "booked", now.strftime(STAMP))
        self.bookings.append(b)
        self.save()
        return b

    def update_booking(self, booking_id, customer, pickup=None, dropoff=None, date=None, time=None, now=None):
        """Change a booking. If its driver would now clash, the driver is removed and the admin must assign again."""
        now = now or datetime.now()
        b = self._find(booking_id, customer)
        need(b.status == "booked", "A cancelled booking can't be changed.")
        new = (clean(pickup or b.pickup), clean(dropoff or b.dropoff), clean(date or b.date), clean(time or b.time))
        self._check_trip(*new, now)
        b.pickup, b.dropoff, b.date, b.time = new
        driver = self.assigned.get(b.id)
        if driver and self.conflict(b, driver):
            del self.assigned[b.id]
        self.save()
        return b

    def cancel(self, booking_id, customer):
        b = self._find(booking_id, customer)
        need(b.status == "booked", "That booking is already cancelled.")
        b.status = "cancelled"
        self.assigned.pop(b.id, None)                  # the driver is free again
        self.save()
        return b

    def customer_bookings(self, customer):
        return sorted((b for b in self.bookings if b.customer == customer), key=lambda b: b.start)

    def all_bookings(self):
        return sorted(self.bookings, key=lambda b: b.start)

    def driver_of(self, booking_id):
        return self.drivers.get(self.assigned.get(booking_id))

    def driver_trips(self, driver, now=None, upcoming_only=True):
        now = now or datetime.now()
        trips = [b for b in self.bookings if self.assigned.get(b.id) == driver and b.status == "booked"
                 and (not upcoming_only or b.end > now)]
        return sorted(trips, key=lambda b: b.start)

    # -- assigning drivers: the no-overlap rule
    def conflict(self, booking, driver):
        """The first other booking this driver already has that clashes with `booking`, or None."""
        return next((o for o in self.driver_trips(driver, upcoming_only=False) if o.id != booking.id and o.overlaps(booking)), None)

    def assign(self, booking_id, driver):
        b = self._find(booking_id)
        need(b.status == "booked", "A cancelled booking can't be assigned.")
        need(driver in self.drivers and self.drivers[driver].status == "approved", "Choose an approved driver.")
        clash = self.conflict(b, driver)
        if clash:
            raise TaxiError(f"{self.drivers[driver].name} already has booking {clash.id} on {clash.date} at {clash.time} "
                            f"(each trip blocks {TRIP_MINUTES} minutes).")
        self.assigned[b.id] = driver
        self.save()
        return b

    def free_drivers(self, booking):
        return [d for d in self.drivers.values() if d.status == "approved" and not self.conflict(booking, d.ident)]

    # -- demo data for a brand-new install
    def seed(self, now):
        for ident, name, address, email in (("9800000001", "Aarav Sharma", "Thamel, Kathmandu", "aarav@example.com"),
                                            ("9811000001", "Anita Shrestha", "Jawalakhel, Lalitpur", "anita@example.com"),
                                            ("9811000002", "Bikash Tamang", "Baneshwor, Kathmandu", "bikash@example.com")):
            self.customers[ident] = Customer(ident, name, address=address, email=email)
            self.customers[ident].set_password("yatra123")
        for ident, name, plate, city, status in (("9800000002", "Ram Bahadur", "Ba 1 Cha 1234", "c_ktm", "approved"),
                                                 ("9811000005", "Suman Thapa", "Ba 2 Cha 5566", "c_ktm", "approved"),
                                                 ("9811000003", "Sunita Rai", "Ba 4 Pa 1020", "c_ltp", "pending"),
                                                 ("9811000004", "Kiran Magar", "Ba 3 Kha 9011", "c_bkt", "pending")):
            self.drivers[ident] = Driver(ident, name, plate=plate, city=city, status=status)
            self.drivers[ident].set_password("drive123")
        self.admins["admin"] = Admin("admin", "Demo admin")
        self.admins["admin"].set_password("Yatra@123")
        d = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        for who, a, b, t in (("9800000001", "Thamel", "Patan", "09:00"), ("9811000001", "Baneshwor", "Airport (TIA)", "09:30"),
                             ("9811000002", "Boudhanath", "Thamel", "14:00")):
            self.bookings.append(Booking(self._next_id(), who, a, b, d, t, "booked", now.strftime(STAMP)))
        self.assigned["B001"] = "9800000002"           # B002 clashes with B001, so Ram can't take it: a ready-made demo
        self.save()
