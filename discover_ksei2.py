"""Pengintai tahap 2: ambil rincian event dari endpoint kalender KSEI dan
halaman daftar RUPS. Tidak butuh browser, cukup Python biasa."""
import datetime as dt
import json
import os
import re
import urllib.request

BASE = "https://web.ksei.co.id"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; kalender-saham-id/0.1)",
    "Accept": "*/*",
}
OUT = "discovery2"
os.makedirs(OUT, exist_ok=True)
saved = 0


def get(path):
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read().decode("utf-8", "replace")


def strip_html(html):
    html = re.sub(r"(?is)<(script|style).*?</\1>", "", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html).strip()


def tables_text(html):
    return [strip_html(t) for t in re.findall(r"(?is)<table.*?</table>", html)]


def save(name, body):
    global saved
    saved += 1
    with open(f"{OUT}/{saved:02d}_{name}", "w", encoding="utf-8") as f:
        f.write(body)


def show(title, path, kind="raw", limit=1500):
    print(f"\n##### {title}: {path}")
    try:
        status, ctype, body = get(path)
    except Exception as e:  # noqa: BLE001
        print("GAGAL:", e)
        return None
    print(f"status={status} type={ctype} panjang={len(body)}")
    save(re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_")[:80] + ".txt", body)
    if kind == "tables":
        tabs = tables_text(body)
        print(f"{len(tabs)} tabel ditemukan")
        for t in tabs[:2]:
            print("TABEL:", t[:limit])
    else:
        print(body[:limit])
    return body


def main():
    today = dt.date.today()
    months = [(today.month, today.year)]
    nxt = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    months.append((nxt.month, nxt.year))

    detail_paths = []
    for m, y in months:
        body = show("Kalender bulanan", f"/ksei_calendar/get_json/event-{m}-{y}-all.json", limit=300)
        if not body:
            continue
        try:
            data = json.loads(body)["data"]
        except Exception as e:  # noqa: BLE001
            print("Gagal parse JSON:", e)
            continue
        for group in data:
            for ev in group.get("events", [])[:2]:
                detail_paths.append(ev["description"])

    seen = set()
    for p in detail_paths[:12]:
        if p in seen:
            continue
        seen.add(p)
        show("Rincian event", p)

    for name in ["rups-rupo", "meeting-announcement", "meeting-convocation", "cash-dividend"]:
        show(f"Halaman {name}", f"/publications/corporate-action-schedules/{name}", kind="tables")

    print(f"\nSelesai. {saved} file tersimpan di {OUT}/")


if __name__ == "__main__":
    main()
