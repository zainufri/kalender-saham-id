#!/usr/bin/env python3
"""Kalender RUPS/RUPST/RUPSLB dari halaman Panggilan & Pemberitahuan Rapat KSEI.
Tanggal, jam, tempat, dan agenda diambil dari PDF lampiran.

Halaman KSEI hanya menampilkan beberapa entri terbaru, jadi hasil parse disimpan
di rups-cache.json. Cache terbitan sebelumnya diunduh dari RUPS_CACHE_URL (jika ada)
supaya event yang sudah lewat dari daftar tidak hilang dari kalender.

Env opsional: OUT_DIR (site), KEEP_DAYS (30), RUPS_CACHE_URL
"""
import datetime as dt
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request

import generate_ca as g

OUT_DIR = os.environ.get("OUT_DIR", "site")
KEEP_DAYS = int(os.environ.get("KEEP_DAYS", "30"))
CACHE_URL = os.environ.get("RUPS_CACHE_URL", "")
CACHE_FILE = os.path.join(OUT_DIR, "rups-cache.json")
PAGES = ["meeting-convocation", "meeting-announcement"]  # Panggilan (pasti) dan Pemberitahuan (rencana)
WIB = dt.timedelta(hours=7)
NOTE = g.NOTE + " Jam rapat sesuai PDF; diasumsikan WIB."


def fetch(url, retries=3):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=g.HEADERS)
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def d8(s):
    d, m, y = s.split(".")
    return dt.date(int(y), int(m), int(d))


def parse_meeting(text):
    """Ambil rincian rapat dari teks PDF. Mengembalikan dict atau None."""
    t = re.sub(r"\s+", " ", text)
    planned = False
    m = re.search(r"Tanggal\s*:\s*(\d{2}\.\d{2}\.\d{4})\s*Waktu\s*:\s*(\d{1,2})[:.](\d{2})", t)
    if not m:
        m = re.search(r"diadakan pada tanggal (\d{2}\.\d{2}\.\d{4}),?\s*pukul\s*(\d{1,2})[:.](\d{2})", t)
        planned = True
    if not m:
        return None
    code = re.search(r"\(([A-Z]{4})\d+\)", t)  # contoh "(RLCO1)": 4 huruf kode + nomor urut
    place = re.search(r"Tempat\s*:\s*(.*?)\s*Dengan mata acara", t)
    agenda = re.search(r"mata acara Rapat sebagai berikut:\s*(.*?)\s*Catatan:", t)
    rec = re.search(r"Daftar Pemegang Saham[^.]*?Bursa Efek tanggal (\d{2}\.\d{2}\.\d{4})", t)
    items = [a.strip() for a in re.split(r"\s(?=\d{1,2}\.\s)", agenda.group(1))] if agenda else []
    return {
        "planned": planned,
        "code": code.group(1) if code else "",
        "date": d8(m.group(1)).isoformat(),
        "time": f"{int(m.group(2)):02d}:{m.group(3)}",
        "place": place.group(1).strip() if place else "",
        "agenda": items,
        "recording": d8(rec.group(1)).isoformat() if rec else "",
    }


def load_cache():
    data = None
    if os.path.exists(CACHE_FILE):
        data = open(CACHE_FILE, encoding="utf-8").read()
    elif CACHE_URL:
        try:
            data = fetch(CACHE_URL).decode("utf-8")
        except Exception as e:
            print("Cache lama tidak tersedia:", e)
    try:
        return json.loads(data)["records"] if data else {}
    except Exception as e:
        print("Cache rusak, mulai dari kosong:", e)
        return {}


