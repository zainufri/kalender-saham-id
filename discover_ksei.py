"""Pengintai sekali jalan: buka halaman KSEI di browser headless dan catat
semua request data (XHR/fetch) + HTML hasil render, supaya format datanya terlihat."""
import json
import os
from playwright.sync_api import sync_playwright

URLS = [
    "https://web.ksei.co.id/ksei-calendar",
    "https://web.ksei.co.id/publications/corporate-action-schedules/rups-rupo",
]
OUT = "discovery"
os.makedirs(OUT, exist_ok=True)
log = []


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="id-ID")

        def on_response(resp):
            req = resp.request
            if req.resource_type not in ("xhr", "fetch"):
                return
            entry = {
                "url": resp.url,
                "method": req.method,
                "status": resp.status,
                "post_data": req.post_data,
            }
            try:
                body = resp.text()
                entry["length"] = len(body)
                entry["preview"] = body[:500]
                with open(f"{OUT}/response_{len(log)}.txt", "w", encoding="utf-8") as f:
                    f.write(body)
            except Exception as e:  # noqa: BLE001
                entry["error"] = str(e)
            log.append(entry)

        page.on("response", on_response)

        for i, url in enumerate(URLS):
            print(f"Membuka {url}")
            page.goto(url, wait_until="networkidle", timeout=90000)
            page.wait_for_timeout(5000)
            with open(f"{OUT}/rendered_{i}.html", "w", encoding="utf-8") as f:
                f.write(page.content())
        browser.close()

    with open(f"{OUT}/requests.json", "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)

    print(f"\n=== {len(log)} request data terdeteksi ===")
    for e in log:
        print(e["method"], e["status"], e["url"], e.get("post_data") or "")
        print("   ", (e.get("preview") or "")[:200].replace("\n", " "))


if __name__ == "__main__":
    main()
