"""Taxi Booking System - text menu.  Run:  python taxi_cli.py [data-folder]
Customers register, book, update, view and cancel. Drivers see their trips. Administrators see every booking and assign drivers.
All data is kept in text files (see taxi_core.py) so it is saved when you quit and reloaded next time."""
import os
import sys
from getpass import getpass

from taxi_core import TaxiError, TaxiSystem

HERE = os.path.dirname(os.path.abspath(__file__))


def ask(prompt, secret=False):
    return (getpass(prompt) if secret else input(prompt)).strip()


def menu(title, options, back="Back"):
    """Show a numbered menu until the person picks 0. `options` is a list of (label, function)."""
    while True:
        print(f"\n=== {title} ===")
        for i, (label, _) in enumerate(options, 1):
            print(f"  {i}. {label}")
        print(f"  0. {back}")
        choice = ask("Choose: ")
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            try:
                options[int(choice) - 1][1]()
            except TaxiError as e:                        # every rule the system enforces comes back as a friendly message
                print(f"\n  ! {e}")
        else:
            print("  Please type one of the numbers above.")


def show(rows, headers):
    """Print a simple aligned table."""
    if not rows:
        return print("  (nothing to show)")
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  " + "  ".join("{:<%d}" % w for w in widths)
    print(line.format(*headers))
    print("  " + "  ".join("-" * w for w in widths))
    for r in rows:
        print(line.format(*map(str, r)))


class Cli:
    def __init__(self, system):
        self.sys = system

    # -- the same login routine serves all three roles
    def login(self, role, next_menu):
        ident = ask({"customer": "Phone number: ", "driver": "Driver phone number: ", "admin": "Username: "}[role])
        user = self.sys.login(role, ident, ask("Password: ", secret=True))
        print(f"\nWelcome, {user.name}!")
        next_menu(user)

    def booking_rows(self, bookings, who=False):
        rows = []
        for b in bookings:
            drv = self.sys.driver_of(b.id)
            row = [b.id, f"{b.pickup} -> {b.dropoff}", f"{b.date} {b.time}", b.status, drv.name if drv else "not assigned"]
            rows.append(([self.sys.customers[b.customer].name] if who else []) + row)
        return rows

    HEAD = ["ID", "Trip", "When", "Status", "Driver"]

    # -- customer
    def register(self):
        print("\nRegister a new customer")
        c = self.sys.register_customer(ask("Full name: "), ask("Address: "), ask("Phone number: "), ask("Email: "),
                                       ask("Password (6+ characters): ", secret=True))
        print(f"\n  Registered! You can now log in with {c.ident}.")

    def customer_menu(self, user):
        me = user.ident

        def book():
            print("\nBook a taxi")
            b = self.sys.book(me, ask("Pickup location: "), ask("Drop-off location: "), ask("Date (YYYY-MM-DD): "), ask("Time (HH:MM): "))
            print(f"\n  Booked! Your booking number is {b.id}. An administrator will assign a driver.")

        def view():
            show(self.booking_rows(self.sys.customer_bookings(me)), self.HEAD)

        def update():
            view()
            bid = ask("\nBooking to update: ")
            print("  Press Enter to keep the current value.")
            b = self.sys.update_booking(bid, me, ask("New pickup: "), ask("New drop-off: "), ask("New date: "), ask("New time: "))
            print(f"\n  Updated booking {b.id}.")
            if not self.sys.driver_of(b.id):
                print("  (It has no driver yet - an administrator will assign one.)")

        def cancel():
            view()
            b = self.sys.cancel(ask("\nBooking to cancel: "), me)
            print(f"\n  Booking {b.id} cancelled.")

        menu(f"Customer - {user.name}", [("Book a taxi", book), ("View my bookings", view),
                                         ("Update a booking", update), ("Cancel a booking", cancel)])

    # -- driver
    def driver_menu(self, user):
        def trips():
            rows = [[b.id, self.sys.customers[b.customer].name, f"{b.pickup} -> {b.dropoff}", f"{b.date} {b.time}"]
                    for b in self.sys.driver_trips(user.ident)]
            show(rows, ["ID", "Customer", "Trip", "When"])

        menu(f"Driver - {user.name} ({user.plate})", [("View my upcoming trips", trips)])

    # -- administrator
    def admin_menu(self, user):
        def view():
            show(self.booking_rows(self.sys.all_bookings(), who=True), ["Customer"] + self.HEAD)

        def assign():
            view()
            b = self.sys._find(ask("\nBooking to assign: "))
            free = self.sys.free_drivers(b)
            print("\n  Drivers free at that time: " + (", ".join(f"{d.name} ({d.ident})" for d in free) or "none"))
            self.sys.assign(b.id, ask("Driver phone number: "))
            print(f"\n  Booking {b.id} assigned to {self.sys.driver_of(b.id).name}.")

        menu(f"Administrator - {user.name}", [("View all bookings", view), ("Assign a driver to a booking", assign)])

    def run(self):
        print("\n  TAXI BOOKING SYSTEM  (Yatra Mandu)")
        menu("Main menu", [("Customer: register", self.register),
                           ("Customer: log in", lambda: self.login("customer", self.customer_menu)),
                           ("Driver: log in", lambda: self.login("driver", self.driver_menu)),
                           ("Administrator: log in", lambda: self.login("admin", self.admin_menu))], back="Exit")
        self.sys.save()
        print("\nGoodbye! Your data has been saved.")


def main(folder=None):
    Cli(TaxiSystem(folder or os.environ.get("YATRA_DATA") or os.path.join(HERE, "taxi_data"))).run()


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else None)
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
