#!/usr/bin/env python3
"""
WeChat Official Account Draft Publisher (Python, cross-platform)

Usage:
  python3 publish.py config.json           # Publish to draft
  python3 publish.py config.json --preview # Preview validation only, no API calls

config.json fields:
  title              Article title (required)
  digest             Article digest/summary (required)
  content_html       Article HTML string (required, or use content_html_file)
  content_html_file  Path to article HTML file (takes priority over content_html)
  cover_image_path   Local path to cover image (optional)
  author             Author name (optional, defaults to .env WECHAT_AUTHOR)

Dependencies: Python 3 standard library + curl (for image upload)
"""

import json
import sys
import os
import io
import re
import urllib.request
import subprocess
import tempfile
from pathlib import Path

# Fix Windows GBK encoding for emoji output
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# .env file path: parent of this script's directory (Skill root)
SCRIPT_DIR = Path(__file__).resolve().parent
ENV_FILE = SCRIPT_DIR.parent / ".env"

# WeChat draft API content size limit (characters, Chinese counted as 2)
CONTENT_SIZE_WARN = 18000
CONTENT_SIZE_HARD_LIMIT = 20000


def load_env():
    """Load environment variables from .env file"""
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip().strip("'\"")
    return env


# WeChat API base URL: use relay if configured, otherwise direct
WX_API_BASE = "https://api.weixin.qq.com"
_RELAY_URL = ""
_RELAY_KEY = ""


def get_relay_url():
    """Return relay URL (trailing slash removed), empty if not configured"""
    global _RELAY_URL
    if _RELAY_URL:
        return _RELAY_URL.rstrip("/")
    return ""


def relay_headers():
    """Return relay auth headers, empty dict if not configured"""
    if _RELAY_KEY:
        return {"X-Relay-Key": _RELAY_KEY}
    return {}


def wx_url(path):
    """Build API URL: relay if configured, otherwise direct to WeChat"""
    relay = get_relay_url()
    if relay:
        return f"{relay}{path}"
    return f"{WX_API_BASE}{path}"


def get_access_token(appid, secret):
    """Get WeChat access_token"""
    url = wx_url(
        f"/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    )
    headers = {"User-Agent": "Mozilla/5.0"}
    headers.update(relay_headers())
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read())
    if "access_token" not in data:
        raise RuntimeError(f"Failed to get access_token: {data}")
    return data["access_token"]


def upload_cover(token, image_path):
    """Upload cover image via curl, return media_id"""
    print(f"  Uploading cover: {image_path}")
    url = wx_url(
        f"/cgi-bin/material/add_material?access_token={token}&type=image"
    )
    curl_headers = []
    if _RELAY_KEY:
        curl_headers = ["-H", f"X-Relay-Key: {_RELAY_KEY}"]
    result = subprocess.run(
        ["curl", "-s", "-X", "POST", url, "-F", f"media=@{image_path}"] + curl_headers,
        capture_output=True, text=True, timeout=60,
    )
    data = json.loads(result.stdout)
    if "media_id" not in data:
        raise RuntimeError(f"Cover upload failed: {data}")
    print(f"  Cover media_id: {data['media_id']}")
    return data["media_id"]


def download_cover(url):
    """Download remote image to temp file, return path"""
    tmp = Path(tempfile.gettempdir()) / "wechat_cover_default.png"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        tmp.write_bytes(resp.read())
    return str(tmp)


def sanitize_content(content_html):
    """Clean HTML content, remove tags not supported by WeChat draft API.

    WeChat draft/add does not support <a href> external links, causes errcode 45166.
    Replaces <a href="...">text</a> with plain text.
    """
    cleaned = re.sub(r'<a\s[^>]*>(.*?)</a>', r'\1', content_html, flags=re.DOTALL)
    if cleaned != content_html:
        print("  [info] Removed <a> tags (WeChat draft does not support external links)")
    return cleaned


def count_content_size(content_html):
    """Calculate content size (Chinese chars count as 2, approximating WeChat's method)"""
    sanitized = sanitize_content(content_html)
    size = 0
    for ch in sanitized:
        if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f':
            size += 2
        else:
            size += 1
    return size


