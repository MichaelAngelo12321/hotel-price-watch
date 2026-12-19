#!/usr/bin/env python3
"""Pilnuje ceny jednej oferty w hotelu (system rezerwacji Profitroom)
i wysyła powiadomienie na telefon przez ntfy, gdy cena się zmieni.

Bez zewnętrznych bibliotek: wystarczy Python 3.9+.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# ---- Co pilnujemy -----------------------------------------------------------
HOTEL = "seasideparkhotel"            # Seaside Park Hotel, Kołobrzeg
OFFER_ID = 454120                     # Ferie Zimowe | FIRST MINUTE | dłużej = taniej nawet 20% | parking w cenie
ROOM_ID = 75517                       # DELUXE DOUBLE
CHECK_IN = "2027-02-01"
CHECK_OUT = "2027-02-05"
ADULTS = 2
CHILDREN_AGES = [10]
THRESHOLD_PLN = float(os.environ.get("THRESHOLD_PLN", "10"))  # mniejsze wahania ignorujemy
FAILS_BEFORE_ALERT = 8                # ok. 2 godziny przy sprawdzaniu co 15 minut

# ---- Gdzie wysyłamy ---------------------------------------------------------
NTFY_SERVER = os.environ.get("NTFY_SERVER", "https://ntfy.sh")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")
STATE_FILE = Path(os.environ.get("STATE_FILE", Path(__file__).with_name("state.json")))

API_URL = f"https://booking.profitroom.com/api/{HOTEL}/availability"
CHILD_AGE_GROUPS = [(0, 6), (7, 12)]  # grupy wiekowe dzieci w tym hotelu (od 13 lat liczy się jak dorosły)


def booking_url():
    """Link z powiadomienia: od razu ta oferta, z wyróżnionym pokojem, datami i dzieckiem."""
    params = [("check-in", CHECK_IN), ("check-out", CHECK_OUT), ("r1_adults", ADULTS)]
    for lo, hi in CHILD_AGE_GROUPS:
        count = sum(lo <= age <= hi for age in CHILDREN_AGES)
        if count:
            params.append((f"r1_child{lo}-{hi}", count))
    params += [("currency", "PLN"), ("offer-id", OFFER_ID), ("room-id", ROOM_ID)]
    return (f"https://booking.profitroom.com/pl/{HOTEL}/pricelist/offers/{OFFER_ID}?"
            + urllib.parse.urlencode(params))


BOOKING_URL = booking_url()
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def zl(amount):
    """3153.6 -> '3 153,60 zł'"""
    if amount is None:
        return "-"
    s = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} zł"


def fetch_availability():
    params = [("checkIn", CHECK_IN), ("checkOut", CHECK_OUT), ("occupancy[0][adults]", str(ADULTS))]
    params += [("occupancy[0][children][]", str(age)) for age in CHILDREN_AGES]
    url = API_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Nie udało się pobrać cen: {last_err}")


def find_price(data):
    """Zwraca (cena, cena_przed_obniżką, cena_z_newsletterem) albo None, gdy oferty/pokoju brak."""
    for group in data:
        for item in group.get("proposals", []):
            p = item.get("proposal", {})
            if p.get("OfferID") == OFFER_ID and p.get("RoomID") == ROOM_ID:
                amount = lambda key: (p.get(key) or {}).get("amount")
                return amount("price"), amount("originalPrice"), amount("simulatedPrice")
    return None


def notify(title, message, priority="default", tags=None):
    payload = {"topic": NTFY_TOPIC, "title": title, "message": message,
               "priority": {"default": 3, "high": 4, "max": 5}[priority],
               "click": BOOKING_URL}
    if tags:
        payload["tags"] = tags
    print(f"[powiadomienie] {title}\n{message}")
    if not NTFY_TOPIC:
        print("(brak NTFY_TOPIC - nic nie wysyłam)")
        return
    req = urllib.request.Request(NTFY_SERVER.rstrip("/"), data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def price_lines(price, original, newsletter):
    lines = [f"Cena: {zl(price)}"]
    if newsletter:
        lines.append(f"Z rabatem za newsletter: {zl(newsletter)}")
    if original:
        lines.append(f"Cena regularna: {zl(original)}")
    lines.append(f"Deluxe Double, {CHECK_IN[8:10]}.{CHECK_IN[5:7]}–{CHECK_OUT[8:10]}.{CHECK_OUT[5:7]}, "
                 f"{ADULTS} dorosłych + dziecko {', '.join(map(str, CHILDREN_AGES))} lat")
    return "\n".join(lines)


def main():
    today = dt.date.today()
    if today >= dt.date.fromisoformat(CHECK_IN):
        print("Termin przyjazdu minął - koniec pilnowania.")
        return 0

    state = load_state()
    old = dict(state)

    try:
        data = fetch_availability()
    except RuntimeError as e:
        print(e)
        state["fail_count"] = state.get("fail_count", 0) + 1
        save_state(state)
        # Raz po ~2 godzinach błędów kończymy z błędem, żeby GitHub wysłał maila właścicielowi repo.
        return 1 if state["fail_count"] == FAILS_BEFORE_ALERT else 0

    state["fail_count"] = 0
    found = find_price(data)

    if found is None:
        if old.get("available", True):
            notify("Oferta niedostępna", "Seaside Park: oferta Ferie Zimowe FIRST MINUTE w pokoju Deluxe Double "
                   "na 01–05.02 zniknęła (wyprzedana albo zdjęta). Dam znać, jeśli wróci.", tags=["warning"])
        state["available"] = False
        save_state(state)
        return 0

    price, original, newsletter = found
    last = old.get("price")

    if os.environ.get("TEST_NOTIFY") == "true":
        notify("Test – powiadomienia działają", price_lines(price, original, newsletter), tags=["white_check_mark"])

    if NTFY_TOPIC and not old.get("start_sent"):
        # Pierwsze uruchomienie z ustawionym tematem: potwierdzenie, że powiadomienia działają.
        notify("Pilnuję ceny – Seaside Park", "Start monitoringu. Dam znać, gdy cena się zmieni.\n\n"
               + price_lines(price, original, newsletter), tags=["eyes"])
        state["start_sent"] = True
        if last is None:
            last = price
            state.update({"available": True, "price": price, "original_price": original,
                          "newsletter_price": newsletter})

    if last is None:
        notify("Pilnuję ceny – Seaside Park", "Start monitoringu. Dam znać, gdy cena się zmieni.\n\n"
               + price_lines(price, original, newsletter), tags=["eyes"])
    elif not old.get("available", True):
        notify("Oferta znów dostępna!", price_lines(price, original, newsletter), priority="high", tags=["tada"])
    elif price <= last - THRESHOLD_PLN:
        notify(f"CENA SPADŁA o {zl(last - price)}!",
               price_lines(price, original, newsletter) + f"\n\nPoprzednio: {zl(last)}",
               priority="max", tags=["chart_with_downwards_trend", "moneybag"])
    elif price >= last + THRESHOLD_PLN:
        notify(f"Cena wzrosła o {zl(price - last)}",
               price_lines(price, original, newsletter) + f"\n\nPoprzednio: {zl(last)}",
               tags=["chart_with_upwards_trend"])
    else:
        # Drobne wahania (np. 2 zł) ignorujemy i nie przesuwamy punktu odniesienia.
        print(f"Bez istotnej zmiany: {zl(price)} (punkt odniesienia {zl(last)})")
        save_state(state)
        return 0

    state.update({"available": True, "price": price, "original_price": original,
                  "newsletter_price": newsletter})
    if state != old:
        state["changed_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
