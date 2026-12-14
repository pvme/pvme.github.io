"""
Utility functions that are only really in a separate module to clean up rules.py a bit.
"""
import re
import logging
from html import escape, unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

import requests


logger = logging.getLogger('file_formatter.util')
logger.level = logging.WARN

BASE_DOMAIN = "https://pvme.io"
PRESET_EMBED_BASES = (
    "https://storage.googleapis.com/pvmebackend-preset-embeds/embeds/",
    "https://pvme.io/preset-maker-storage/embeds/",
)
# Successful resolutions only; cleared by gen_pages.py for each build.
PRESET_IMAGE_CACHE = {}


class PresetImageParser(HTMLParser):
    image = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("property", "").lower() == "og:image":
            self.image = attrs.get("content")


def get_preset_attachment(url: str):
    """Resolve a share/embed link through static metadata, never the share redirect."""
    try:
        parsed = urlsplit(unescape(url))
        query = parsed.query.replace("?", "&")
        if parsed.hostname == "pvme.io" and parsed.path == "/preset-maker/":
            if not parsed.fragment.startswith("/"):
                return None
            query = "id=" + parsed.fragment[1:].replace("?", "&")
        if parsed.hostname == "presets.pvme.io" and parsed.path not in ("", "/"):
            return None
        params = parse_qs(query)
        if parsed.hostname == "presets.pvme.io" or parsed.path == "/preset-maker/":
            preset_id = params.get("id", [""])[0]
            layout = params.get("layout", ["7x4"])[0]
            query = urlencode({"v": params["v"][0]}) if "v" in params else ""
        else:
            match = re.fullmatch(
                r"/(?:preset-maker-storage|pvmebackend-preset-embeds)/embeds/([^/]+)(?:/(7x4|4x7))?/?",
                parsed.path,
            )
            if not match:
                return None
            preset_id, layout = match.group(1), match.group(2) or "7x4"
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", preset_id) or layout not in ("7x4", "4x7"):
            return None
    except ValueError:
        return None

    path = f"{preset_id}/{layout}/" + (f"?{query}" if query else "")
    if path in PRESET_IMAGE_CACHE:
        return PRESET_IMAGE_CACHE[path]

    for base in PRESET_EMBED_BASES:
        try:
            response = requests.get(base + path, timeout=(5, 10))
            response.raise_for_status()
            metadata = PresetImageParser()
            metadata.feed(response.text)
            if not metadata.image:
                continue
            image_url = urljoin(response.url, metadata.image.strip())
            image = urlsplit(image_url)
            # Historical metadata sometimes specifies HTTP for HTTPS-capable images.
            if image.scheme == "http":
                image = image._replace(scheme="https")
            if (image.scheme != "https" or not image.hostname or image.username is not None
                    or image.password is not None or image.port not in (None, 443)
                    or any(char.isspace() or ord(char) < 32 for char in image_url)):
                continue
            embed = f'<img class="media" src="{escape(urlunsplit(image), quote=True)}">'
            PRESET_IMAGE_CACHE[path] = embed
            return embed
        except (requests.exceptions.RequestException, ValueError):
            continue
    logger.warning('Preset preview unavailable: %s', url)
    return None