def create_draft(token, title, author, digest, content_html, thumb_media_id):
    """Create draft, return media_id"""
    content_html = sanitize_content(content_html)
    article = {
        "title": title,
        "author": author,
        "digest": digest,
        "content": content_html,
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1,
        "only_fans_can_comment": 0,
    }
    payload = {"articles": [article]}
    url = wx_url(f"/cgi-bin/draft/add?access_token={token}")
    print("  Creating draft...")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    headers.update(relay_headers())
    req = urllib.request.Request(
        url, data=body,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    if "media_id" not in data:
        raise RuntimeError(f"Draft creation failed: {data}")
    return data["media_id"]


def run_preview(cfg, env):
    """Preview mode: validate content format without calling WeChat API"""
    print("=" * 50)
    print("PREVIEW VALIDATION (will NOT push to WeChat)")
    print("=" * 50)
    print()

    errors = []
    warnings = []

    # 1. Check required fields
    title = cfg.get("title", "")
    digest = cfg.get("digest", "")
    author = cfg.get("author", "") or env.get("WECHAT_AUTHOR", "Author")
    cover_path = cfg.get("cover_image_path", "")

    if not title:
        errors.append("title is empty (required)")
    elif len(title.encode("utf-8")) > 64:
        errors.append(f"Title too long: {len(title.encode('utf-8'))} bytes (limit 64, ~21 Chinese chars)")
    else:
        print(f"  [OK] Title: {title} ({len(title.encode('utf-8'))} bytes)")

    if not digest:
        errors.append("digest is empty (required)")
    else:
        print(f"  [OK] Digest: {digest}")

    print(f"  [OK] Author: {author}")
    print()

    # 2. Check HTML content
    if cfg.get("content_html_file"):
        html_file = Path(cfg["content_html_file"])
        if not html_file.exists():
            errors.append(f"HTML file not found: {html_file}")
        else:
            content_html = html_file.read_text(encoding="utf-8")
            file_size = html_file.stat().st_size
            print(f"  [OK] HTML file: {html_file}")
            print(f"       File size: {file_size} bytes")
    elif cfg.get("content_html"):
        content_html = cfg["content_html"]
        print(f"  [OK] HTML source: inline string ({len(content_html)} chars)")
    else:
        errors.append("Missing content_html_file or content_html field")
        content_html = ""

    if content_html:
        # 3. Check content size
        content_size = count_content_size(content_html)
        print(f"  [OK] Content size (WeChat count): ~{content_size} chars")
        if content_size > CONTENT_SIZE_HARD_LIMIT:
            errors.append(f"Content too large: {content_size} chars (limit {CONTENT_SIZE_HARD_LIMIT})")
        elif content_size > CONTENT_SIZE_WARN:
            warnings.append(f"Content is large: {content_size} chars (recommended < {CONTENT_SIZE_WARN})")

        # 4. Check <a> tags
        a_tags = re.findall(r'<a\s[^>]*>', content_html)
        if a_tags:
            warnings.append(f"Found {len(a_tags)} <a> tags, will be auto-removed on publish (text preserved)")

        # 5. Check <style> tags
        if "<style" in content_html.lower():
            warnings.append("Found <style> tags, WeChat will filter them, use inline style attributes instead")

        # 6. Check <html>/<body> wrapper
        if "<html" in content_html.lower() or "<body" in content_html.lower():
            warnings.append("Found <html>/<body> tags, WeChat editor may display incorrectly, use <section> fragment only")

    print()

    # 7. Check cover image
    if cover_path:
        if Path(cover_path).exists():
            cover_size = Path(cover_path).stat().st_size
            print(f"  [OK] Cover: {cover_path} ({cover_size} bytes)")
        else:
            errors.append(f"Cover file not found: {cover_path}")
    else:
        default_cover = env.get("DEFAULT_COVER_URL", "")
        if default_cover:
            print(f"  [info] No cover, will use default: {default_cover}")
        else:
            warnings.append("No cover image provided, draft will have no cover (WeChat may return errcode 40007)")

    print()

    # 8. Check relay config
    relay_url = env.get("RELAY_URL", "")
    relay_key = env.get("RELAY_KEY", "")
    if relay_url:
        print(f"  [OK] Relay server: {relay_url}")
        if relay_key:
            print(f"  [OK] Relay key: configured")
        else:
            warnings.append("Relay URL configured but RELAY_KEY is empty")
    else:
        warnings.append("No relay configured, will direct-connect WeChat API (may hit IP whitelist issue)")

    # 9. Check AppID/Secret
    appid = env.get("WECHAT_APPID", "")
    secret = env.get("WECHAT_SECRET", "")
    if not appid:
        errors.append("WECHAT_APPID not configured")
    if not secret:
        errors.append("WECHAT_SECRET not configured")

    print()
    print("=" * 50)

    if errors:
        print("PREVIEW FAILED, found these issues:")
        for e in errors:
            print(f"  [FAIL] {e}")
        print()
        print("Please fix the above issues before publishing.")
        sys.exit(1)

    if warnings:
        print("Preview passed, with notes:")
        for w in warnings:
            print(f"  [WARN] {w}")
    else:
        print("Preview validation all passed!")

    print()
    print("To publish (remove --preview):")
    print(f"   python3 publish.py {sys.argv[1]}")
    print()
    print("WARNING: This will push directly to WeChat draft box.")


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 publish.py config.json           # Publish")
        print("  python3 publish.py config.json --preview # Preview only")
        print()
        print("config.json example:")
        print(json.dumps({
            "title": "Article Title",
            "digest": "Article digest",
            "content_html_file": "/path/to/body.html",
            "cover_image_path": "/path/to/cover.png",
            "author": "Author Name"
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    cfg_path = Path(sys.argv[1])
    if not cfg_path.exists():
        print(f"ERROR: Config file not found: {cfg_path}")
        sys.exit(1)

    is_preview = len(sys.argv) >= 3 and sys.argv[2] == "--preview"

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    env = load_env()

    if is_preview:
        run_preview(cfg, env)
        return

    # === Publish flow ===
    title = cfg.get("title", "")
    digest = cfg.get("digest", "")
    author = cfg.get("author", "")
    cover_path = cfg.get("cover_image_path", "")

    if not title or not digest:
        print("ERROR: title and digest are required")
        sys.exit(1)

    # Read HTML content
    if cfg.get("content_html_file"):
        html_file = Path(cfg["content_html_file"])
        if not html_file.exists():
            print(f"ERROR: HTML file not found: {html_file}")
            sys.exit(1)
        content_html = html_file.read_text(encoding="utf-8")
    elif cfg.get("content_html"):
        content_html = cfg["content_html"]
    else:
        print("ERROR: content_html_file or content_html is required")
        sys.exit(1)

    appid = env.get("WECHAT_APPID", "")
    secret = env.get("WECHAT_SECRET", "")
    default_cover_url = env.get("DEFAULT_COVER_URL", "")
    if not author:
        author = env.get("WECHAT_AUTHOR", "Author")

    # Initialize relay config
    global _RELAY_URL, _RELAY_KEY
    _RELAY_URL = env.get("RELAY_URL", "")
    _RELAY_KEY = env.get("RELAY_KEY", "")
    if _RELAY_URL:
        print(f"  Using relay server: {_RELAY_URL}")
    else:
        print(f"  No relay configured, direct-connecting WeChat API (may hit IP whitelist issue)")

    if not appid or not secret:
        print("ERROR: WECHAT_APPID or WECHAT_SECRET not configured")
        print(f"  .env path: {ENV_FILE}")
        print(f"  .env exists: {ENV_FILE.exists()}")
        sys.exit(1)

    # Execute publish
    print("=== WeChat Draft Publish ===")
    print(f"  Title: {title}")
    print(f"  Digest: {digest}")
    print(f"  Author: {author}")
    print()

    print("Getting access_token...")
    token = get_access_token(appid, secret)
    print("  access_token obtained")
    print()

    # Handle cover image
    thumb_media_id = ""
    if cover_path and Path(cover_path).exists():
        thumb_media_id = upload_cover(token, cover_path)
        print()
    elif default_cover_url:
        print(f"  Downloading default cover: {default_cover_url}")
        try:
            tmp_cover = download_cover(default_cover_url)
            thumb_media_id = upload_cover(token, tmp_cover)
        except Exception as e:
            print(f"  Default cover failed: {e}")
        print()
    else:
        print("  No cover image, attempting draft without cover...")
        print()

    # Create draft
    draft_media_id = create_draft(
        token, title, author, digest, content_html, thumb_media_id
    )
    print(f"  Draft created, media_id: {draft_media_id}")
    print()

    print("Draft published successfully!")
    print()
    print("Article Info")
    print(f"  - Title: {title}")
    print(f"  - Digest: {digest}")
    print(f"  - Author: {author}")
    print(f"  - Draft ID: {draft_media_id}")
    print()
    print("Please check in WeChat Official Account platform:")
    print("   https://mp.weixin.qq.com")
    print()
    print("Checklist:")
    print("  1. Images display correctly")
    print("  2. Layout is correct")
    print("  3. Title and digest are appropriate")
    print("  4. Click 'Publish' when confirmed")


if __name__ == "__main__":
    main()