def collect(records):
    from pypdf import PdfReader

    seen_files = {r["file"] for r in records.values()}
    new = 0
    for page in PAGES:
        url = f"{g.BASE}/publications/corporate-action-schedules/{page}"
        try:
            html = fetch(url).decode("utf-8", "replace")
        except Exception as e:
            print(f"Gagal halaman {page}: {e}")
            continue
        rows = re.findall(r"(?is)<tr.*?</tr>", html)[1:]
        print(f"{page}: {len(rows)} baris")
        for row in rows:
            href = re.search(r'(?i)href="([^"]*[?&]file=([^"&]+)[^"]*)"', row)
            cells = [g.clean(re.sub(r"<[^>]+>", " ", c)) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
            if not href or len(cells) < 2:
                continue
            file_id = href.group(2)
            if file_id in seen_files:
                continue
            title = cells[1]
            tm = re.search(r"\((RUPS\w*|RUPO\w*)\)\s*(.+)$", title)
            rtype, issuer = (tm.group(1), tm.group(2)) if tm else ("RUPS", title)
            pdf_url = urllib.parse.urljoin(url, href.group(1).replace(" ", "%20"))
            try:
                reader = PdfReader(io.BytesIO(fetch(pdf_url)))
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:2])
            except Exception as e:
                print(f"  gagal PDF {title}: {e}")
                continue
            time.sleep(0.3)
            info = parse_meeting(text)
            if not info:
                print(f"  tanggal rapat tidak ditemukan: {title}")
                continue
            key = f"{g.slug(info['code'] or issuer)}-{g.slug(rtype)}-{info['date']}-{'p' if info['planned'] else 'c'}"
            records[key] = {**info, "key": key, "file": file_id, "page": page, "issuer": issuer,
                            "rtype": rtype, "url": pdf_url}
            seen_files.add(file_id)
            new += 1
            print(f"  + {info['code'] or issuer} {rtype} {info['date']} {info['time']}")
    return new


def tidy(records):
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    confirmed = {(g.slug(r["issuer"]), r["rtype"], r["date"]) for r in records.values() if not r["planned"]}
    out = {}
    for k, r in records.items():
        if r["date"] < cutoff:
            continue
        if r["planned"] and (g.slug(r["issuer"]), r["rtype"], r["date"]) in confirmed:
            continue  # Panggilan menggantikan Pemberitahuan untuk rapat yang sama
        out[k] = r
    return out


def to_events(records):
    events = []
    for r in records.values():
        who = r["code"] or r["issuer"]
        status = "Rencana (Pemberitahuan)" if r["planned"] else "Pasti (Panggilan)"
        d = dt.date.fromisoformat(r["date"])
        hh, mm = map(int, r["time"].split(":"))
        start = dt.datetime(d.year, d.month, d.day, hh, mm) - WIB
        agenda = ["Mata acara:"] + [f"  {a}" for a in r["agenda"]] if r["agenda"] else []
        desc = "\n".join(
            [r["issuer"], f"Jenis: {r['rtype']}", f"Status: {status}", f"Waktu: {r['date']} {r['time']} WIB"]
            + ([f"Tempat: {r['place']}"] if r["place"] else [])
            + ([f"Recording date: {r['recording']}"] if r["recording"] else [])
            + [""] + agenda + ["", f"PDF: {r['url']}", "", NOTE]
        )[:1900]
        events.append({
            "kind": "rups", "group": "rups", "uid": f"rups-{r['key']}", "date": d,
            "start_utc": start, "summary": f"[{r['rtype']}] {who}" + (" (rencana)" if r["planned"] else ""),
            "description": desc,
        })
        if r["recording"]:
            rd = dt.date.fromisoformat(r["recording"])
            events.append({
                "kind": "rups", "group": "rups", "uid": f"rups-rec-{r['key']}", "date": rd,
                "summary": f"[Recording Date {r['rtype']}] {who}",
                "description": f"{r['issuer']}\nPemegang saham tercatat pada penutupan perdagangan tanggal ini berhak hadir di {r['rtype']} tanggal {d:%d-%m-%Y}.\n\n{g.NOTE}",
            })
    events.sort(key=lambda e: (e["date"], e["summary"]))
    return events


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    records = load_cache()
    print(f"{len(records)} rapat dari cache")
    new = collect(records)
    records = tidy(records)
    events = to_events(records)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(), "records": records}, f, ensure_ascii=False, indent=1)
    path = os.path.join(OUT_DIR, "corporate-action-id-rups.ics")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(g.build_ics(events, "RUPS Saham (KSEI)"))
    print(f"{new} baru, {len(records)} rapat, {len(events)} event -> {path}")


if __name__ == "__main__":
    main()
