"""
6_fetch_audio.py — download listening audio for scraped tests
=============================================================
Listening MP3s are copyrighted and gitignored, so every machine or server that
serves listening tests runs this once after cloning (and after new tests are added).

For each test JSON in output/scraped_listening/, each part's source_audio_url is
downloaded to the file its audio_url points at (static/audio/listening_uploads/...).
Files that already exist with the right size are skipped. The audio CDN needs no
login.

Usage (from the repo root):
    python scripts/jumpinto_scraper/6_fetch_audio.py
    python scripts/jumpinto_scraper/6_fetch_audio.py --slug cambridge-ielts-21-academic-listening-test-1
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent.parent
SCRAPED = HERE / "output" / "scraped_listening"
UA = {"User-Agent": "Mozilla/5.0"}


def remote_size(url):
    req = urllib.request.Request(url, headers=UA, method="HEAD")
    with urllib.request.urlopen(req, timeout=30) as r:
        return int(r.headers.get("Content-Length") or 0)


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, tmp.open("wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    tmp.replace(dest)


def main():
    ap = argparse.ArgumentParser(description="Download listening audio for scraped tests")
    ap.add_argument("--slug", help="Only this test")
    args = ap.parse_args()

    files = [SCRAPED / f"{args.slug}.json"] if args.slug else sorted(SCRAPED.glob("*.json"))
    files = [f for f in files if f.exists()]
    if not files:
        sys.exit(f"No test JSON found in {SCRAPED}")

    fetched = skipped = failed = 0
    for path in files:
        test = json.loads(path.read_text(encoding="utf-8"))
        for part in test.get("parts", []):
            src, url = part.get("source_audio_url"), part.get("audio_url") or ""
            if not src or not url.startswith("/static/"):
                continue
            dest = REPO / url.lstrip("/")
            try:
                size = remote_size(src)
                if dest.exists() and size and dest.stat().st_size == size:
                    skipped += 1
                    continue
                download(src, dest)
                fetched += 1
                print(f"  ✓ {dest.relative_to(REPO)} ({dest.stat().st_size // 1024} KB)")
            except Exception as e:
                failed += 1
                print(f"  ✗ {test.get('slug')} part {part.get('part_number')}: {e}")
    print(f"\nfetched {fetched}, already present {skipped}, failed {failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