def get_attachment_from_url(url: str) -> str:
    """Obtain the html embed url from a raw (un-parsed) url.
    All common urls are checked for a fixed format in order to greatly reduce build time.
    For other url formats, the metadata is requested after which an embed is generated based on the metadata.

    :param url: raw un-parsed url
    :return: html formatted embed url or None (no embed url is discovered)
    """
    # todo: open graph protocol formatting
    # todo: open graph protocol parsing for unknown urls
    # todo: warning for None urls
    # todo: https://youtube.com/clip/UgkxHyqloWFPpDtOQVisyq-p-J8GyoFG7i91 (rs3-full-boss-guides\tzkal-zuk\hard-mode.txt)
    # (i.)imgur (png) note: can be managed in else but about 90% of the urls are in this format so it speeds up
    if re.match(r"https?://i?\.?imgur\.com/([a-zA-Z0-9]+)\.png", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    elif re.match(r"https?://i?\.?imgur\.com/([a-zA-Z0-9]+)\.jpe?g", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    # img.pvme.io links
    elif re.match(r"https?://img\.pvme\.io/images/([a-zA-Z0-9]+)\.jpe?g", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    elif re.match(r"https?://img\.pvme\.io/images/([a-zA-Z0-9]+)\.png", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    elif re.match(r"https?://img\.pvme\.io/images/([a-zA-Z0-9]+)\.gif", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    elif re.match(r"https?://img\.pvme\.io/images/([a-zA-Z0-9]+)\.mp4", url):
        embed = "<video class=\"media\" loop muted controls><source src=\"{}\"></video>".format(url)
    
    elif re.match(r"https?://(?:presets\.pvme\.io(?:/|\?)|pvme\.io/(?:preset-maker/|preset-maker-storage/embeds/)|storage\.googleapis\.com/pvmebackend-preset-embeds/embeds/)", url):
        embed = get_preset_attachment(url)

    elif re.match(r"https?://i?\.?imgur\.com/([a-zA-Z0-9]+)\.mp4", url):
        embed = "<video class=\"media\" loop muted controls><source src=\"{}\" type=\"video/mp4\"></video>".format(url)

    elif re.match(r"https?://i?\.?imgur\.com/([a-zA-Z0-9]+)\.gifv", url):
        adjusted_url = re.sub(r"\.gifv$", ".mp4", url)
        embed = "<video class=\"media\" loop muted controls><source src=\"{}\"></video>".format(adjusted_url)

    # note: not sure if every gif should be formatted as <img/>
    # elif re.match(r"https?://i?\.?imgur\.com/([a-zA-Z0-9]+)\.gif", url):
    #     embed = "<img class=\"media\" src=\"{}\">".format(url)

    # youtu.be
    elif match := re.match(r"https?://youtu\.be/([a-zA-Z0-9_\-]+)", url):
        embed = "<iframe class=\"media\" width=\"560\" height=\"315\" src=\"https://www.youtube.com/embed/{}\" frameborder=\"0\" allow=\"accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture\" allowfullscreen></iframe>".format(match.group(1))

    # youtube.com/watch
    elif match := re.match(r"https?://(www\.)?youtube\.[a-z0-9.]*?/watch\?([0-9a-zA-Z$\-_.+!*'(),;/?:@=&#]*&)?v=([a-zA-Z0-9_\-]+)", url):
        embed = "<iframe class=\"media\" width=\"560\" height=\"315\" src=\"https://www.youtube.com/embed/{}\" frameborder=\"0\" allow=\"accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture\" allowfullscreen></iframe>".format(match.group(3))

    # youtube.com/live
    elif match := re.match(r"https?://(www\.)?youtube\.[a-z0-9.]*?/live/([a-zA-Z0-9_\-]+)", url):
        embed = "<iframe class=\"media\" width=\"560\" height=\"315\" src=\"https://www.youtube.com/embed/{}\" frameborder=\"0\" allow=\"accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture\" allowfullscreen></iframe>".format(match.group(2))

    # youtube.com/clip
    # todo: commented because the only clips currently used are not available, uncomment when/if more clips are used
    # elif match := re.match(r"https?://(www\.)?youtube\.[a-z0-9.]*?/clip/([a-zA-Z0-9_\-]+)", url):
    #     embed = "<iframe class=\"media\" width=\"560\" height=\"315\" src=\"https://www.youtube.com/embed/{}\" frameborder=\"0\" allow=\"accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture\" allowfullscreen></iframe>".format(match.group(2))

    # clips.twitch.tv
    elif match := re.match(r"https?://clips\.twitch\.tv/([a-zA-Z]+)", url):
        embed = "<iframe class=\"media\" src=\"https://clips.twitch.tv/embed?autoplay=false&clip={}&parent={}\" frameborder=\"0\" allowfullscreen=\"true\" scrolling=\"no\" height=\"315\" width=\"560\"></iframe>".format(match.group(1), BASE_DOMAIN)

    # twitch.tv/videos
    elif match := re.match(r"https?://www\.twitch\.tv/videos/([0-9a-zA-Z]+)", url):
        embed = "<iframe class=\"media\" src=\"https://player.twitch.tv/?autoplay=false&video=v{}&parent={}\" frameborder=\"0\" allowfullscreen=\"true\" scrolling=\"no\" height=\"315\" width=\"560\"></iframe>".format(match.group(1), BASE_DOMAIN)

    # streamable
    elif match := re.match(r"https?://streamable\.com/([a-zA-Z0-9]+)", url):
        embed = "<iframe class=\"media\" src=\"https://streamable.com/o/{}\" frameborder=\"0\" scrolling=\"no\" width=\"560\" height=\"315\" allowfullscreen></iframe>".format(match.group(1))

    # pastebin
    elif match := re.match(r"https?://pastebin.com/([a-zA-Z0-9]+)", url):
        embed = "<iframe class=\"media\" src=\"https://pastebin.com/embed_iframe/{}?theme=dark\" style=\"width:560px;height:155px\"></iframe>".format(match.group(1))

    # gfycat
    elif re.match(r"https?://([a-zA-Z0-9-]+)\.gfycat\.com/([a-zA-Z0-9-]+)\.mp4", url):
        embed = "<video class=\"media\" loop muted controls><source src=\"{}\"></video>".format(url)

    # i.gyazo.com
    elif re.match(r"https?://i\.gyazo\.com/([a-zA-Z0-9-]+)\.mp4", url):
        embed = "<video class=\"media\" loop muted controls><source src=\"{}\" type=\"video/mp4\"></video>".format(url)

    # discord invite
    elif re.match(r"https?://discord\.gg/([a-zA-Z0-9]{7})", url):
        logger.warning(f'not rendered url: {url}')
        embed = None

    # discord channel
    elif re.match(r"https?://discord\.com/channels/[0-9]{18}/[0-9]{18}/[0-9]{18}", url):
        logger.warning(f'not rendered url: {url}')
        embed = None

    # discord image
    elif re.match(r"https?://media\.discordapp\.net/attachments/[0-9]{18}/[0-9]{18}/([a-zA-Z0-9-]+)\.png", url):
        embed = "<img class=\"media\" src=\"{}\">".format(url)

    else:
        embed = request_embed_from_url(url)

    return embed


def request_embed_from_url(url: str) -> str:
    # obtain the type of embed from a request
    if url.endswith(".gifv"):
        url = re.sub(r"\.gifv$", ".mp4", url)

    try:
        logger.info(f'request url: {url}')
        response = requests.head(url)
        url_type = response.headers.get('content-type', '') if response.status_code == 200 else ''
    except requests.exceptions.RequestException:
        embed = None
    else:
        if url_type.startswith("image/"):
            embed = "<img class=\"media\" src=\"{}\">".format(url)
        elif url_type.startswith("video/"):
            embed = "<video class=\"media\" loop muted controls><source src=\"{}\"></video>".format(url)
        else:
            logger.warning(f'not rendered url: {url}')
            embed = None

    return embed
