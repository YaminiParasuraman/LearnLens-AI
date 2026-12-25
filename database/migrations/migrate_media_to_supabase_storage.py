"""
Safe Local Video & Frame Migration to Private Supabase Storage Buckets for LearnLens AI.

Features:
- Streams files one-by-one from disk (low memory footprint for 8 GB RAM)
- Dry-run mode (--dry-run, default) lists mappings without uploading or modifying PostgreSQL
- Execute mode (--execute) uploads to private 'videos' and 'frames' buckets, verifies upload,
  and only then updates videos.file_path / video_frames.file_path in PostgreSQL
- Preserves all local files and SQLite data
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import quote, urlparse

import psycopg2

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def load_env_fallback() -> None:
    """Load backend/.env into os.environ if keys are not already set."""
    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def normalize_pg_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


def normalize_supabase_url(raw_url: str) -> str:
    """Extract only scheme://netloc from SUPABASE_URL, stripping any accidental path/query/fragment."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


def check_storage_connection(raw_url: str, service_key: str) -> int:
    """Read-only check of Supabase Storage API connectivity and bucket visibility."""
    base_url = normalize_supabase_url(raw_url)
    if not base_url:
        print("[ERROR] SUPABASE_URL is missing or invalid (expected https://<project-ref>.supabase.co).")
        return 1
    if not service_key or len(service_key) < 20:
        print("[ERROR] SUPABASE_SERVICE_ROLE_KEY is missing or appears invalid.")
        return 1

    print(f"Sanitized Supabase Base URL: {base_url}")
    import httpx
    url = f"{base_url}/storage/v1/bucket"
    headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}
    try:
        resp = httpx.get(url, headers=headers, timeout=15.0)
        if resp.status_code == 200:
            buckets = {b.get("name") for b in resp.json()}
            print(f"[OK] Supabase Storage API connected (HTTP 200). Buckets found: {sorted(buckets)}")
            for req in ("videos", "frames"):
                if req not in buckets:
                    print(f"[WARNING] Expected bucket '{req}' not found.")
            return 0
        print(f"[ERROR] Supabase Storage API returned HTTP {resp.status_code}: {(resp.text or '').strip()[:300]}")
        return 1
    except Exception as exc:
        print(f"[ERROR] Network/request error connecting to Supabase Storage: {exc}")
        return 1


def resolve_local_file(file_path: Optional[str]) -> Optional[Path]:
    """Resolve a DB file_path to an existing local Path, or None if missing."""
    if not file_path:
        return None
    p = Path(file_path)
    if p.exists() and p.is_file():
        return p
    # Try relative to backend/
    rel = BACKEND_DIR / file_path
    if rel.exists() and rel.is_file():
        return rel
    return None


def upload_file_to_supabase(
    client,
    supabase_url: str,
    service_key: str,
    bucket: str,
    storage_path: str,
    local_file: Path,
    content_type: str,
) -> Tuple[bool, Optional[int], str]:
    """
    Stream a single file to Supabase Storage REST API.
    Returns (success, http_status_code, error_detail).
    """
    encoded_path = quote(storage_path, safe="/")
    url = f"{supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{encoded_path}"
    headers = {
        "Authorization": f"Bearer {service_key}",
        "apikey": service_key,
        "Content-Type": content_type or "application/octet-stream",
        "x-upsert": "true",
    }
    try:
        with local_file.open("rb") as f:
            resp = client.post(url, headers=headers, content=f, timeout=120.0)
        if resp.status_code in (200, 201):
            return True, resp.status_code, ""
        return False, resp.status_code, (resp.text or "").strip()[:300]
    except Exception as exc:
        return False, None, f"Network/request error: {exc}"


