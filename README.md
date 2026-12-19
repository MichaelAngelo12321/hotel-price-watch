# Pilnowanie ceny – Seaside Park Hotel

Co 15 minut sprawdza cenę oferty **Ferie Zimowe | FIRST MINUTE** w pokoju **Deluxe Double**
(1–5.02.2027, 2 dorosłych + dziecko 10 lat) i wysyła powiadomienie na telefon przez [ntfy](https://ntfy.sh),
gdy cena zmieni się o co najmniej 10 zł (w dół albo w górę), albo gdy oferta zniknie lub wróci.

## Jak dostawać powiadomienia na telefon

1. Zainstaluj darmową aplikację **ntfy** (Google Play / App Store).
2. Kliknij **+** (Subscribe to topic) i wpisz nazwę tematu, którą dostaniesz ode mnie.
3. Gotowe. Kliknięcie powiadomienia otwiera od razu tę ofertę, z datami, dzieckiem i wyróżnionym pokojem Deluxe Double.

## Ustawienia

- Nazwa tematu ntfy jest w sekrecie repo `NTFY_TOPIC` (Settings → Secrets and variables → Actions).
- Próg zmiany: `THRESHOLD_PLN` w `check_price.py` (domyślnie 10 zł).
- Inna oferta, pokój albo termin: stałe na górze `check_price.py`.
- Ręczne sprawdzenie: zakładka **Actions** → „Sprawdź cenę” → **Run workflow**.
- Po dacie przyjazdu skrypt sam przestaje cokolwiek robić. Żeby wyłączyć wcześniej: Actions → „Sprawdź cenę” → ⋯ → **Disable workflow**.

`state.json` przechowuje ostatnią cenę. Aktualizuje go sam workflow.
