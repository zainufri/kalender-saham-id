#!/usr/bin/env python3
"""DRAFT: buat kalender SEMUA corporate action (.ics) dari Kalender KSEI.

Alur: JSON bulanan -> rincian per hari (HTML) -> .ics gabungan + per jenis tanggal
Env opsional: MONTHS_AHEAD (2), DAYS_BACK (7),
              ACTION_FILTER (kosong = semua; contoh "DIVIDEND,RIGHT"),
              OUT (site/corporate-action-id.ics)
"""
import collections
import datetime as dt
import hashlib
import json
import os
import re
import time
import urllib.request
from html.parser import HTMLParser

BASE = "https://web.ksei.co.id"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; kalender-saham-id/0.1)", "Accept": "*/*"}
MONTHS_AHEAD = int(os.environ.get("MONTHS_AHEAD", "2"))
DAYS_BACK = int(os.environ.get("DAYS_BACK", "7"))
ACTION_FILTER = [s.strip().upper() for s in os.environ.get("ACTION_FILTER", "").split(",") if s.strip()]
OUT = os.environ.get("OUT", "site/corporate-action-id.ics")
DEBUG_DIR = "discovery3"
LABELS = {"cum": "Cum Date", "rec": "Record Date", "eff": "Effective Date"}
EQUITY_RE = re.compile(r"^[A-Z]{4}(-[A-Z]+)?$")  # kode saham/HMETD/waran: tanpa angka; obligasi/sukuk memuat angka
NOTE = "Sumber: KSEI (Kalender Corporate Action). Selalu cek keterbukaan informasi resmi BEI/KSEI sebelum mengambil keputusan."


def get(path, retries=3):
    for i in range(retries):
        try:
            req = urllib.request.Request(BASE + path, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


class DetailParser(HTMLParser):
    """Membaca accordion bersarang: primary (jenis tanggal) > secondary (aksi) > last (emiten) > dl."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.titles, self.entries = [], {}, []
        self.cur = None
        self.in_title = self.in_dt = self.in_dd = False
        self.in_dl = 0
        self.buf = ""
        self.pending_dt = None

    @staticmethod
    def level(cls):
        for name in ("primary", "secondary", "last"):
            if f"accordion--{name}" in cls:
                return name
        return "other"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "section":
            self.stack.append(self.level(cls))
        elif tag == "h2" and "accordion__title" in cls:
            self.in_title, self.buf = True, ""
        elif tag == "dl":
            self.in_dl += 1
        elif tag == "dt" and self.cur is not None:
            self.in_dt, self.buf = True, ""
        elif tag == "dd" and self.cur is not None:
            self.in_dd, self.buf = True, ""

    def handle_data(self, data):
        if self.in_title or self.in_dt or self.in_dd:
            self.buf += data
        if self.in_dl and self.cur is not None:
            self.cur["raw"] += " " + data

    def handle_endtag(self, tag):
        if tag == "h2" and self.in_title:
            self.in_title = False
            text = clean(self.buf)
            lvl = self.stack[-1] if self.stack else "other"
            self.titles[lvl] = text
            if lvl == "last":
                self.cur = {
                    "kind_title": self.titles.get("primary", ""),
                    "action": self.titles.get("secondary", ""),
                    "issuer": text,
                    "fields": [],
                    "raw": "",
                }
                self.entries.append(self.cur)
        elif tag == "dt" and self.in_dt:
            self.in_dt = False
            self.pending_dt = clean(self.buf)
        elif tag == "dd" and self.in_dd:
            self.in_dd = False
            if self.cur is not None:
                self.cur["fields"].append((self.pending_dt or "", clean(self.buf)))
            self.pending_dt = None
        elif tag == "dl":
            self.in_dl = max(0, self.in_dl - 1)
        elif tag == "section" and self.stack:
            lvl = self.stack.pop()
            if lvl == "last":
                if self.cur is not None:
                    self.cur["raw"] = clean(self.cur["raw"])
                self.cur = None
            elif lvl == "secondary":
                self.titles["secondary"] = ""


def esc(t):
    return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def fold(line):
    if len(line.encode("utf-8")) <= 75:
        return line
    out, cur, size = [], "", 0
    for ch in line:
        b = len(ch.encode("utf-8"))
        if size + b > (75 if not out else 74):
            out.append(cur)
            cur, size = ch, b
        else:
            cur += ch
            size += b
    out.append(cur)
    return "\r\n ".join(out)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def build_ics(events, name="Corporate Action Saham (KSEI)"):
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//kalender-saham-id//KSEI//ID",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        f"X-WR-CALNAME:{esc(name)}",
        f"X-WR-CALDESC:{esc(NOTE)}",
        "X-WR-TIMEZONE:Asia/Jakarta",
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H",
    ]
    for ev in events:
        d = ev["date"]
        if ev.get("start_utc"):
            t0 = ev["start_utc"]
            when = [f"DTSTART:{t0:%Y%m%dT%H%M%SZ}", f"DTEND:{t0 + dt.timedelta(hours=2):%Y%m%dT%H%M%SZ}"]
        else:
            when = [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + dt.timedelta(days=1):%Y%m%d}"]
        lines += [
            "BEGIN:VEVENT",
            f"UID:{ev['uid']}@kalender-saham-id",
            f"DTSTAMP:{now}",
            *when,
            f"SUMMARY:{esc(ev['summary'])}",
            f"DESCRIPTION:{esc(ev['description'])}",
            "URL:https://web.ksei.co.id/ksei-calendar",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


def months(n):
    d = dt.date.today().replace(day=1)
    for _ in range(n + 1):
        yield d.month, d.year
        d = (d + dt.timedelta(days=32)).replace(day=1)


def classify(code, sname):
    if EQUITY_RE.match(code):
        return "saham"
    if "WARRANT" in (sname or "").upper():
        return "waran"  # call/put warrant terstruktur
    return "obligasi"


def split_securities(entry):
    """Satu entri emiten bisa memuat beberapa efek (mis. seri obligasi); pecah per efek."""
    groups, cur = [], {}
    for k, v in entry["fields"]:
        if k == "Security Detail" and cur:
            groups.append(cur)
            cur = {}
        cur[k] = v
    if cur:
        groups.append(cur)
    out = []
    for g in groups or [{}]:
        m = re.search(r"Security Code:\s*(\S+)\s*Security Name:\s*(.*)", g.get("Security Detail", ""))
        out.append({
            **entry,
            "code": m.group(1) if m else "",
            "sname": clean(m.group(2)) if m else "",
            "ca_date": g.get("CA Date", ""),
            "ca_desc": g.get("CA Description", ""),
        })
    return out


def tidy_dates(text):
    text = re.sub(r"\s+(?=(?:Cum|Record|Effective|Start|Deadline) Date:)", "\n", text or "")
    return "\n".join(l for l in text.splitlines() if l.strip() and not l.rstrip().endswith(": -"))


def make_event(kind, date, entry):
    label = LABELS.get(kind, kind)
    action = entry["action"].title()
    code = entry.get("code", "")
    who = code or entry["issuer"]
    proxy = entry["action"].upper() == "PROXY VOTING"  # jadwal RUPS/RUPO; Effective Date = tanggal rapat
    if proxy:
        label = {"eff": "Tanggal RUPS", "rec": "Recording Date RUPS"}.get(kind, label)
    lines = [entry["issuer"]]
    if code:
        lines.append(f"Efek: {code} - {entry.get('sname', '')}")
    lines += [f"Jenis aksi: {entry['action']}", f"Jenis tanggal: {label}", ""]
    if entry.get("ca_date") or entry.get("ca_desc"):
        lines += [tidy_dates(entry["ca_date"]), "", f"Keterangan: {entry['ca_desc']}"]
    else:
        lines += [f"{k}: {v}" if k else v for k, v in entry["fields"]] or ([entry["raw"]] if entry["raw"] else [])
    lines += ["", NOTE]
    h = hashlib.md5(entry.get("ca_desc", "").encode("utf-8")).hexdigest()[:6]
    return {
        "kind": kind,
        "group": classify(code, entry.get("sname", "")),
        "uid": f"ksei-{kind}-{date}-{slug(who)}-{slug(entry['action'])}-{h}",
        "date": date,
        "summary": f"[{label}] {who}" if proxy else f"[{label}] {who} - {action}",
        "description": "\n".join(lines),
    }


def main():
    os.makedirs(DEBUG_DIR, exist_ok=True)
    cutoff = dt.date.today() - dt.timedelta(days=DAYS_BACK)
    todo = []
    for m, y in months(MONTHS_AHEAD):
        try:
            data = json.loads(get(f"/ksei_calendar/get_json/event-{m}-{y}-all.json"))["data"]
        except Exception as e:
            print(f"Gagal bulan {m}-{y}: {e}")
            continue
        for g in data:
            for ev in g.get("events", []):
                d = dt.date.fromisoformat(ev["start"])
                kind = ev["description"].rstrip("/").split("/")[-2]
                if d >= cutoff:
                    todo.append((kind, d, ev["description"]))
    print(f"{len(todo)} detail harian akan diambil")

    events, seen = [], set()
    stat_actions, stat_labels, empty_fields = collections.Counter(), collections.Counter(), 0
    dl_samples, sample_actions = [], set()
    desc_samples = {}
    for i, (kind, d, path) in enumerate(todo):
        try:
            body = get(path)
        except Exception as e:
            print(f"Gagal {path}: {e}")
            continue
        time.sleep(0.3)
        p = DetailParser()
        p.feed(body)
        for ent in p.entries:
            stat_actions[(kind, ent["action"])] += 1
            if ACTION_FILTER and not any(f in ent["action"].upper() for f in ACTION_FILTER):
                continue
            if ent["action"] not in sample_actions and len(dl_samples) < 4:
                m = re.search(r"(?is)<dl.*?</dl>", body)
                if m:
                    sample_actions.add(ent["action"])
                    dl_samples.append(f"[{ent['action']}]\n" + m.group(0)[:2000])
            if not ent["fields"]:
                empty_fields += 1
            for k, _ in ent["fields"]:
                stat_labels[k] += 1
            for sub in split_securities(ent):
                desc_samples.setdefault((kind, sub["action"]), f"{sub.get('code')} | {sub.get('ca_date')} | {sub.get('ca_desc')}")
                ev = make_event(kind, d, sub)
                if ev["uid"] in seen:
                    continue
                seen.add(ev["uid"])
                events.append(ev)
    events.sort(key=lambda e: (e["date"], e["summary"]))

    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    base, ext = os.path.splitext(OUT)
    saham = [e for e in events if e["group"] == "saham"]
    obl = [e for e in events if e["group"] == "obligasi"]
    waran = [e for e in events if e["group"] == "waran"]
    outputs = [
        (OUT, events, "Corporate Action Semua Efek (KSEI)"),
        (f"{base}-saham{ext}", saham, "Corporate Action Saham (KSEI)"),
        (f"{base}-obligasi{ext}", obl, "Corporate Action Obligasi & Sukuk (KSEI)"),
        (f"{base}-waran{ext}", waran, "Corporate Action Waran Terstruktur (KSEI)"),
    ]
    for kind, label in LABELS.items():
        sub = [e for e in saham if e["kind"] == kind]
        outputs.append((f"{base}-saham-{kind}{ext}", sub, f"Corporate Action Saham - {label} (KSEI)"))
    for path, evs, name in outputs:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(build_ics(evs, name))
        print(f"{len(evs):5d} event -> {path}")

    print(f"\n=== {len(events)} event corporate action ditulis ===")
    print("Jenis aksi per jenis tanggal:", dict(stat_actions))
    print("Label kolom detail yang ditemukan:", dict(stat_labels))
    print("Entri tanpa kolom dt/dd:", empty_fields)
    for s in dl_samples:
        print("\n--- CONTOH <dl> MENTAH ---\n", s)
    for ev in events[:5]:
        print("\n--- CONTOH EVENT ---")
        print(ev["date"], ev["summary"])
        print(ev["description"])
    print("\n=== CONTOH KETERANGAN PER JENIS AKSI ===")
    for k, v in desc_samples.items():
        print(k, "->", v[:500])
    with open(f"{DEBUG_DIR}/contoh_keterangan.txt", "w", encoding="utf-8") as f:
        f.write("\n\n".join(f"{k}\n{v}" for k, v in desc_samples.items()))
    with open(f"{DEBUG_DIR}/contoh_dl.html", "w", encoding="utf-8") as f:
        f.write("\n\n<!-- ---- -->\n\n".join(dl_samples))


if __name__ == "__main__":
    main()