def run_migration(dry_run: bool, auto_yes: bool) -> int:
    load_env_fallback()
    pg_url = os.getenv("DATABASE_URL", "")
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not pg_url or pg_url.startswith("sqlite"):
        print("[ERROR] DATABASE_URL must point to Supabase PostgreSQL.")
        return 1

    if not dry_run:
        supabase_url = normalize_supabase_url(supabase_url)
        if not supabase_url:
            print("[ERROR] SUPABASE_URL is missing or invalid (expected https://<project-ref>.supabase.co).")
            return 1
        print(f"Sanitized Supabase Base URL: {supabase_url}")
        if not service_key or len(service_key) < 20:
            print("[ERROR] SUPABASE_SERVICE_ROLE_KEY is missing or appears invalid.")
            return 1

    pg_conn = psycopg2.connect(normalize_pg_url(pg_url))
    pg_conn.autocommit = False

    stats = {
        "videos_total": 0,
        "videos_matched": 0,
        "videos_missing_local": 0,
        "videos_already_cloud": 0,
        "videos_uploaded": 0,
        "videos_db_updated": 0,
        "videos_failed": 0,
        "frames_total": 0,
        "frames_matched": 0,
        "frames_missing_local": 0,
        "frames_already_cloud": 0,
        "frames_uploaded": 0,
        "frames_db_updated": 0,
        "frames_failed": 0,
    }

    try:
        with pg_conn.cursor() as cur:
            cur.execute("SELECT id, owner_user_id, filename, file_path, mime_type FROM videos ORDER BY id ASC;")
            video_rows = cur.fetchall()
            stats["videos_total"] = len(video_rows)

            cur.execute(
                "SELECT vf.id, vf.video_id, v.owner_user_id, vf.filename, vf.file_path "
                "FROM video_frames vf JOIN videos v ON v.id = vf.video_id ORDER BY vf.id ASC;"
            )
            frame_rows = cur.fetchall()
            stats["frames_total"] = len(frame_rows)

            if not dry_run and not auto_yes:
                confirm = input("\nProceed with uploading media to Supabase Storage and updating PostgreSQL? (yes/no): ").strip().lower()
                if confirm != "yes":
                    print("Cancelled by user.")
                    return 0

            if dry_run:
                client_ctx = None
            else:
                import httpx
                client_ctx = httpx.Client()

            try:
                client = client_ctx.__enter__() if client_ctx else None
                # 1. Process Videos
                print("\n--- Videos ---")
                for vid_id, owner_id, filename, file_path, mime_type in video_rows:
                    if file_path and file_path.startswith("user_"):
                        stats["videos_already_cloud"] += 1
                        continue
                    local_file = resolve_local_file(file_path)
                    if not local_file:
                        stats["videos_missing_local"] += 1
                        continue

                    stats["videos_matched"] += 1
                    storage_key = f"user_{owner_id or 0}/video_{vid_id}/{filename}"
                    if dry_run:
                        if stats["videos_matched"] <= 10:
                            print(f"  [DRY-RUN] video #{vid_id}: {local_file.name} -> videos/{storage_key}")
                    else:
                        ok, status_code, err_detail = upload_file_to_supabase(
                            client, supabase_url, service_key, "videos", storage_key, local_file, mime_type or "video/mp4"
                        )
                        if ok:
                            cur.execute("UPDATE videos SET file_path = %s WHERE id = %s;", (storage_key, vid_id))
                            stats["videos_uploaded"] += 1
                            stats["videos_db_updated"] += 1
                            print(f"  [OK] video #{vid_id} -> videos/{storage_key}")
                        else:
                            stats["videos_failed"] += 1
                            status_str = f"HTTP {status_code}" if status_code is not None else "NetworkError"
                            print(f"  [FAIL] video #{vid_id} ({local_file.name}) [{status_str}]: {err_detail}")

                # 2. Process Frames
                print("\n--- Video Frames ---")
                for frame_id, vid_id, owner_id, filename, file_path in frame_rows:
                    if file_path and file_path.startswith("user_"):
                        stats["frames_already_cloud"] += 1
                        continue
                    local_file = resolve_local_file(file_path)
                    if not local_file:
                        stats["frames_missing_local"] += 1
                        continue

                    stats["frames_matched"] += 1
                    storage_key = f"user_{owner_id or 0}/video_{vid_id}/{filename}"
                    if dry_run:
                        if stats["frames_matched"] <= 10:
                            print(f"  [DRY-RUN] frame #{frame_id}: {local_file.name} -> frames/{storage_key}")
                    else:
                        ok, status_code, err_detail = upload_file_to_supabase(
                            client, supabase_url, service_key, "frames", storage_key, local_file, "image/jpeg"
                        )
                        if ok:
                            cur.execute("UPDATE video_frames SET file_path = %s WHERE id = %s;", (storage_key, frame_id))
                            stats["frames_uploaded"] += 1
                            stats["frames_db_updated"] += 1
                            if stats["frames_uploaded"] % 25 == 0:
                                print(f"  [PROGRESS] Uploaded {stats['frames_uploaded']} frames...")
                        else:
                            stats["frames_failed"] += 1
                            status_str = f"HTTP {status_code}" if status_code is not None else "NetworkError"
                            print(f"  [FAIL] frame #{frame_id} ({local_file.name}) [{status_str}]: {err_detail}")

            finally:
                if client_ctx:
                    client_ctx.__exit__(None, None, None)

            if not dry_run:
                total_uploaded = stats["videos_uploaded"] + stats["frames_uploaded"]
                total_failed = stats["videos_failed"] + stats["frames_failed"]
                if total_uploaded == 0 and total_failed > 0:
                    pg_conn.rollback()
                    print("\n[ERROR] All uploads failed. No PostgreSQL records were updated.")
                elif total_failed > 0:
                    pg_conn.commit()
                    print(
                        f"\n[WARNING] Partial migration committed: {total_uploaded} uploaded & updated in PostgreSQL, "
                        f"{total_failed} failed (can be safely retried)."
                    )
                else:
                    pg_conn.commit()
                    print("\n[SUCCESS] All matched media uploaded and committed to PostgreSQL.")
            else:
                pg_conn.rollback()
                print("\n[DRY-RUN COMPLETE] No files uploaded and no PostgreSQL records modified.")
    except Exception as exc:
        pg_conn.rollback()
        print(f"\n[ERROR] Media migration failed and rolled back: {exc}")
        return 1
    finally:
        pg_conn.close()

    print("\n--- Summary ---")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate local videos and frames to Supabase Storage.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", default=True, help="Preview mappings without uploading (default)")
    mode.add_argument("--execute", action="store_true", help="Upload files and update PostgreSQL")
    mode.add_argument("--check-connection", action="store_true", help="Read-only check of Supabase Storage API")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()
    if args.check_connection:
        load_env_fallback()
        sys.exit(check_storage_connection(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()))
    sys.exit(run_migration(dry_run=not args.execute, auto_yes=args.yes))


if __name__ == "__main__":
    main()
