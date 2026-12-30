"""
upload_tests.py — Upload built tests to ScoreMate
=================================================
Shared by every scraper: it only reads built JSON files, so it does not care
where a test came from. Formerly scripts/engnovate_scraper/2_upload.py.

  --module reading    scripts/engnovate_scraper/output/scraped/      (Engnovate + Jumpinto reading)
  --module listening  scripts/jumpinto_scraper/output/scraped_listening/
  --module writing    scripts/jumpinto_scraper/output/scraped_writing/
  --module speaking   scripts/jumpinto_scraper/output/scraped_speaking/

For each JSON file:
  1. Login to ScoreMate
  2. Upload LOCAL: images via /admin/reading/upload-image
  3. Create or update the test via the Admin API
  4. Publish the test

Usage:
    (from the repo root, with the ScoreMate server running)
    python scripts/upload_tests.py

    # Dry-run (no writes):
    python scripts/upload_tests.py --dry-run

    # Single test:
    python scripts/upload_tests.py --slug cambridge-ielts-20-academic-reading-test-4

    # Listening tests (from scripts/jumpinto_scraper/output/scraped_listening/):
    python scripts/upload_tests.py --module listening

    # Writing tests (from scripts/jumpinto_scraper/output/scraped_writing/; chart
    # images from output/images/, fetched by 7_scrape_writing.py):
    python scripts/upload_tests.py --module writing

    # Speaking tests (from scripts/jumpinto_scraper/output/scraped_speaking/; text only,
    # no images):
    python scripts/upload_tests.py --module speaking
"""
import argparse
import json
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")   # suppress LibreSSL urllib3 warning

# ── Paths & config ────────────────────────────────────────────────────────
SCRIPTS_DIR = Path(__file__).parent
ENGNOVATE   = SCRIPTS_DIR / "engnovate_scraper" / "output"
JUMPINTO    = SCRIPTS_DIR / "jumpinto_scraper" / "output"
SCRAPED_DIR = ENGNOVATE / "scraped"
LOG_FILE    = ENGNOVATE / "upload_log.json"
MODULE      = "reading"   # "reading" | "listening" | "writing" | "speaking"; set by --module

MODULE_PATHS = {
    # (built tests, upload log). The logs stay where they were before the move.
    "reading":   (ENGNOVATE / "scraped", ENGNOVATE / "upload_log.json"),
    "listening": (JUMPINTO / "scraped_listening", ENGNOVATE / "upload_log_listening.json"),
    "writing":   (JUMPINTO / "scraped_writing", ENGNOVATE / "upload_log_writing.json"),
    "speaking":  (JUMPINTO / "scraped_speaking", ENGNOVATE / "upload_log_speaking.json"),
}

SCOREMATE_URL  = "http://127.0.0.1:5000"
ADMIN_EMAIL    = "test_admin@example.com"
ADMIN_PASSWORD = "password123"


# ══════════════════════════════════════════════════════════════════════════
#  ScoreMate HTTP client (requests-based, session-aware)
# ══════════════════════════════════════════════════════════════════════════

try:
    import requests
except ImportError:
    print("❌  requests not installed. Run: pip install requests")
    sys.exit(1)


