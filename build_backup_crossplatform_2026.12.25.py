#!/usr/bin/env python3
r"""
Build a readable backup folder for one or more Kindroid companions ("Kins").

This script does NOT log into Kindroid and does not need a password.
It reads your official Kindroid data export (a .jsonl file: one JSON
object per line) and writes a folder per Kin. Selfie and video URLs
inside that export are then downloaded and saved next to a readable
chat transcript.

Cross-platform edition (2026.12.25): runs on Windows, macOS, and Linux.
Differences from the earlier single-platform version:

  * --export, --out, --tz, and --user-name choose the export file, the
    output folder, the timezone, and your speaker label from the command
    line (see defaults below).
  * Every text file is read and written as UTF-8, so emojis and curly
    quotes never trip over the Windows cp1252 default.
  * Folder and file names are cleaned so they are legal on Windows too.
  * Time formats no longer use "%-I" / "%-d", which Windows rejects.
  * Owner-only file permissions (chmod) are skipped on Windows.

Usage examples (run these from a terminal, in the folder holding the script):

    Windows (Command Prompt or PowerShell):
    python build_backup_crossplatform_2026.12.25.py --export "C:\path\to\export.jsonl" --out "C:\path\to\Kindroid Backup" --all
    python build_backup_crossplatform_2026.12.25.py --export "C:\path\to\export.jsonl" --out "C:\path\to\Kindroid Backup" --all --dry-run

    macOS (Terminal):
    python3 build_backup_crossplatform_2026.12.25.py --export "/Users/USER/Downloads/export.jsonl" --out "/Users/USER/Documents/Kindroid Backup" --all

    Linux:
    python3 build_backup_crossplatform_2026.12.25.py --export "/home/USER/Downloads/export.jsonl" --out "/home/USER/Kindroid Backup" --all

    Other options work the same on every platform:
    python3 build_backup_crossplatform_2026.12.25.py --export export.jsonl --all --date 2026.12.25 --skip-existing
    python3 build_backup_crossplatform_2026.12.25.py --export export.jsonl EXAMPLE_KIN_ID
    python3 build_backup_crossplatform_2026.12.25.py --export export.jsonl --all --user-name "Alex"
    python3 build_backup_crossplatform_2026.12.25.py --export export.jsonl --all --tz America/Chicago

Windows note: Python on Windows has no built-in timezone database.
Run this once so --tz America/New_York follows daylight saving exactly:

    pip install tzdata

Without it, the script prints a one-line warning and falls back to the
computer's local timezone (or UTC).

Group chats are also written when you use --all, under:

    Group Chats - 2026.12.25/<Group Name>/

Folder names look like:

    Luna - 2026.12.25
    Nova (a1B2c3D4) - 2026.12.25

The date is the backup *run* date in America/New_York, so two exports
taken on different days sit side by side. Pass --date YYYY.MM.DD to
override it (useful if you want the folder to match a specific snapshot).

Numeric dates are written as YYYY.MM.DD.
Day headers in the chat (for example "Wednesday, December 17, 2025")
stay long-form so they are easy to read.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# ---------------------------------------------------------------------------
# Configuration — change these if the export path or output folder moves.
# ---------------------------------------------------------------------------

# Default path to the official Kindroid export (.jsonl), looked for in the
# folder you run the script from. Passing --export is recommended.
DEFAULT_EXPORT = Path("kindroid-export.jsonl")

# Default folder where finished Kin folders are written, created inside the
# folder you run the script from. Override with --out.
DEFAULT_OUT_ROOT = Path("Kindroid Backup")

# Default timezone for every displayed time and for the run date.
# Override with --tz, for example --tz America/Chicago.
DEFAULT_TZ = "America/New_York"

# The values actually used for this run. main() replaces them with the
# command-line choices before anything is read or written.
EXPORT = DEFAULT_EXPORT
OUT_ROOT = DEFAULT_OUT_ROOT

# Most media in the export is a storage *path*, not a full URL.
# Prepending this host turns the path into a downloadable link.
CDN = "https://storage.kindroid.ai/"

# All displayed times use the chosen timezone, including daylight saving.
# main() sets this by calling load_timezone().
EASTERN = None

# Name of the timezone that is in use, for messages.
TZ_NAME = DEFAULT_TZ

# Default label for your own messages in chat transcripts.
# Override with --user-name, for example --user-name "Alex".
USER_NAME = "You"

# Kin IDs listed here are never backed up, even with --all. Empty by
# default. To skip a Kin (for example a test Kin), add its entity_id,
# for example: EXCLUDE_IDS = {"EXAMPLE_KIN_ID"}
EXCLUDE_IDS = set()

# How each chat record type should be labeled in the transcript.
# An empty string means "ordinary text message, no special tag."
MESSAGE_TYPES = {
    "text_message": "",
    "proactive_text_message": "proactive",
    "legacy_message": "legacy",
    "voice_message": "voice",
    "proactive_voice_message": "proactive voice",
    "call_message": "call",
}

# How many times to retry a failed media download before giving up.
RETRIES = 4

# How many media files to download at the same time. Raising this makes a
# full run faster; setting it to 1 makes the script easier to follow.
DOWNLOAD_WORKERS = 8

# Sent with every HTTP request so the server can tell this is a personal backup.
USER_AGENT = "KindroidPersonalBackup/1.0"

# Profile fields we want to show first, with friendly labels.
# Anything else on the Kin still appears later under "Other Settings."
PROFILE_FIELDS = [
    ("ai_name", "Name"),
    ("ai_gender", "Gender"),
    ("created_at", "Created"),
    ("ai_backstory", "Backstory"),
    ("ai_memory", "Key Memories"),
    ("ai_example_message", "Example Message"),
    ("ai_directive", "Response Directive"),
    ("ai_additional_context", "Additional Context"),
    ("custom_avatar_description", "Avatar Description"),
    ("custom_avatar_face_prompt", "Avatar Face Prompt"),
    ("current_scene", "Current Scene"),
    ("developed_context_v1", "Developed Context (Kin's evolving notes)"),
    ("proactive_action_directive", "Proactive Action Directive"),
    ("voice_call_directive", "Voice Call Directive"),
    ("template_id", "Template ID"),
    ("template_share_code", "Template Share Code"),
    ("template_author_notes", "Template Author Notes"),
]

# Shared look for Chat.html and Profile.html. No external fonts or CSS files.
PAGE_CSS = """
body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    max-width: 820px;
    margin: 2em auto;
    padding: 0 1em;
    background: #f6f6f8;
    color: #222;
    line-height: 1.45;
}
h1 { font-weight: 600; }
h2 { font-weight: 600; font-size: 1.15em; margin: 1.6em 0 0.4em; }
.day {
    text-align: center;
    color: #777;
    font-size: 0.85em;
    margin: 1.6em 0 0.6em;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.msg {
    margin: 0.5em 0;
    padding: 0.6em 0.9em;
    border-radius: 14px;
    max-width: 80%;
    white-space: pre-wrap;
    word-wrap: break-word;
}
.user { background: #d8e8ff; margin-left: auto; }
.ai { background: #fff; border: 1px solid #e3e3e8; }
.meta { font-size: 0.75em; color: #888; margin-bottom: 0.2em; }
.tag { background: #eee; border-radius: 6px; padding: 0 0.4em; margin-left: 0.4em; }
.media { text-align: center; margin: 0.8em 0; font-size: 0.9em; }
.media a { color: #3060c0; }
.section {
    background: #fff;
    border: 1px solid #e3e3e8;
    border-radius: 14px;
    padding: 0.8em 1em;
    white-space: pre-wrap;
    word-wrap: break-word;
}
ul.settings { background: #fff; border: 1px solid #e3e3e8; border-radius: 14px; padding: 0.8em 0.8em 0.8em 2em; }
pre.settings {
    background: #fff;
    border: 1px solid #e3e3e8;
    border-radius: 14px;
    padding: 1em;
    overflow: auto;
    font-size: 0.85em;
}
"""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def load_timezone(tz_name):
    """Return a tzinfo for the IANA name tz_name, safely on every platform.

    Windows does not ship the IANA timezone database, so ZoneInfo raises
    ZoneInfoNotFoundError there unless the 'tzdata' package is installed.
    In that case we warn once and fall back to this computer's local
    timezone, or to UTC if even that cannot be determined.
    """
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        try:
            fallback = datetime.now().astimezone().tzinfo or timezone.utc
        except (OSError, ValueError, OverflowError):
            fallback = timezone.utc
        print(
            f"Warning: timezone {tz_name!r} is not available ({type(exc).__name__}). "
            f"Using {fallback} instead. For exact {tz_name} daylight saving rules, "
            "run: pip install tzdata"
        )
        return fallback


def to_eastern(timestamp):
    """Convert a Kindroid timestamp to a timezone-aware Eastern datetime.

    Kindroid stores timestamps as milliseconds since 1970-01-01 UTC
    (for example 1766064600594). If a value looks like seconds instead
    of milliseconds, we leave it as seconds. Returns None if missing.
    """
    if not timestamp:
        return None
    seconds = timestamp / 1000 if timestamp > 10_000_000_000 else timestamp
    utc_time = datetime.fromtimestamp(seconds, tz=timezone.utc)
    return utc_time.astimezone(EASTERN)


def _hour_12(when):
    """Hour on a 12-hour clock with no leading zero, as text (midnight/noon = 12)."""
    return str(when.hour % 12 or 12)


def format_built_at(when):
    """'Built' timestamp for summaries, e.g. '2026.12.25, 4:41 PM EST'.

    Same output as strftime("%Y.%m.%d, %-I:%M %p %Z"), but without the
    "%-I" flag, which Windows does not support.
    """
    return f"{when:%Y.%m.%d}, {_hour_12(when)}:{when:%M %p %Z}"


def format_datetime(when):
    """Numeric dates use the YYYY.MM.DD format."""
    if when is None:
        return "unknown time"
    # The hour has no leading zero (8:05 PM, not 08:05 PM). The "%-I" flag
    # that does this only works on macOS and Linux; Windows raises
    # "Invalid format string". So format the hour ourselves instead.
    return f"{when:%Y.%m.%d}, {_hour_12(when)}:{when:%M:%S %p %Z}"


def format_clock(when):
    """Time of day only, for chat bubbles (the day header already has the date)."""
    if when is None:
        return "unknown time"
    return f"{_hour_12(when)}:{when:%M %p}"


def format_day_header(when):
    """Long-form day label, for example 'Wednesday, December 17, 2025'."""
    if when is None:
        return "Unknown date"
    # when.day is used instead of "%-d", which Windows does not support.
    return f"{when:%A, %B} {when.day}, {when:%Y}"


def resolve_url(raw):
    """Turn an export media value into a full https URL, or None if empty.

    Storage paths may contain spaces (for example a background named
    "mio revised - background image - ...jpg"). Those characters have
    to be percent-encoded or Python's HTTP client will reject the URL.
    """
    if not raw or not isinstance(raw, str):
        return None
    raw = raw.strip()
    if not raw:
        return None
    # Keep slashes and ordinary filename characters unescaped.
    # '%' is also kept so Firebase paths that already use %2F are not
    # double-encoded (that would break the download and return HTTP 403).
    safe = "/%-_.~"
    if raw.startswith("http://") or raw.startswith("https://"):
        parts = urlsplit(raw)
        path = quote(parts.path, safe=safe)
        return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))
    return CDN + quote(raw.lstrip("/"), safe="/-_.~")


def file_extension(raw, default):
    """Pick a file extension from a URL or storage path, such as 'jpg' or 'mp4'."""
    # Strip ?query=... then take the last path segment.
    tail = raw.split("?")[0].split("/")[-1]
    # Firebase URLs sometimes encode slashes as %2F.
    tail = tail.replace("%2F", "/").split("/")[-1]
    if "." in tail:
        return tail.rsplit(".", 1)[-1].lower()
    return default


def media_filename(when, short_id, ext):
    """Build a media file name like 2025.12.17_234548_m6nRz5zg.jpg."""
    if when is None:
        stamp = "unknown_time"
    else:
        stamp = when.strftime("%Y.%m.%d_%H%M%S")
    return f"{stamp}_{short_id}.{ext}"


# Names Windows reserves for devices. A file or folder called CON, NUL,
# COM1, and so on cannot be created on Windows, even with an extension
# (for example "NUL.txt"). Compared case-insensitively.
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{n}" for n in range(1, 10)),
    *(f"LPT{n}" for n in range(1, 10)),
}


def safe_filename(name):
    """Make a folder or file name that is legal on Windows, macOS, and Linux.

    * Replaces < > : " / \\ | ? * and ASCII control characters (0x00-0x1f)
      with an underscore.
    * Removes trailing spaces and dots, which Windows silently drops.
    * Prefixes Windows reserved device names (CON, PRN, AUX, NUL,
      COM1-COM9, LPT1-LPT9) with an underscore.
    """
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name))
    # Windows ignores trailing spaces and dots, and leading/trailing spaces
    # look untidy everywhere, so strip both ends.
    cleaned = cleaned.strip().rstrip(" .")
    if not cleaned:
        return "Unnamed"
    # The reserved check looks at the part before the first dot.
    stem = cleaned.split(".", 1)[0].strip().upper()
    if stem in WINDOWS_RESERVED_NAMES:
        cleaned = "_" + cleaned
    return cleaned


def parse_run_date(text):
    """Parse --date YYYY.MM.DD (hyphens are also accepted) as Eastern time."""
    if not text:
        return datetime.now(EASTERN)
    cleaned = text.strip().replace("-", ".")
    try:
        parsed = datetime.strptime(cleaned, "%Y.%m.%d")
    except ValueError:
        sys.exit(f"Could not parse --date {text!r}. Use YYYY.MM.DD, for example 2026.12.25.")
    return parsed.replace(tzinfo=EASTERN)


def folder_name(kin_name, entity_id, name_counts, run_date):
    """Return the output folder name for one Kin on a given run date.

    Unique names:    'Luna - 2026.12.25'
    Duplicate names: 'Nova (a1B2c3D4) - 2026.12.25'
    """
    base = kin_name or "Unknown"
    if name_counts[base] > 1:
        display = f"{base} ({entity_id[:8]})"
    else:
        display = base
    stamp = run_date.strftime("%Y.%m.%d")
    return f"{display} - {stamp}", display


def lock_down(path):
    """Make a file owner-only readable, or a folder owner-only accessible.

    Skipped on Windows, where Unix permission bits do not apply and the
    folder's own Windows permissions already control access. Also skipped
    quietly if the operating system refuses the change.
    """
    if os.name == "nt":
        return
    try:
        if path.is_dir():
            os.chmod(path, 0o700)
        else:
            os.chmod(path, 0o600)
    except OSError:
        # For example, the output folder's parent belongs to someone else
        # (such as /tmp). Permissions are a nicety; the backup still works.
        pass


# ---------------------------------------------------------------------------
# Reading the export
# ---------------------------------------------------------------------------

def collect_kins():
    """Scan the export once and return every Kin's id, name, and name counts.

    name_counts tells us whether two Kins share a name (for example two Novas)
    so we can add a short id to the folder name.
    """
    kins = []  # list of (entity_id, name)
    name_counts = Counter()
    with EXPORT.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("type") != "entity" or record.get("entity_type") != "ai":
                continue
            data = record.get("data") or {}
            name = data.get("ai_name") or ""
            entity_id = record["entity_id"]
            kins.append((entity_id, name))
            name_counts[name] += 1
    return kins, name_counts


def load_records(entity_ids, entity_type="ai"):
    """Load the entity record plus every other record for the requested ids.

    entity_type should be "ai" for 1-on-1 Kins or "group" for group chats.

    Returns:
        entities: entity_id -> the 'entity' record (settings, backstory, ...)
        records:  entity_id -> list of (raw_line, parsed_object)
    """
    wanted = set(entity_ids)
    entities = {}
    records = {entity_id: [] for entity_id in entity_ids}

    with EXPORT.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            entity_id = record.get("entity_id")
            if entity_id not in wanted:
                continue
            if record.get("entity_type") != entity_type:
                continue
            if record.get("type") == "entity":
                entities[entity_id] = record
            records[entity_id].append((line, record))
    return entities, records


def collect_groups():
    """Return a list of (entity_id, group_name) for every group chat."""
    groups = []
    with EXPORT.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("type") != "entity" or record.get("entity_type") != "group":
                continue
            data = record.get("data") or {}
            name = data.get("group_name") or f"Group ({record['entity_id'][:8]})"
            groups.append((record["entity_id"], name))
    return groups


# ---------------------------------------------------------------------------
# Media download (standard library only — no 'requests' package)
# ---------------------------------------------------------------------------

def download_file(url, dest):
    """Stream a URL to dest. Never opens or displays the file.

    Checks that the number of bytes written matches the server's
    Content-Length header, when that header is present. Retries a few
    times on temporary errors. Returns (ok, byte_count, error_message).
    """
    error = None
    for attempt in range(RETRIES):
        # Write to a .part file first, then rename it, so a crashed download
        # cannot leave a half-finished file with the final name.
        temp = dest.with_suffix(dest.suffix + ".part")
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=60) as response:
                status = getattr(response, "status", 200)
                if status != 200:
                    error = f"HTTP {status}"
                    if status in (403, 404):
                        break
                    raise OSError(error)
                expected = response.headers.get("Content-Length")
                byte_count = 0
                with temp.open("wb") as out:
                    while True:
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        byte_count += len(chunk)
            if expected and int(expected) != byte_count:
                raise OSError(f"size mismatch: got {byte_count} bytes, expected {expected}")
            temp.replace(dest)
            lock_down(dest)
            return True, byte_count, None
        except HTTPError as exc:
            error = f"HTTP {exc.code}"
            temp.unlink(missing_ok=True)
            if exc.code in (403, 404):
                break
            time.sleep(1.5 * (attempt + 1))
        except (URLError, OSError, TimeoutError, ValueError) as exc:
            # ValueError covers http.client.InvalidURL (spaces in a path, etc.).
            error = f"{type(exc).__name__}: {exc}"
            temp.unlink(missing_ok=True)
            time.sleep(1.5 * (attempt + 1))
    return False, 0, error


# ---------------------------------------------------------------------------
# Writing Profile.md and Profile.html from the same sections
# ---------------------------------------------------------------------------

def profile_sections(data):
    """Build a list of (heading, kind, value) used by both profile formats.

    kind is 'text', 'list', or 'json' so the HTML can be styled to match.
    """
    sections = []
    already_shown = set()

    for key, label in PROFILE_FIELDS:
        value = data.get(key)
        if value in (None, "", [], {}):
            continue
        already_shown.add(key)
        if key == "created_at":
            value = format_datetime(to_eastern(value))
        sections.append((label, "text", value))

    # Leftover simple fields (numbers, short strings, booleans).
    other_items = []
    for key, value in sorted(data.items()):
        if key in already_shown:
            continue
        if isinstance(value, (dict, list)) or value in (None, ""):
            continue
        label = key.replace("_", " ")
        other_items.append((label, value))
    if other_items:
        sections.append(("Other Settings", "list", other_items))

    # Nested objects (background settings, animation info, etc.).
    nested = {
        key: value
        for key, value in data.items()
        if isinstance(value, (dict, list)) and value
    }
    if nested:
        sections.append(
            (
                "Structured Settings",
                "json",
                json.dumps(nested, indent=2, ensure_ascii=False),
            )
        )
    return sections


def render_profile_markdown(display_name, sections):
    """Turn profile sections into a Markdown string."""
    lines = [f"# {display_name}: Profile", ""]
    for heading, kind, value in sections:
        lines.append(f"## {heading}")
        lines.append("")
        if kind == "text":
            lines.append(str(value))
            lines.append("")
        elif kind == "list":
            for label, item in value:
                lines.append(f"- **{label}**: {item}")
            lines.append("")
        elif kind == "json":
            lines.append("```json")
            lines.append(value)
            lines.append("```")
            lines.append("")
    return "\n".join(lines)


def render_profile_html(display_name, sections):
    """Turn the same sections into a simple HTML page that matches Chat.html."""
    parts = [
        "<!doctype html>",
        "<html>",
        "<head>",
        "<meta charset='utf-8'>",
        f"<title>{html.escape(display_name)}: Profile</title>",
        f"<style>{PAGE_CSS}</style>",
        "</head>",
        "<body>",
        f"<h1>{html.escape(display_name)}: Profile</h1>",
    ]
    for heading, kind, value in sections:
        parts.append(f"<h2>{html.escape(heading)}</h2>")
        if kind == "text":
            parts.append(f"<div class='section'>{html.escape(str(value))}</div>")
        elif kind == "list":
            parts.append("<ul class='settings'>")
            for label, item in value:
                parts.append(
                    f"<li><strong>{html.escape(str(label))}:</strong> "
                    f"{html.escape(str(item))}</li>"
                )
            parts.append("</ul>")
        elif kind == "json":
            parts.append(f"<pre class='settings'>{html.escape(value)}</pre>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Building one Kin folder
# ---------------------------------------------------------------------------

def collect_media_jobs(data, records):
    """Return (download jobs, timeline entries, messages, journal entries).

    A download job is (subfolder, filename, url).
    A timeline entry is (timestamp, label, relative_path) so Chat.html
    can insert a relative link at the right moment in the conversation.
    """
    messages = []
    journals = []
    jobs = []
    timeline = []

    for _raw_line, record in records:
        record_type = record.get("type")
        payload = record.get("data") or {}

        if record_type in MESSAGE_TYPES:
            messages.append(record)
            continue

        if record_type == "journal_entry":
            journals.append(payload)
            continue

        if record_type == "selfie" and payload.get("url"):
            when = to_eastern(payload.get("timestamp"))
            short_id = (payload.get("id") or record.get("record_id") or "x")[:8]
            filename = media_filename(when, short_id, file_extension(payload["url"], "jpg"))
            jobs.append(("Selfies", filename, resolve_url(payload["url"])))
            timeline.append((payload.get("timestamp"), "Selfie", f"Selfies/{filename}"))
            continue

        if record_type == "video_selfie" and payload.get("video_url"):
            when = to_eastern(payload.get("timestamp"))
            short_id = (payload.get("id") or "x")[:8]
            filename = media_filename(
                when, short_id, file_extension(payload["video_url"], "mp4")
            )
            jobs.append(("Videos", filename, resolve_url(payload["video_url"])))
            timeline.append((payload.get("timestamp"), "Video", f"Videos/{filename}"))
            # The still image that was used to generate the video, if present.
            if payload.get("image_url"):
                still_name = media_filename(
                    when,
                    f"{short_id}_source",
                    file_extension(payload["image_url"], "png"),
                )
                jobs.append(("Videos", still_name, resolve_url(payload["image_url"])))
            continue

        if record_type == "saved_avatar":
            url = payload.get("custom_avatar_url")
            if url:
                slot = payload.get("slot")
                jobs.append(avatar_job(f"saved_avatar_{slot}", url))

    # Avatar, chat background, and optional talking/idle animations
    # live on the Kin's entity record, not as separate selfie rows.
    if data.get("custom_avatar_url"):
        jobs.append(avatar_job("avatar", data["custom_avatar_url"]))

    background = data.get("background_settings") or {}
    if isinstance(background, dict) and background.get("background_url"):
        jobs.append(avatar_job("background", background["background_url"]))

    animation = data.get("custom_avatar_animation") or {}
    if isinstance(animation, dict):
        for key, value in animation.items():
            if isinstance(value, dict) and value.get("url"):
                jobs.append(avatar_job(f"animation_{key}", value["url"]))

    return jobs, timeline, messages, journals


def avatar_job(label, raw_url):
    """Make a download job for an avatar or background image.

    Many of these URLs contain a 13-digit millisecond timestamp in the
    path, which we use so the file name still sorts by date.
    """
    when = None
    match = re.search(r"(\d{13})", raw_url)
    if match:
        when = to_eastern(int(match.group(1)))
    filename = media_filename(when, label, file_extension(raw_url, "png"))
    return ("Avatars", filename, resolve_url(raw_url))


def write_chat(root, display_name, kin_name, messages, timeline, name_lookup=None):
    """Write Chat.html and Chat.txt in chronological order, Eastern time.

    name_lookup is an optional dict of entity_id -> Kin name. Group chats
    use it when a message has a sender_ai_id but no sender_name.
    """
    messages = sorted(messages, key=lambda record: record.get("timestamp") or 0)

    # Merge messages and media into one timeline so selfies appear
    # next to the chat that was happening when they were taken.
    items = [("message", record.get("timestamp") or 0, record) for record in messages]
    for timestamp, label, relative_path in timeline:
        items.append(("media", timestamp or 0, (label, relative_path)))
    items.sort(key=lambda item: item[1])

    first = format_datetime(to_eastern(messages[0]["timestamp"])) if messages else ""
    last = format_datetime(to_eastern(messages[-1]["timestamp"])) if messages else ""

    html_parts = [
        "<!doctype html>",
        "<html>",
        "<head>",
        "<meta charset='utf-8'>",
        f"<title>{html.escape(display_name)}: Chat</title>",
        f"<style>{PAGE_CSS}</style>",
        "</head>",
        "<body>",
        f"<h1>{html.escape(display_name)}</h1>",
        f"<p>{len(messages)} messages, {html.escape(first)} to {html.escape(last)}. Times are Eastern.</p>",
    ]
    text_parts = [
        f"{display_name}: Chat transcript ({len(messages)} messages, Eastern Time)",
        "=" * 60,
    ]

    last_day = None
    for kind, timestamp, payload in items:
        when = to_eastern(timestamp)
        day = format_day_header(when)
        if day != last_day:
            html_parts.append(f"<div class='day'>{html.escape(day)}</div>")
            text_parts.append("")
            text_parts.append(f"--- {day} ---")
            last_day = day

        if kind == "media":
            label, relative_path = payload
            filename = relative_path.split("/")[-1]
            clock = format_clock(when)
            html_parts.append(
                f"<div class='media'>📎 {html.escape(label)}: "
                f"<a href='{html.escape(relative_path)}'>{html.escape(filename)}</a> "
                f"<span class='meta'>{html.escape(clock)}</span></div>"
            )
            text_parts.append(f"[{clock}] [{label}: {relative_path}]")
            continue

        record = payload
        if record.get("sender_type") == "user":
            speaker = USER_NAME
            css_class = "user"
        else:
            # Kindroid messages, including proactive / voice / call ones.
            # In a group chat several Kins speak, so the name on the
            # message (or a lookup from sender_ai_id) is what we show.
            speaker = record.get("sender_name")
            if not speaker and name_lookup:
                speaker = name_lookup.get(record.get("sender_ai_id"))
            if not speaker:
                speaker = kin_name
            css_class = "ai"
        tag = MESSAGE_TYPES.get(record.get("type"), "")
        body = record.get("message") or ""
        clock = format_clock(when)
        tag_html = f"<span class='tag'>{html.escape(tag)}</span>" if tag else ""
        html_parts.append(
            f"<div class='msg {css_class}'>"
            f"<div class='meta'>{html.escape(speaker)} · {html.escape(clock)}{tag_html}</div>"
            f"{html.escape(body)}</div>"
        )
        tag_text = f" ({tag})" if tag else ""
        text_parts.append(f"[{clock}] {speaker}{tag_text}: {body}")

    html_parts.append("</body></html>")
    (root / "Chat.html").write_text("\n".join(html_parts) + "\n", encoding="utf-8")
    (root / "Chat.txt").write_text("\n".join(text_parts) + "\n", encoding="utf-8")


def write_journal(root, display_name, journals):
    """Write Journal.md if this Kin has any journal entries."""
    if not journals:
        return
    lines = [f"# {display_name}: Journal", ""]
    journals = sorted(
        journals,
        key=lambda entry: entry.get("timestamp") or entry.get("created_at") or 0,
    )
    for entry in journals:
        when = to_eastern(entry.get("timestamp") or entry.get("created_at"))
        body = (
            entry.get("content")
            or entry.get("text")
            or entry.get("entry")
            or json.dumps(entry, ensure_ascii=False)
        )
        lines.append(f"## {format_datetime(when)}")
        lines.append("")
        lines.append(body)
        lines.append("")
    (root / "Journal.md").write_text("\n".join(lines), encoding="utf-8")


def download_jobs(jobs, root):
    """Download every media file, several at a time.

    ThreadPoolExecutor is part of the standard library. Each worker
    calls download_file for a different URL so a full run is not stuck
    waiting on one file at a time. Returns (results, failures).
    """
    results = Counter()
    failures = []
    if not jobs:
        return results, failures

    def one_job(job):
        subfolder, filename, url = job
        dest = root / subfolder / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not url:
            return False, subfolder, filename, 0, "missing URL"
        ok, byte_count, error = download_file(url, dest)
        return ok, subfolder, filename, byte_count, error

    total = len(jobs)
    finished = 0
    with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
        futures = [pool.submit(one_job, job) for job in jobs]
        for future in as_completed(futures):
            ok, subfolder, filename, byte_count, error = future.result()
            finished += 1
            if ok:
                results[subfolder] += 1
                results[subfolder + "_bytes"] += byte_count
            else:
                failures.append(f"{subfolder}/{filename}: {error}")
            if finished == total or finished % 20 == 0:
                print(f"  media {finished}/{total}")
    return results, failures


def folder_is_complete(root):
    """True if this folder already exists and its Summary lists 0 failures."""
    summary = root / "Summary.txt"
    if not root.is_dir() or not summary.is_file():
        return False
    text = summary.read_text(encoding="utf-8")
    return "Failures: 0" in text


def build_kin(entity_id, entity, records, name_counts, run_date):
    """Create one Kin's backup folder and return its Path."""
    data = entity.get("data") or {}
    kin_name = data.get("ai_name") or "Unknown"
    output_name, display_name = folder_name(kin_name, entity_id, name_counts, run_date)
    root = OUT_ROOT / safe_filename(output_name)

    for subfolder in ("Selfies", "Videos", "Avatars", "raw"):
        (root / subfolder).mkdir(parents=True, exist_ok=True)

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    lock_down(OUT_ROOT)

    # Keep a raw copy of every export line that belongs to this Kin.
    raw_path = root / "raw" / f"{safe_filename(display_name)}.jsonl"
    raw_path.write_text("".join(
        line if line.endswith("\n") else line + "\n"
        for line, _record in records
    ), encoding="utf-8")

    jobs, timeline, messages, journals = collect_media_jobs(data, records)

    print(f"  {len(jobs)} media file(s) to download")
    results, failures = download_jobs(jobs, root)

    write_chat(root, display_name, kin_name, messages, timeline)
    sections = profile_sections(data)
    (root / "Profile.md").write_text(render_profile_markdown(display_name, sections), encoding="utf-8")
    (root / "Profile.html").write_text(render_profile_html(display_name, sections), encoding="utf-8")
    write_journal(root, display_name, journals)

    total_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    type_counts = Counter(record["type"] for record in messages)
    type_summary = ", ".join(f"{key}={count}" for key, count in type_counts.items())
    built_at = format_built_at(datetime.now(EASTERN))

    summary_lines = [
        f"Kindroid backup: {display_name}  (entity_id {entity_id})",
        f"Folder: {output_name}",
        f"Built {built_at}",
        "",
        f"Messages: {len(messages)}  ({type_summary})",
        f"Journal entries: {len(journals)}",
        f"Selfies: {results['Selfies']} files, {results['Selfies_bytes'] / 1_000_000:.2f} MB",
        f"Videos (incl. source stills): {results['Videos']} files, {results['Videos_bytes'] / 1_000_000:.2f} MB",
        f"Avatars/backgrounds: {results['Avatars']} files, {results['Avatars_bytes'] / 1_000_000:.2f} MB",
        f"Total folder size: {total_bytes / 1_000_000:.2f} MB",
        f"Failures: {len(failures)}",
    ]
    summary_lines.extend(f"  - {item}" for item in failures)
    (root / "Summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    lock_down(OUT_ROOT.parent)
    lock_down(OUT_ROOT)
    lock_down(root)
    for path in root.rglob("*"):
        lock_down(path)

    print("\n".join(summary_lines))
    return root


# ---------------------------------------------------------------------------
# Group chats
# ---------------------------------------------------------------------------

def group_chats_root(run_date):
    """Parent folder for all group chats on a given run date."""
    return OUT_ROOT / f"Group Chats - {run_date:%Y.%m.%d}"


def build_group(entity_id, entity, records, run_date, name_lookup):
    """Write one group chat folder: Chat.html, Chat.txt, and raw jsonl."""
    data = entity.get("data") or {}
    name = data.get("group_name") or f"Group ({entity_id[:8]})"
    root = group_chats_root(run_date) / safe_filename(name)
    (root / "raw").mkdir(parents=True, exist_ok=True)

    raw_path = root / "raw" / f"{safe_filename(name)}.jsonl"
    raw_path.write_text("".join(
        line if line.endswith("\n") else line + "\n"
        for line, _record in records
    ), encoding="utf-8")

    messages = [
        record for _line, record in records
        if record.get("type") in MESSAGE_TYPES
    ]
    write_chat(root, name, name, messages, timeline=[], name_lookup=name_lookup)

    type_counts = Counter(record["type"] for record in messages)
    type_summary = ", ".join(f"{key}={count}" for key, count in type_counts.items())
    total_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    built_at = format_built_at(datetime.now(EASTERN))
    members = data.get("group_ais") or []
    member_names = [name_lookup.get(item, item) for item in members]
    summary_lines = [
        f"Kindroid group chat: {name}  (entity_id {entity_id})",
        f"Folder: Group Chats - {run_date:%Y.%m.%d}/{name}",
        f"Built {built_at}",
        "",
        f"Members: {', '.join(member_names) if member_names else '(none listed)'}",
        f"Messages: {len(messages)}  ({type_summary})",
        f"Total folder size: {total_bytes / 1_000_000:.2f} MB",
        "Failures: 0",
    ]
    (root / "Summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    lock_down(group_chats_root(run_date))
    lock_down(root)
    for path in root.rglob("*"):
        lock_down(path)
    print("\n".join(summary_lines))
    return root


# ---------------------------------------------------------------------------
# Backup-wide summary
# ---------------------------------------------------------------------------

def _mb(byte_count):
    return byte_count / 1_000_000


def parse_kin_summary(folder):
    """Pull counts out of a Kin or group Summary.txt, plus the folder size."""
    info = {
        "name": folder.name,
        "path": folder,
        "bytes": sum(path.stat().st_size for path in folder.rglob("*") if path.is_file()),
        "messages": 0,
        "journals": 0,
        "selfies": 0,
        "selfie_bytes": 0,
        "videos": 0,
        "video_bytes": 0,
        "failures": 0,
        "failure_lines": [],
    }
    summary = folder / "Summary.txt"
    if not summary.is_file():
        info["failures"] = -1
        info["failure_lines"] = ["missing Summary.txt"]
        return info
    lines = summary.read_text(encoding="utf-8").splitlines()
    in_failure_list = False
    for line in lines:
        if line.startswith("Messages:"):
            # "Messages: 87  (text_message=87)"
            try:
                info["messages"] = int(line.split(":", 1)[1].strip().split()[0])
            except ValueError:
                pass
        elif line.startswith("Journal entries:"):
            try:
                info["journals"] = int(line.split(":", 1)[1].strip().split()[0])
            except ValueError:
                pass
        elif line.startswith("Selfies:"):
            try:
                info["selfies"] = int(line.split(":", 1)[1].strip().split()[0])
            except ValueError:
                pass
        elif line.startswith("Videos"):
            try:
                info["videos"] = int(line.split(":", 1)[1].strip().split()[0])
            except ValueError:
                pass
        elif line.startswith("Failures:"):
            try:
                info["failures"] = int(line.split(":", 1)[1].strip().split()[0])
            except ValueError:
                pass
            in_failure_list = True
        elif in_failure_list and line.startswith("  - "):
            info["failure_lines"].append(line[4:])
    selfie_dir = folder / "Selfies"
    video_dir = folder / "Videos"
    if selfie_dir.is_dir():
        info["selfie_bytes"] = sum(p.stat().st_size for p in selfie_dir.iterdir() if p.is_file())
    if video_dir.is_dir():
        info["video_bytes"] = sum(p.stat().st_size for p in video_dir.iterdir() if p.is_file())
    return info


def write_backup_summary(run_date):
    """Write Backup Summary - YYYY.MM.DD.txt and .html at the backup root."""
    stamp = run_date.strftime("%Y.%m.%d")
    kin_folders = []
    group_root = group_chats_root(run_date)
    for path in sorted(OUT_ROOT.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_dir():
            continue
        if path.name.startswith("Group Chats"):
            continue
        if path.name.endswith(f" - {stamp}"):
            kin_folders.append(path)

    kins = [parse_kin_summary(folder) for folder in kin_folders]
    kins.sort(key=lambda info: (-info["bytes"], info["name"].lower()))
    groups = []
    if group_root.is_dir():
        groups = [
            parse_kin_summary(folder)
            for folder in sorted(group_root.iterdir(), key=lambda p: p.name.lower())
            if folder.is_dir()
        ]

    def totals(rows):
        return {
            "messages": sum(r["messages"] for r in rows),
            "journals": sum(r["journals"] for r in rows),
            "selfies": sum(r["selfies"] for r in rows),
            "selfie_bytes": sum(r["selfie_bytes"] for r in rows),
            "videos": sum(r["videos"] for r in rows),
            "video_bytes": sum(r["video_bytes"] for r in rows),
            "bytes": sum(r["bytes"] for r in rows),
            "failures": sum(max(r["failures"], 0) for r in rows),
        }

    kin_tot = totals(kins)
    group_tot = totals(groups)
    built_at = format_built_at(datetime.now(EASTERN))
    failure_rows = [r for r in kins + groups if r["failures"]]

    lines = [
        f"Kindroid Backup Summary — {stamp}",
        f"Built {built_at}",
    ]
    if EXCLUDE_IDS:
        sep = ", "
        lines.append(
            f"Excluded Kin IDs (listed in EXCLUDE_IDS): {sep.join(sorted(EXCLUDE_IDS))}"
        )
    lines.extend([
        "",
        f"Kins: {len(kins)}",
        f"  Messages: {kin_tot['messages']}",
        f"  Journal entries: {kin_tot['journals']}",
        f"  Selfies: {kin_tot['selfies']} ({_mb(kin_tot['selfie_bytes']):.2f} MB)",
        f"  Videos (incl. source stills): {kin_tot['videos']} ({_mb(kin_tot['video_bytes']):.2f} MB)",
        f"  Total size: {_mb(kin_tot['bytes']):.2f} MB",
        f"  Failures / dead links: {kin_tot['failures']}",
        "",
        f"Group chats: {len(groups)}",
        f"  Messages: {group_tot['messages']}",
        f"  Total size: {_mb(group_tot['bytes']):.2f} MB",
        "",
        "Per-Kin details (largest first)",
        "--------------------------------",
        "Name | messages | journals | selfies | selfie_MB | videos | video_MB | total_MB | failures",
    ])
    for row in kins:
        # Show the Kin name without the trailing ' - YYYY.MM.DD'.
        label = row["name"]
        suffix = f" - {stamp}"
        if label.endswith(suffix):
            label = label[: -len(suffix)]
        lines.append(
            f"{label} | {row['messages']} | {row['journals']} | {row['selfies']} | "
            f"{_mb(row['selfie_bytes']):.2f} | {row['videos']} | {_mb(row['video_bytes']):.2f} | "
            f"{_mb(row['bytes']):.2f} | {row['failures']}"
        )
    lines.append(
        f"TOTAL | {kin_tot['messages']} | {kin_tot['journals']} | {kin_tot['selfies']} | "
        f"{_mb(kin_tot['selfie_bytes']):.2f} | {kin_tot['videos']} | {_mb(kin_tot['video_bytes']):.2f} | "
        f"{_mb(kin_tot['bytes']):.2f} | {kin_tot['failures']}"
    )

    if groups:
        lines.extend(["", "Group chats", "-----------"])
        for row in groups:
            lines.append(
                f"{row['name']} | messages={row['messages']} | {_mb(row['bytes']):.2f} MB"
            )
        lines.append(f"TOTAL | messages={group_tot['messages']} | {_mb(group_tot['bytes']):.2f} MB")

    if failure_rows:
        lines.extend(["", "Failures / dead links", "---------------------"])
        for row in failure_rows:
            lines.append(f"{row['name']}: {row['failures']}")
            for item in row["failure_lines"]:
                lines.append(f"  - {item}")
    else:
        lines.extend(["", "Failures / dead links: none"])

    text_path = OUT_ROOT / f"Backup Summary - {stamp}.txt"
    text_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # A simple HTML version of the same table, styled like Chat.html.
    def cells(values):
        return "".join(f"<td>{html.escape(str(v))}</td>" for v in values)

    excluded_note = ""
    if EXCLUDE_IDS:
        excluded_note = (
            " Excluded Kin IDs (listed in EXCLUDE_IDS): "
            + html.escape(", ".join(sorted(EXCLUDE_IDS)))
            + "."
        )
    html_parts = [
        "<!doctype html>",
        "<html><head><meta charset='utf-8'>",
        f"<title>Kindroid Backup Summary — {stamp}</title>",
        f"<style>{PAGE_CSS}",
        "table { border-collapse: collapse; width: 100%; background: #fff; }",
        "th, td { border: 1px solid #e3e3e8; padding: 0.35em 0.55em; text-align: left; }",
        "th { background: #eef2f8; }",
        "td.num { text-align: right; font-variant-numeric: tabular-nums; }",
        "tr.total { font-weight: 600; }",
        "</style></head><body>",
        f"<h1>Kindroid Backup Summary — {stamp}</h1>",
        f"<p>Built {html.escape(built_at)}.{excluded_note}</p>",
        f"<p>Kins: {len(kins)}. Messages: {kin_tot['messages']}. "
        f"Selfies: {kin_tot['selfies']} ({_mb(kin_tot['selfie_bytes']):.2f} MB). "
        f"Videos: {kin_tot['videos']} ({_mb(kin_tot['video_bytes']):.2f} MB). "
        f"Total: {_mb(kin_tot['bytes']):.2f} MB. Failures: {kin_tot['failures']}.</p>",
        f"<p>Group chats: {len(groups)}. Messages: {group_tot['messages']}. "
        f"Total: {_mb(group_tot['bytes']):.2f} MB.</p>",
        "<h2>Per-Kin details (largest first)</h2>",
        "<table><thead><tr>"
        "<th>Kin</th><th>messages</th><th>journals</th><th>selfies</th>"
        "<th>selfie_MB</th><th>videos</th><th>video_MB</th><th>total_MB</th><th>failures</th>"
        "</tr></thead><tbody>",
    ]
    for row in kins:
        label = row["name"]
        suffix = f" - {stamp}"
        if label.endswith(suffix):
            label = label[: -len(suffix)]
        html_parts.append(
            "<tr>"
            + f"<td>{html.escape(label)}</td>"
            + f"<td class='num'>{row['messages']}</td>"
            + f"<td class='num'>{row['journals']}</td>"
            + f"<td class='num'>{row['selfies']}</td>"
            + f"<td class='num'>{_mb(row['selfie_bytes']):.2f}</td>"
            + f"<td class='num'>{row['videos']}</td>"
            + f"<td class='num'>{_mb(row['video_bytes']):.2f}</td>"
            + f"<td class='num'>{_mb(row['bytes']):.2f}</td>"
            + f"<td class='num'>{row['failures']}</td>"
            + "</tr>"
        )
    html_parts.append(
        "<tr class='total'><td>TOTAL</td>"
        + f"<td class='num'>{kin_tot['messages']}</td>"
        + f"<td class='num'>{kin_tot['journals']}</td>"
        + f"<td class='num'>{kin_tot['selfies']}</td>"
        + f"<td class='num'>{_mb(kin_tot['selfie_bytes']):.2f}</td>"
        + f"<td class='num'>{kin_tot['videos']}</td>"
        + f"<td class='num'>{_mb(kin_tot['video_bytes']):.2f}</td>"
        + f"<td class='num'>{_mb(kin_tot['bytes']):.2f}</td>"
        + f"<td class='num'>{kin_tot['failures']}</td></tr>"
    )
    html_parts.append("</tbody></table>")
    if groups:
        html_parts.append("<h2>Group chats</h2><table><thead><tr><th>Group</th><th>messages</th><th>total_MB</th></tr></thead><tbody>")
        for row in groups:
            html_parts.append(
                "<tr>"
                + f"<td>{html.escape(row['name'])}</td>"
                + f"<td class='num'>{row['messages']}</td>"
                + f"<td class='num'>{_mb(row['bytes']):.2f}</td></tr>"
            )
        html_parts.append(
            "<tr class='total'><td>TOTAL</td>"
            + f"<td class='num'>{group_tot['messages']}</td>"
            + f"<td class='num'>{_mb(group_tot['bytes']):.2f}</td></tr></tbody></table>"
        )
    if failure_rows:
        html_parts.append("<h2>Failures / dead links</h2><ul>")
        for row in failure_rows:
            html_parts.append(f"<li>{html.escape(row['name'])}: {row['failures']}<ul>")
            for item in row["failure_lines"]:
                html_parts.append(f"<li>{html.escape(item)}</li>")
            html_parts.append("</ul></li>")
        html_parts.append("</ul>")
    else:
        html_parts.append("<p>Failures / dead links: none.</p>")
    html_parts.append("</body></html>")
    html_path = OUT_ROOT / f"Backup Summary - {stamp}.html"
    html_path.write_text("\n".join(html_parts) + "\n", encoding="utf-8")
    lock_down(text_path)
    lock_down(html_path)
    print(f"Wrote {text_path}")
    print(f"Wrote {html_path}")
    return text_path, html_path


# ---------------------------------------------------------------------------
# Command-line interface
# ---------------------------------------------------------------------------

def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Build a readable backup folder for one or more Kindroid Kins."
    )
    parser.add_argument(
        "entity_ids",
        nargs="*",
        help="One or more Kin entity_id values (the 20-character id from the export).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Process every Kin (except EXCLUDE_IDS) and every group chat.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the folder names that would be created, and exit. No downloads.",
    )
    parser.add_argument(
        "--date",
        metavar="YYYY.MM.DD",
        help="Backup run date used in folder names. Defaults to today in America/New_York.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip a Kin or group whose folder already exists with Failures: 0.",
    )
    parser.add_argument(
        "--export",
        metavar="PATH",
        help=f"Path to the Kindroid .jsonl export file. Default: {DEFAULT_EXPORT}",
    )
    parser.add_argument(
        "--out",
        metavar="DIR",
        help=f"Output root folder for the backup. Default: {DEFAULT_OUT_ROOT}",
    )
    parser.add_argument(
        "--tz",
        metavar="IANA_NAME",
        default=DEFAULT_TZ,
        help=f"Timezone for displayed times and the run date. Default: {DEFAULT_TZ}",
    )
    parser.add_argument(
        "--user-name",
        metavar="NAME",
        default=USER_NAME,
        help=f"Label for your own messages in Chat.txt and Chat.html. Default: {USER_NAME}",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="Only write Backup Summary - YYYY.MM.DD.txt/.html from existing folders.",
    )
    return parser.parse_args(argv)


def configure_console():
    """Keep emoji and special characters from crashing a Windows console.

    A Windows console window often uses cp1252, and printing a character
    it cannot show raises UnicodeEncodeError. Replacing such characters
    with "?" on screen is harmless; the saved files are still UTF-8.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    global EXPORT, OUT_ROOT, EASTERN, TZ_NAME, USER_NAME
    configure_console()
    args = parse_args(argv if argv is not None else sys.argv[1:])

    # Command-line paths win; otherwise the defaults at the top are used.
    # expanduser() turns a leading "~" into the home folder.
    if args.export:
        EXPORT = Path(args.export).expanduser()
    if args.out:
        OUT_ROOT = Path(args.out).expanduser()

    if not EXPORT.is_file():
        sys.exit(
            f"Could not find the Kindroid export file: {EXPORT}\n"
            "Pass the path to your .jsonl export with --export, for example:\n"
            '  Windows: python build_backup_crossplatform_2026.12.25.py --export "C:\\path\\to\\export.jsonl" --out "C:\\path\\to\\Kindroid Backup" --all\n'
            '  macOS/Linux: python3 build_backup_crossplatform_2026.12.25.py --export "/path/to/export.jsonl" --out "/path/to/Kindroid Backup" --all'
        )

    USER_NAME = args.user_name or "You"

    TZ_NAME = args.tz or DEFAULT_TZ
    EASTERN = load_timezone(TZ_NAME)
    run_date = parse_run_date(args.date)

    kins, name_counts = collect_kins()
    groups = collect_groups()
    known_ids = {entity_id for entity_id, _name in kins}
    name_lookup = {entity_id: name for entity_id, name in kins}

    if args.summary_only:
        write_backup_summary(run_date)
        return

    if args.all:
        selected_ids = [entity_id for entity_id, _name in kins]
        selected_groups = [entity_id for entity_id, _name in groups]
    else:
        selected_ids = args.entity_ids
        # Group export is part of --all. For a one-off Kin run we leave groups alone.
        selected_groups = []

    if not selected_ids and not selected_groups:
        sys.exit("Please pass one or more entity_id values, or use --all. See --help.")

    # Honour the EXCLUDE_IDS list before anything is written.
    skipped = [entity_id for entity_id in selected_ids if entity_id in EXCLUDE_IDS]
    for entity_id in skipped:
        print(
            f"Skipping {entity_id}: excluded in config "
            "(listed in EXCLUDE_IDS at the top of the script)."
        )
    selected_ids = [entity_id for entity_id in selected_ids if entity_id not in EXCLUDE_IDS]

    if args.dry_run:
        print(f"Dry run — {len(selected_ids)} Kin folder(s) for {run_date:%Y.%m.%d}:")
        folder_names = []
        for entity_id in selected_ids:
            name = name_lookup.get(entity_id)
            if name is None and entity_id not in known_ids:
                print(f"  !! {entity_id} not found in the export")
                continue
            output_name, _display = folder_name(name, entity_id, name_counts, run_date)
            folder_names.append(output_name)
        for output_name in sorted(folder_names, key=str.lower):
            print(f"  {output_name}")
        if selected_groups:
            print(f"Group chats — {len(selected_groups)} under Group Chats - {run_date:%Y.%m.%d}/:")
            for _entity_id, name in sorted(groups, key=lambda item: item[1].lower()):
                if _entity_id in selected_groups:
                    print(f"  Group Chats - {run_date:%Y.%m.%d}/{name}")
        return

    if selected_ids:
        entities, records = load_records(selected_ids, entity_type="ai")
        for entity_id in selected_ids:
            if entity_id not in entities:
                print(f"!! {entity_id} not found in the export")
                continue
            data = entities[entity_id].get("data") or {}
            output_name, _display = folder_name(
                data.get("ai_name") or "Unknown",
                entity_id,
                name_counts,
                run_date,
            )
            dest = OUT_ROOT / safe_filename(output_name)
            if args.skip_existing and folder_is_complete(dest):
                print()
                print(f"=== {entity_id} ===")
                print(f"Skipping {output_name}: folder already complete.")
                continue
            print()
            print(f"=== {entity_id} ===")
            build_kin(
                entity_id,
                entities[entity_id],
                records[entity_id],
                name_counts,
                run_date,
            )

    if selected_groups:
        group_entities, group_records = load_records(selected_groups, entity_type="group")
        for entity_id, name in groups:
            if entity_id not in selected_groups:
                continue
            if entity_id not in group_entities:
                print(f"!! group {entity_id} not found in the export")
                continue
            dest = group_chats_root(run_date) / safe_filename(name)
            if args.skip_existing and folder_is_complete(dest):
                print()
                print(f"=== group {entity_id} ===")
                print(f"Skipping Group Chats - {run_date:%Y.%m.%d}/{name}: folder already complete.")
                continue
            print()
            print(f"=== group {entity_id} ===")
            build_group(
                entity_id,
                group_entities[entity_id],
                group_records[entity_id],
                run_date,
                name_lookup,
            )

    write_backup_summary(run_date)



if __name__ == "__main__":
    main()
