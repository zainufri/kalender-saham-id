"""Pengintai RUPS: cari tanggal rapat sebenarnya di PDF lampiran daftar RUPS."""
import io
import os
import re
import urllib.parse
import urllib.request

BASE = "https://web.ksei.co.id"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; kalender-saham-id/0.1)", "Accept": "*/*"}
OUT = "discovery3"
os.makedirs(OUT, exist_ok=True)


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def probe(page, n=2):
    url = f"{BASE}/publications/corporate-action-schedules/{page}"
    print(f"\n########## {page}")
    html = fetch(url).decode("utf-8", "replace")
    rows = re.findall(r"(?is)<tr.*?</tr>", html)
    print(f"{len(rows)} baris <tr>")
    for row in rows[1:1 + n]:
        print("\nBARIS MENTAH:", re.sub(r"\s+", " ", row)[:700])
        m = re.search(r'(?i)href="([^"]+\.pdf[^"]*)"', row) or re.search(r'(?i)href="([^"]*[?&]file=[^"]*)"', row)
        if not m:
            print("-> tidak ada tautan PDF di baris ini")
            continue
        pdf_url = urllib.parse.urljoin(url, m.group(1).replace(" ", "%20"))
        print("PDF:", pdf_url)
        try:
            data = fetch(pdf_url)
            name = re.sub(r"[^A-Za-z0-9.]+", "_", pdf_url.split("/")[-1])[:60]
            with open(f"{OUT}/{page}_{name}", "wb") as f:
                f.write(data)
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((pg.extract_text() or "") for pg in reader.pages[:3])
            print(f"halaman={len(reader.pages)} panjang_teks={len(text)}")
            hits = [l.strip() for l in text.splitlines() if re.search(r"(?i)\b(hari|tanggal|waktu|pukul|tempat|agenda)\b", l)]
            print("BARIS PENTING:", hits[:15])
            print("TANGGAL RAPAT:", re.findall(r"(?i)(\d{1,2}[./ ]\w+[./ ]\d{4}),?\s*(?:pukul|jam)?\s*(\d{1,2}[:.]\d{2})", text)[:6])
            print("AWAL TEKS:", re.sub(r"\s+", " ", text)[:3000])
        except Exception as e:
            print("GAGAL PDF:", e)


for pg in ["meeting-convocation", "meeting-announcement"]:
    try:
        probe(pg)
    except Exception as e:
        print("GAGAL halaman", pg, e)