class ScoreMateClient:
    def __init__(self, base_url: str, dry_run: bool = False):
        self.base = base_url.rstrip("/")
        self.dry  = dry_run
        self.sess = requests.Session()
        self.sess.headers.update({"Accept": "application/json"})

    def _url(self, path: str) -> str:
        return self.base + path

    # ── Auth ───────────────────────────────────────────────────────────────

    def login(self) -> bool:
        try:
            r = self.sess.post(
                self._url("/auth/login"),
                data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
                allow_redirects=True,
                timeout=15,
            )
            # After a successful login Flask redirects to /dashboard (200 after redirect)
            # Check we didn't land back on login page
            if "/login" in r.url:
                print("  ❌  Login failed — still on login page")
                return False
            print(f"  ✓  Logged in as {ADMIN_EMAIL}")
            return True
        except Exception as e:
            print(f"  ❌  Login error: {e}")
            return False

    # ── Image upload ───────────────────────────────────────────────────────

    def upload_image(self, file_path: Path):
        if self.dry:
            print(f"    [DRY-RUN] Upload {file_path.name}")
            return f"/static/images/reading_uploads/DRY_RUN/{file_path.name}"
        try:
            with file_path.open("rb") as f:
                r = self.sess.post(
                    self._url(f"/admin/{MODULE}/upload-image"),
                    files={"image": (file_path.name, f)},
                    timeout=30,
                )
            data = r.json()
            # reading_admin.upload_image returns "path"; keep "url" for older servers
            url  = data.get("url") or data.get("path")
            if url:
                print(f"    📷  Uploaded {file_path.name} → {url}")
                return url
            print(f"    ⚠️  Upload no URL: {data}")
        except Exception as e:
            print(f"    ❌  Image upload: {e}")
        return None

    # ── Test CRUD ──────────────────────────────────────────────────────────

    def find_test(self, slug: str):
        """
        Try to find test by slug.
        Checks published API + falls back to admin panel HTML parsing.
        """
        # 1. Published tests (student API)
        try:
            r = self.sess.get(self._url(f"/api/{MODULE}/tests/{slug}"), timeout=10)
            if r.status_code == 200:
                data = r.json()
                if data.get("success") or "test" in data:
                    t = data.get("test") or data
                    return t
        except Exception:
            pass

        # 2. Scrape the admin list page for the test ID
        try:
            r = self.sess.get(self._url(f"/admin/{MODULE}/"), timeout=10)
            # The listening admin list is JSON: {"tests": [{"id", "slug", ...}]}
            if r.headers.get("content-type", "").startswith("application/json"):
                for t in r.json().get("tests", []):
                    if t.get("slug") == slug:
                        return {"id": t["id"], "slug": slug}
                return None
            # Look for slug in the page HTML
            m = re.search(
                rf'data-test-id="([^"]+)"[^>]*data-slug="{re.escape(slug)}"'
                rf'|data-slug="{re.escape(slug)}"[^>]*data-test-id="([^"]+)"',
                r.text
            )
            if not m:
                # Also try: /admin/reading/<id> where the slug appears in a link
                m2 = re.search(
                    rf'/admin/{MODULE}/([a-f0-9\-]{{36}})/edit[^"]*"[^>]*>\s*{re.escape(slug)}',
                    r.text
                )
                if m2:
                    return {"id": m2.group(1), "slug": slug}
            else:
                test_id = m.group(1) or m.group(2)
                return {"id": test_id, "slug": slug}
        except Exception:
            pass

        return None

    def create_test(self, payload: dict) -> dict:
        if self.dry:
            print(f"    [DRY-RUN] POST /admin/{MODULE}/save")
            return {"success": True, "id": "DRY-RUN-ID"}
        r = self.sess.post(
            self._url(f"/admin/{MODULE}/save"),
            json=payload,
            timeout=30,
        )
        return r.json()

    def update_test(self, test_id: str, payload: dict) -> dict:
        if self.dry:
            print(f"    [DRY-RUN] PUT /admin/{MODULE}/{test_id}")
            return {"success": True}
        r = self.sess.put(
            self._url(f"/admin/{MODULE}/{test_id}"),
            json=payload,
            timeout=30,
        )
        return r.json()


# ══════════════════════════════════════════════════════════════════════════
#  Image URL resolution: LOCAL:path → ScoreMate static URL
# ══════════════════════════════════════════════════════════════════════════

def resolve_local_images(obj, client: ScoreMateClient) -> tuple:
    """
    Recursively walk the test_json.
    Replace "LOCAL:path/to/img" strings with ScoreMate URLs.
    Returns (modified_obj, upload_count).
    """
    count = 0
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out[k], n = resolve_local_images(v, client)
            count += n
        return out, count
    elif isinstance(obj, list):
        out = []
        for v in obj:
            rv, n = resolve_local_images(v, client)
            out.append(rv)
            count += n
        return out, count
    elif isinstance(obj, str) and obj.startswith("LOCAL:"):
        local_path = Path(obj[6:])
        if local_path.exists():
            url = client.upload_image(local_path)
            if url:
                return url, 1
        print(f"    ⚠️  Image not found: {local_path}")
        return None, 0
    return obj, 0


# ══════════════════════════════════════════════════════════════════════════
#  Upload one test
# ══════════════════════════════════════════════════════════════════════════

