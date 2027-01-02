#!/usr/bin/env python3
"""FlinkVPN Android Telegram release notice (professional layout).

Sends one Telegram message: generated 1200x630 banner photo + caption
(title, up to 3 highlights parsed from the release notes section
"## 通告亮点", short APK SHA-256) + inline keyboard buttons
(download / official group). If sendPhoto fails for any reason, falls
back to a plain-text sendMessage so the notice is never lost.

Env: BOT_TOKEN, CHAT_ID, TAG, RELEASE_URL, REPO, RELEASE_BODY.
DRY_RUN=1 generates the banner and prints caption/buttons, sends nothing.
"""
import html
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BLUE = (21, 92, 255)        # #155CFF brand
BLUE_D = (10, 58, 180)
SKY = (140, 195, 255)
INK = (18, 28, 48)
GREY = (110, 122, 145)
WHITE = (255, 255, 255)
GROUP_URL = "https://t.me/flylinevpn"
LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "logo.png")

FONT_CANDIDATES = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
     "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
     "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
]


def font(size, bold=False):
    for bold_path, regular_path in FONT_CANDIDATES:
        path = bold_path if bold else regular_path
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def parse_highlights(body):
    """Up to 3 bullets from the '## 通告亮点' section; [] if absent. Never invents."""
    if not body:
        return []
    lines = body.splitlines()
    in_section = False
    highlights = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            if in_section:
                break
            in_section = "通告亮点" in stripped
            continue
        if in_section:
            m = re.match(r"^[-*•]\s+(.+)$", stripped)
            if m:
                text = re.sub(r"\*\*(.+?)\*\*", r"\1", m.group(1)).strip()
                if text:
                    highlights.append(text[:60])
            if len(highlights) >= 3:
                break
    return highlights


def fetch_apk_sha(repo, tag):
    url = f"https://github.com/{repo}/releases/download/{tag}/SHA256SUMS"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            for line in resp.read().decode("utf-8", "replace").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[-1].endswith(".apk"):
                    return parts[0] if re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]) else ""
    except Exception as exc:  # sha is decorative; notice must still go out
        print(f"warning: could not fetch SHA256SUMS: {exc}", file=sys.stderr)
    return ""


def short_sha(sha):
    return f"{sha[:8]}…{sha[-5:]}" if len(sha) > 16 else sha


def build_caption(tag, highlights, sha):
    lines = [f"<b>【FlinkVPN Android {html.escape(tag)}】新版本已发布</b>"]
    if highlights:
        lines += ["", "<b>本次更新</b>"]
        lines += [f"• {html.escape(h)}" for h in highlights]
    lines.append("")
    if sha:
        lines.append(f"APK SHA-256：{short_sha(sha)}")
    lines.append("详细更新说明见发布页")
    return "\n".join(lines)


def build_fallback_text(tag, release_url, highlights, sha):
    lines = [f"【FlinkVPN Android {tag}】新版本已发布"]
    if highlights:
        lines += ["", "本次更新"] + [f"• {h}" for h in highlights]
    lines += ["", f"下载与核验：{release_url}"]
    if sha:
        lines.append(f"APK SHA-256：{sha}")
    lines += ["详细更新说明见发布页。", f"使用问题请到官方群：{GROUP_URL}"]
    return "\n".join(lines)


def build_buttons(release_url):
    return {"inline_keyboard": [
        [{"text": "⬇ 下载 Android 版", "url": release_url}],
        [{"text": "官方群 · 问题反馈", "url": GROUP_URL}],
    ]}


