"""Mirror a small public feed, independently of private bot updates."""
import asyncio
import hashlib
import json
import logging
import re
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import aiohttp

from bot import config, db

URL = "https://t.me/s/berezhny_dialog"
KEY = "public_channel_v1"
MAX_BYTES = 2 * 1024 * 1024
logger = logging.getLogger(__name__)


class Preview(HTMLParser):
    """Read only complete messages attributed to this channel in the public preview."""

    def __init__(self):
        super().__init__()
        self.posts = {}
        self.depth = 0
        self.post_id = None
        self.text_depth = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = (values.get("class") or "").split()
        if tag == "div":
            self.depth += 1
            if "data-post" in values:
                match = re.fullmatch(r"berezhny_dialog/([1-9][0-9]{0,9})", values["data-post"] or "", re.I)
                self.post_id = match[1] if match else None
                self.post_depth = self.depth
                self.text_depth = None
                self.parts = []
                self.media = []
                self.round = False
                self.player = None
                self.date = None
                self.skip = False
        if not self.post_id:
            return
        if "tgme_widget_message_forwarded_from" in classes or "tg-spoiler" in classes or tag == "tg-spoiler":
            self.skip = True
        if tag == "div" and "tgme_widget_message_text" in classes:
            self.text_depth = self.depth
        if any("roundvideo" in c or "video_note" in c or "round_video" in c for c in classes):
            self.round = True
        if "tgme_widget_message_photo_wrap" in classes or "tgme_widget_message_photo" in classes:
            match = re.search(r"""url\(\s*['"]?([^'")\s]+)""", values.get("style") or "")
            if match:
                self.attach("photo", match[1])
        if tag in ("audio", "video"):
            self.player = "voice" if tag == "audio" else "round" if self.round else "video"
            self.attach(self.player, values.get("src") or values.get("data-src"))
        if tag == "source" and self.post_id and self.player:
            self.attach(self.player, values.get("src"))
        if tag == "br" and self.text_depth:
            self.parts.append("\n")
        if tag == "time" and values.get("datetime"):
            try:
                stamp = datetime.fromisoformat(values["datetime"].replace("Z", "+00:00"))
                if stamp.tzinfo:
                    self.date = stamp.isoformat()
            except ValueError:
                pass

    def attach(self, kind, url):
        if not url or len(url) > 2048 or not re.fullmatch(
            r"https://cdn[0-9]+\.(?:cdn-telegram\.org|telegram-cdn\.org|telesco\.pe)/file/[a-zA-Z0-9_.~%+=/?&-]+", url
        ):
            return
        item = (kind, url)
        if len(self.media) < 10 and item not in self.media:
            self.media.append(item)

    def handle_data(self, data):
        if self.post_id and self.text_depth:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("audio", "video"):
            self.player = None
        if tag != "div":
            return
        if self.depth == self.text_depth:
            self.text_depth = None
        if self.post_id and self.depth == self.post_depth:
            text = re.sub(r"\n{3,}", "\n\n", "".join(self.parts).strip())
            if self.date and not self.skip and len(text) <= 8192 and (text or self.media):
                self.posts[self.post_id] = {"id": self.post_id, "date": self.date, "text": text, "sources": self.media}
            self.post_id = None
        self.depth -= 1


def parse_preview(html):
    parser = Preview()
    parser.feed(html)
    parser.close()
    if not parser.posts:
        raise ValueError("No readable channel posts")
    return [parser.posts[key] for key in sorted(parser.posts, key=int, reverse=True)[:3]]


def media_extension(kind, header):
    if kind == "photo":
        if header.startswith(b"\xff\xd8\xff"):
            return "jpg"
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
            return "webp"
    elif kind == "voice":
        if header.startswith(b"OggS"):
            return "ogg"
        if header.startswith((b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
            return "mp3"
        if header[4:8] == b"ftyp":
            return "m4a"
    elif header[4:8] == b"ftyp":
        return "mp4"
    raise ValueError("Unsupported attachment")


def media_hosts(url):
    """Keep the Telegram shard and signed file path intact across equivalent CDN hosts."""
    match = re.fullmatch(r"(https://cdn[0-9]+)\.(?:cdn-telegram\.org|telesco\.pe)(/file/[^#]+)", url)
    if not match:
        return (url,)
    return tuple(match[1] + "." + domain + match[2] for domain in ("cdn-telegram.org", "telesco.pe"))


async def download(session, folder, kind, url, budget):
    key = hashlib.sha256(url.encode()).hexdigest()
    for cached in folder.glob(key + ".*"):
        if cached.suffix != ".part" and not cached.is_symlink():
            return cached
    limit = min(budget, (5 if kind == "photo" else 24) * 1024 * 1024)
    if limit <= 0:
        raise ValueError("Cache full")
    for candidate in media_hosts(url):
        try:
            return await fetch_attachment(session, folder, key, kind, candidate, limit)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            last_error = exc
    raise last_error


async def fetch_attachment(session, folder, key, kind, url, limit):
    tmp = folder / (key + ".part")
    try:
        async with session.get(url, allow_redirects=False) as response:
            if response.status != 200:
                response.raise_for_status()
                raise aiohttp.ClientError("Unexpected attachment response")
            if (response.content_length or 0) > limit:
                raise ValueError("Attachment too large")
            with tmp.open("wb") as out:
                async for chunk in response.content.iter_chunked(65536):
                    if out.tell() + len(chunk) > limit:
                        raise ValueError("Attachment too large")
                    out.write(chunk)
        with tmp.open("rb") as src:
            ext = media_extension(kind, src.read(16))
        return tmp.replace(folder / (key + "." + ext))
    finally:
        tmp.unlink(missing_ok=True)


async def cache_media(session, folder, posts):
    folder.mkdir(exist_ok=True)
    remaining = 80 * 1024 * 1024
    keep = set()
    for post in posts:
        post["media"] = []
        for kind, url in post.pop("sources"):
            try:
                path = await download(session, folder, kind, url, remaining)
                size = path.stat().st_size
                if size > remaining:
                    raise ValueError("Cache full")
                remaining -= size
                keep.add(path.name)
                post["media"].append({"kind": kind, "file": path.name})
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as exc:
                if isinstance(exc, ValueError) or len(media_hosts(url)) < 2:
                    post["incomplete"] = True
                else:
                    post["media"].append({"kind": kind, "remote": url})
                logger.warning("Attachment unavailable for public post %s (%s, %s, status=%s)",
                               post["id"], kind, type(exc).__name__, getattr(exc, "status", None))
    return keep


async def refresh():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
        async with session.get(URL, allow_redirects=False) as response:
            if response.status != 200 or response.content_type != "text/html":
                raise ValueError("Channel preview unavailable")
            data = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                if len(data) + len(chunk) > MAX_BYTES:
                    raise ValueError("Channel preview too large")
                data.extend(chunk)
        posts = await asyncio.to_thread(parse_preview, data.decode())
        folder = Path(config.DB_PATH).parent / "channel-media"
        keep = await cache_media(session, folder, posts)
    payload = json.dumps({"updated": int(time.time()), "posts": posts}, ensure_ascii=False)
    await asyncio.to_thread(db.set_meta, config.DB_PATH, KEY, payload)
    for path in folder.iterdir():
        if path.name not in keep and re.fullmatch(r"[a-f0-9]{64}\.[a-z0-9]+", path.name):
            path.unlink(missing_ok=True)


async def run():
    while True:
        try:
            await refresh()
        except Exception as exc:
            logger.warning("Public channel refresh failed (%s)", type(exc).__name__)
        await asyncio.sleep(1800)