def upload_test(client: ScoreMateClient, json_path: Path) -> dict:
    test_data = json.loads(json_path.read_text(encoding="utf-8"))
    slug      = test_data.get("slug", json_path.stem)
    title     = test_data.get("title", slug)

    print(f"\n{'─'*60}")
    print(f"📤  {slug}")

    # Resolve LOCAL: image references
    test_data, img_count = resolve_local_images(test_data, client)
    if img_count:
        print(f"    📷  {img_count} image(s) uploaded")

    log = {"slug": slug, "title": title, "status": "error", "action": None}

    # Reshape for the backend API
    if MODULE == "writing":
        # Academic Task 1 needs its chart; a General Training Task 1 is a letter with no image
        if test_data.get("track", "academic") == "academic" and any(
                t.get("task") == 1 and not t.get("image_url") for t in test_data.get("tasks", [])):
            print("    ❌  Task 1 chart image missing: run 7_scrape_writing.py on this machine first")
            log["error"] = "Task 1 image missing"
            return log
        payload = {
            "title": title,
            "slug": slug,
            "category": test_data.get("track", "academic"),
            "source_book": test_data.get("series", ""),
            "book": test_data.get("book"),
            "test_number": test_data.get("test_number"),
            "test_json": {"tasks": test_data.get("tasks", [])},
            "is_published": True,
        }
    elif MODULE == "speaking":
        payload = {
            "title": title,
            "slug": slug,
            "source_book": test_data.get("series", ""),
            "book": test_data.get("book"),
            "test_number": test_data.get("test_number"),
            "test_json": {"parts": test_data.get("parts", [])},
            "is_published": True,
        }
    else:
        payload = {
            "title": title,
            "slug": slug,
            "category": test_data.get("category", "academic"),
            "source_book": test_data.get("source_book", ""),
            "book": test_data.get("book"),
            "test_number": test_data.get("test_number"),
            "total_questions": test_data.get("total_questions", 40),
            "time_limit": test_data.get("time_limit", 30 if MODULE == "listening" else 60),
            "has_transcript": bool(test_data.get("has_transcript", False)),
            "test_json": {
                "parts": test_data.get("parts", [])
            },
            "is_published": True,
        }

    try:
        existing = client.find_test(slug)

        if existing and existing.get("id"):
            test_id = existing["id"]
            print(f"    ♻️   Existing (id={test_id[:8]}…) — updating")
            resp   = client.update_test(test_id, payload)
            action = "updated"
        else:
            print("    ✨  Not found — creating")
            resp    = client.create_test(payload)
            action  = "created"
            test_id = resp.get("id") or resp.get("test_id") or "UNKNOWN"

        if not (resp.get("success") or resp.get("dry_run")):
            print(f"    ❌  {action.title()} failed: {resp}")
            log["error"] = str(resp)
            return log

        print(f"    ✓  {action.title()} (published)")

        log.update({"status": "ok", "action": action, "test_id": test_id})

    except Exception as e:
        print(f"    ❌  Exception: {e}")
        log["error"] = str(e)

    return log


# ══════════════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="Upload scraped tests to ScoreMate")
    parser.add_argument("--dry-run", action="store_true", help="Simulate — no writes")
    parser.add_argument("--slug", help="Upload only this slug")
    parser.add_argument("--module", choices=sorted(MODULE_PATHS), default="reading",
                        help="Which test type to upload (default: reading)")
    parser.add_argument("--url", default=SCOREMATE_URL, help=f"ScoreMate base URL (default: {SCOREMATE_URL})")
    args = parser.parse_args()

    global MODULE, SCRAPED_DIR, LOG_FILE
    MODULE = args.module
    SCRAPED_DIR, LOG_FILE = MODULE_PATHS[MODULE]

    if not SCRAPED_DIR.exists():
        print(f"❌  {SCRAPED_DIR} not found. Run the scraper for this module first.")
        sys.exit(1)

    # Collect files
    if args.slug:
        files = [SCRAPED_DIR / f"{args.slug}.json"]
        if not files[0].exists():
            print(f"❌  Not found: {files[0]}")
            sys.exit(1)
    else:
        files = sorted(SCRAPED_DIR.glob("*.json"))

    if not files:
        print("❌  No scraped JSON files found.")
        sys.exit(1)

    def sort_key(p: Path):
        m = re.search(r'cambridge-ielts-(\d+)-(?:academic-)?\w+-test-(\d+)', p.stem)
        return (-int(m.group(1)), int(m.group(2))) if m else (0, 0)

    files = sorted(files, key=sort_key)

    print("ScoreMate Uploader")
    print(f"{'='*60}")
    print(f"  Module  : {MODULE}")
    print(f"  Files   : {len(files)}")
    print(f"  Target  : {args.url}")
    print(f"  Dry run : {args.dry_run}")
    print(f"{'='*60}")

    client = ScoreMateClient(args.url, dry_run=args.dry_run)
    print("\n🔐  Logging in …")
    if not client.login():
        sys.exit(1)

    log = []
    for f in files:
        log.append(upload_test(client, f))

    ok   = sum(1 for e in log if e["status"] == "ok")
    fail = len(log) - ok
    print(f"\n{'='*60}")
    print(f"🏁  Done!  ✓ {ok}  ✗ {fail}")
    print(f"{'='*60}")

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n💾  Log → {LOG_FILE}")

    for e in log:
        if e["status"] != "ok":
            print(f"  ❌  {e['slug']}: {e.get('error','?')}")


if __name__ == "__main__":
    main()