def _gradient(w, h, top, bottom):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line([(0, y), (w, y)],
               fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def make_banner(version, tagline, w=1200, h=630):
    """1200x630 banner: brand-blue gradient, milky glass panel, original F logo."""
    img = _gradient(w, h, BLUE, BLUE_D)
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([w - 420, -260, w + 180, 340], fill=SKY + (90,))
    gd.ellipse([-220, h - 300, 320, h + 240], fill=SKY + (60,))
    img = Image.alpha_composite(img.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([56, 56, w - 56, h - 56], 36, fill=(255, 255, 255, 235),
                        outline=(255, 255, 255, 255), width=2)

    logo = Image.open(LOGO_PATH).convert("RGBA")
    bbox = logo.getchannel("A").getbbox()
    if bbox:
        logo = logo.crop(bbox)
    logo = logo.resize((int(logo.width * 150 / logo.height), 150), Image.LANCZOS)
    img.alpha_composite(logo, (120, 120))
    d = ImageDraw.Draw(img, "RGBA")
    d.text((120 + logo.width + 36, 138), "FlinkVPN", font=font(76, True), fill=INK)
    d.text((120 + logo.width + 38, 228), "FlinkVPN", font=font(40), fill=GREY)

    pill = "Android"
    pf = font(38, True)
    tw = d.textlength(pill, font=pf)
    d.rounded_rectangle([120, 330, 120 + tw + 56, 398], 34, fill=BLUE + (255,))
    d.text((148, 342), pill, font=pf, fill=WHITE)

    d.text((118, 416), version, font=font(84, True), fill=BLUE)
    vw = d.textlength(version, font=font(84, True))
    d.text((118 + vw + 30, 452), "新版本发布", font=font(44, True), fill=INK)
    tag_font = font(32)
    while tagline and d.textlength(tagline, font=tag_font) > w - 240:
        tagline = tagline[:-1]
    d.text((120, 524), tagline, font=tag_font, fill=GREY)
    return img.convert("RGB")


def _post_multipart(url, fields, file_field, filename, file_bytes):
    boundary = uuid.uuid4().hex
    body = io.BytesIO()
    for name, value in fields.items():
        body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
                   f"name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; "
               f"name=\"{file_field}\"; filename=\"{filename}\"\r\n"
               f"Content-Type: image/png\r\n\r\n".encode())
    body.write(file_bytes)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        url, data=body.getvalue(),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}") from exc


def _post_form(url, fields):
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}") from exc


def main():
    tag = os.environ["TAG"]
    release_url = os.environ["RELEASE_URL"]
    repo = os.environ.get("REPO", "")
    highlights = parse_highlights(os.environ.get("RELEASE_BODY", ""))
    sha = fetch_apk_sha(repo, tag) if repo else ""
    caption = build_caption(tag, highlights, sha)
    buttons = build_buttons(release_url)
    tagline = highlights[0] if highlights else "详细更新说明见发布页"
    for extra in highlights[1:]:
        candidate = f"{tagline} · {extra}"
        if len(candidate) <= 28:
            tagline = candidate

    if os.environ.get("DRY_RUN") == "1":
        banner = make_banner(tag, tagline)
        out = os.environ.get("BANNER_OUT", "banner-dry-run.png")
        banner.save(out, "PNG")
        print(f"banner: {out} {banner.size}")
        print("caption:\n" + caption)
        print("buttons: " + json.dumps(buttons, ensure_ascii=False))
        return

    token = os.environ["BOT_TOKEN"]
    chat_id = os.environ["CHAT_ID"]
    api = f"https://api.telegram.org/bot{token}"
    try:
        banner = make_banner(tag, tagline)
        buf = io.BytesIO()
        banner.save(buf, "PNG")
        result = _post_multipart(
            f"{api}/sendPhoto",
            {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML",
             "reply_markup": json.dumps(buttons, ensure_ascii=False)},
            "photo", "banner.png", buf.getvalue())
        if not result.get("ok"):
            raise RuntimeError(f"sendPhoto not ok: {result}")
        print("sendPhoto ok")
    except Exception as exc:
        print(f"sendPhoto failed ({exc}); falling back to plain text", file=sys.stderr)
        result = _post_form(f"{api}/sendMessage", {
            "chat_id": chat_id,
            "text": build_fallback_text(tag, release_url, highlights, sha),
            "disable_web_page_preview": "true",
        })
        if not result.get("ok"):
            raise RuntimeError(f"fallback sendMessage not ok: {result}")
        print("fallback sendMessage ok")


if __name__ == "__main__":
    main()
