"""Render monochrome editorial-minimal SVG profile cards and sync recent releases in README.md."""

from collections import Counter
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profile"
README = ROOT / "README.md"

RELEASES_START = "<!-- RELEASES:START -->"
RELEASES_END = "<!-- RELEASES:END -->"

THEMES = {
    "light": {
        "bg": "#FFFFFF",
        "surface2": "#F4F4F5",
        "border": "#E4E4E7",
        "rule": "#ECECEF",
        "ink": "#09090B",
        "muted": "#52525B",
        "faint": "#8A8A93",
        "accent": "#09090B",
        "accent_soft": "#F4F4F5",
        "motif_stroke": "#D4D4D8",
        "pill_bg": "#F4F4F5",
        "pill_fg": "#27272A",
        "pill_border": "#E4E4E7",
        "pill_solid_bg": "#111113",
        "pill_solid_fg": "#FFFFFF",
        "lang_shades": [
            "#111113",
            "#3F3F46",
            "#71717A",
            "#A1A1AA",
            "#C8C8CE",
            "#E0E0E5",
        ],
    },
    "dark": {
        "bg": "#0D0E10",
        "surface2": "#18191D",
        "border": "#26282E",
        "rule": "#1F2127",
        "ink": "#F5F5F7",
        "muted": "#A1A1AA",
        "faint": "#6E6E77",
        "accent": "#FFFFFF",
        "accent_soft": "#18191D",
        "motif_stroke": "#2E3038",
        "pill_bg": "#18191D",
        "pill_fg": "#D4D4D8",
        "pill_border": "#2E3038",
        "pill_solid_bg": "#F4F4F5",
        "pill_solid_fg": "#09090B",
        "lang_shades": [
            "#F4F4F5",
            "#B8B8C0",
            "#82828C",
            "#595962",
            "#3D3D45",
            "#2A2A30",
        ],
    },
}

FONT_SANS = '-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
FONT_SERIF = 'Georgia, "Songti SC", "STSong", "Noto Serif CJK SC", "Times New Roman", serif'
FONT_MONO = 'ui-monospace, "SF Mono", "Cascadia Mono", "Consolas", monospace'

FEATURED_PROJECTS = [
    {
        "repo": "manxia",
        "index": "01",
        "title": "Manxia · 漫匣",
        "tag": "MANGA READER",
        "solid_pill": True,
        "line1": "Flutter 开源漫画阅读器，立体书架与纯白画廊阅读体验，",
        "line2": "支持插件源扩展、AI 竖排翻译、GPU 超分与 WebDAV 同步。",
        "stack": "Flutter · Dart · GLSL · Android",
        "layout": "featured",
        "icon": "book",
    },
    {
        "repo": "BiliKino",
        "index": "02",
        "title": "BiliKino · 哔哩映社",
        "tag": "WINDOWS CLIENT",
        "solid_pill": True,
        "line1": "Rust + Tauri v2 原生 Windows 哔哩哔哩第三方桌面客户端，",
        "line2": "无广告防 PCDN、165Hz 弹幕引擎、多轨字幕与多屏直播影院。",
        "stack": "Rust · Tauri v2 · TypeScript · React",
        "layout": "featured",
        "icon": "tv",
    },
    {
        "repo": "ondune",
        "index": "03",
        "title": "Ondune · 音潋",
        "tag": "ANDROID AUDIO",
        "solid_pill": False,
        "line1": "6MB 原生 Android 音乐、播客与听书客户端，",
        "line2": "逐字歌词、32-bit DSP 音效、3D 唱片架与零广告。",
        "stack": "Kotlin · Compose · Media3",
        "layout": "compact",
        "icon": "disc",
    },
    {
        "repo": "WinBelt",
        "index": "04",
        "title": "WinBelt",
        "tag": "AGENT RUNTIME",
        "solid_pill": False,
        "line1": "面向 AI Agent 的原生 Windows 执行运行时，",
        "line2": "POSIX Shell、AppContainer 沙箱、ConPTY 与 MCP。",
        "stack": "Rust · Windows · MCP",
        "layout": "compact",
        "icon": "terminal",
    },
]

ACCOUNT_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    pullRequests(first: 1) { totalCount }
    issues(first: 1) { totalCount }
    contributionsCollection { totalCommitContributions }
    repositories(first: 50, after: $after, ownerAffiliations: [OWNER], privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        isFork
        stargazerCount
        forkCount
        latestRelease {
          tagName
          name
          publishedAt
          url
          description
          isDraft
        }
        languages(first: 100, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def fetch_account(login: str, token: str):
    variables = {"login": login, "after": None}
    repositories = []
    while True:
        request = Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": ACCOUNT_QUERY, "variables": variables}).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "LexianLix-Profile-Cards",
            },
        )
        with urlopen(request, timeout=25) as response:
            result = json.load(response)
        if result.get("errors"):
            raise RuntimeError(result["errors"])

        user = result["data"]["user"]
        page = user["repositories"]
        repositories.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return user, repositories
        variables["after"] = page["pageInfo"]["endCursor"]


def estimate_text_width(text: str, font_size: float) -> float:
    width = 0.0
    for ch in text:
        if ord(ch) > 127:
            width += font_size * 1.02
        elif ch in " ilI1.,·:|":
            width += font_size * 0.34
        elif ch.isupper() or ch in "mwMW":
            width += font_size * 0.68
        else:
            width += font_size * 0.56
    return width


def svg_wrap(width: int, height: int, title: str, theme: dict, body: list[str]) -> str:
    styles = f"""
  .sans {{ font-family: {FONT_SANS}; }}
  .serif {{ font-family: {FONT_SERIF}; }}
  .mono {{ font-family: {FONT_MONO}; }}
  .card {{ fill: {theme["bg"]}; stroke: {theme["border"]}; stroke-width: 1; }}
  .rule {{ stroke: {theme["rule"]}; stroke-width: 1; }}
  .ink {{ fill: {theme["ink"]}; }}
  .muted {{ fill: {theme["muted"]}; }}
  .faint {{ fill: {theme["faint"]}; }}
  .accent {{ fill: {theme["accent"]}; }}
"""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">\n'
        f"<title>{escape(title)}</title>\n"
        f"<style>{styles}</style>\n"
        + "\n".join(body)
        + "\n</svg>\n"
    )


def text_el(value, x, y, size, cls="sans ink", weight="", anchor="", spacing="") -> str:
    attrs = [f'x="{x}"', f'y="{y}"', f'font-size="{size}"', f'class="{cls}"']
    if weight:
        attrs.append(f'font-weight="{weight}"')
    if anchor:
        attrs.append(f'text-anchor="{anchor}"')
    if spacing:
        attrs.append(f'letter-spacing="{spacing}"')
    return f'<text {" ".join(attrs)}>{escape(str(value))}</text>'


def pill_el(label_text: str, x: float, y: float, theme: dict, solid: bool = False) -> str:
    width = max(92, int(round(len(label_text) * 6.9 + 24)))
    cx = x + width / 2
    if solid:
        bg, fg = theme["pill_solid_bg"], theme["pill_solid_fg"]
        rect = f'<rect x="{x:.1f}" y="{y}" width="{width}" height="21" rx="10.5" fill="{bg}"/>'
    else:
        bg, fg, border = theme["pill_bg"], theme["pill_fg"], theme["pill_border"]
        rect = (
            f'<rect x="{x:.1f}" y="{y}" width="{width}" height="21" rx="10.5" '
            f'fill="{bg}" stroke="{border}" stroke-width="1"/>'
        )
    return (
        f"{rect}\n"
        f'<text x="{cx:.1f}" y="{y + 13.8:.1f}" font-size="9.2" font-weight="600" '
        f'letter-spacing="0.8" text-anchor="middle" class="mono" fill="{fg}">'
        f"{escape(label_text)}</text>"
    )


def project_icon(kind: str, x: int, y: int, stroke_color: str, fill_color: str) -> str:
    if kind == "book":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M2.5 3.5h6.5a2 2 0 0 1 2 2v11.5a1.5 1.5 0 0 0-1.5-1.5H2.5z"/>'
            f'<path d="M17.5 3.5H11a2 2 0 0 0-2 2v11.5a1.5 1.5 0 0 1 1.5-1.5h7z"/>'
            f'<circle cx="14.2" cy="8.2" r="1.2" fill="{fill_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "tv":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M6.4 2.5L9.2 5.2M13.6 2.5L10.8 5.2"/>'
            f'<rect x="2.2" y="5.2" width="15.6" height="11.6" rx="3"/>'
            f'<path d="M6.8 9.2V12.8"/>'
            f'<path d="M10.4 9.1L13.8 11L10.4 12.9Z" fill="{fill_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "disc":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="9.5" cy="9.5" r="7.4"/>'
            f'<circle cx="9.5" cy="9.5" r="2.1" fill="{fill_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "terminal":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
            f'<rect x="2" y="3" width="16" height="13.5" rx="2.5"/>'
            f'<path d="M5.6 7.4L8.4 9.8L5.6 12.2"/>'
            f'<path d="M10.4 12.2H14.2"/>'
            f"</g>"
        )
    return (
        f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
        f'stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="2.2" y="2.2" width="6.2" height="6.2" rx="1.4"/>'
        f'<rect x="10.6" y="2.2" width="6.2" height="6.2" rx="1.4"/>'
        f'<rect x="2.2" y="10.6" width="6.2" height="6.2" rx="1.4"/>'
        f'<rect x="10.6" y="10.6" width="6.2" height="6.2" rx="1.4"/>'
        f"</g>"
    )


def hero_card(total_stars: int, public_count: int, theme: dict) -> str:
    w, h = 840, 134
    motif = f"""
  <g transform="translate(766 56)" fill="none">
    <circle cx="0" cy="0" r="27" stroke="{theme["motif_stroke"]}" stroke-width="1" stroke-dasharray="2.5 3.5"/>
    <circle cx="0" cy="0" r="16" stroke="{theme["motif_stroke"]}" stroke-width="1"/>
    <path d="M0 -23V23M-23 0H23" stroke="{theme["motif_stroke"]}" stroke-width="0.9"/>
    <path d="M0 -11 C3 -5.5 8 -3 11 0 C8 3 3 5.5 0 11 C-3 5.5 -8 3 -11 0 C-8 -3 -3 -5.5 0 -11 Z"
          fill="{theme["accent_soft"]}" stroke="{theme["accent"]}" stroke-width="1.15"/>
    <circle cx="0" cy="0" r="2.1" fill="{theme["accent"]}"/>
  </g>"""
    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        motif,
        text_el("LEXIAN  /  NANJING, CHINA", 28, 30, 10.5, "mono faint", "600", spacing="1.4"),
        text_el("DESKTOP  ·  MOBILE  ·  SYSTEMS", 720, 30, 10, "mono muted", "500", "end", "1.1"),
        text_el("Beyond the known.", 28, 72, 32, "serif ink", "700", spacing="-0.4"),
        f'<path class="rule" d="M28 94 H812"/>',
        text_el("STACK", 28, 116, 10, "mono faint", "600", spacing="1.2"),
        text_el("Rust · Tauri · Flutter · Kotlin · TypeScript", 82, 116, 11.2, "mono muted"),
        text_el(
            f"{public_count} OPEN SOURCE  ·  {total_stars:,} STARS",
            812,
            116,
            10.5,
            "mono ink",
            "600",
            "end",
            "0.8",
        ),
    ]
    return svg_wrap(w, h, "Lexian — Monochrome GitHub Profile", theme, body)


def featured_project_card(project: dict, repo_data: dict, theme: dict) -> str:
    w, h = 840, 144
    stars = repo_data["stars"]
    forks = repo_data["forks"]
    tag = repo_data["release_tag"] or "—"
    title_w = estimate_text_width(project["title"], 19)
    pill_x = min(465, max(210, 82 + title_w + 16))

    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        text_el(project["index"], 28, 37, 11, "mono faint", "600", spacing="0.8"),
        project_icon(project["icon"], 52, 22, theme["ink"], theme["accent"]),
        text_el(project["title"], 82, 38, 19, "sans ink", "650"),
        pill_el(project["tag"], pill_x, 20, theme, solid=project.get("solid_pill", False)),
        text_el(project["line1"], 28, 72, 13.8, "sans muted"),
        text_el(project["line2"], 28, 94, 13.8, "sans muted"),
        text_el(project["stack"], 28, 124, 11.2, "mono faint"),
        f'<path class="rule" d="M612 22 V122"/>',
        text_el("↗", 812, 36, 15.5, "sans muted", "500", "end"),
        text_el("STARS", 636, 43, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(f"{stars:,}", 636, 75, 26, "mono ink", "700"),
        text_el("FORKS", 726, 43, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(f"{forks:,}", 726, 75, 26, "mono muted", "700"),
        f'<path class="rule" d="M636 94 H812"/>',
        text_el("LATEST", 636, 120, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(tag, 812, 120, 12.2, "mono ink", "600", "end"),
    ]
    return svg_wrap(w, h, project["title"], theme, body)


def compact_project_card(project: dict, repo_data: dict, theme: dict) -> str:
    w, h = 412, 176
    stars = repo_data["stars"]
    tag = repo_data["release_tag"]

    if tag and stars > 0:
        right_meta = f"{tag}  ·  ★ {stars:,}"
    elif tag:
        right_meta = tag
    elif stars > 0:
        right_meta = f"★ {stars:,}"
    else:
        right_meta = "—"

    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        text_el(project["index"], 24, 34, 11, "mono faint", "600", spacing="0.8"),
        project_icon(project["icon"], 46, 20, theme["ink"], theme["accent"]),
        text_el(project["title"], 74, 35, 18, "sans ink", "650"),
        text_el("↗", 388, 34, 15, "sans muted", "500", "end"),
        pill_el(project["tag"], 24, 49, theme, solid=project.get("solid_pill", False)),
        text_el(project["line1"], 24, 94, 13.4, "sans muted"),
        text_el(project["line2"], 24, 116, 13.4, "sans muted"),
        f'<path class="rule" d="M24 137 H388"/>',
        text_el(project["stack"], 24, 157, 11.2, "mono faint"),
        text_el(right_meta, 388, 157, 11.2, "mono ink", "600", "end"),
    ]
    return svg_wrap(w, h, project["title"], theme, body)


def overview_card(metrics: dict, sizes: Counter, theme: dict) -> str:
    w, h = 840, 176
    panel_w = 412
    right_x = 428

    body = [
        # Left panel: Activity
        f'<rect class="card" x="0.5" y="0.5" width="{panel_w - 1}" height="{h - 1}" rx="12"/>',
        text_el("Activity", 24, 31, 15, "sans ink", "650"),
        text_el("PAST 12 MONTHS", 388, 30, 9.5, "mono faint", "600", "end", "1.1"),
        f'<path class="rule" d="M24 44 H388"/>',
        text_el(f'{metrics["stars"]:,}', 24, 83, 27, "mono ink", "700"),
        text_el("STARS EARNED", 24, 100, 9.5, "mono faint", "600", spacing="1.0"),
        f'<path class="rule" d="M206 56 V101"/>',
        text_el(f'{metrics["commits"]:,}', 226, 83, 27, "mono ink", "700"),
        text_el("COMMITS · 1Y", 226, 100, 9.5, "mono faint", "600", spacing="1.0"),
        f'<path class="rule" d="M24 115 H388"/>',
        text_el(f'{metrics["prs"]:,}', 24, 141, 15, "mono ink", "650"),
        text_el("PULL REQUESTS", 24, 156, 9, "mono faint", "600", spacing="0.8"),
        text_el(f'{metrics["issues"]:,}', 154, 141, 15, "mono ink", "650"),
        text_el("ISSUES OPENED", 154, 156, 9, "mono faint", "600", spacing="0.8"),
        text_el(f'{metrics["repos"]:,}', 280, 141, 15, "mono ink", "650"),
        text_el("PUBLIC REPOS", 280, 156, 9, "mono faint", "600", spacing="0.8"),
        # Right panel: Languages
        f'<g transform="translate({right_x} 0)">',
        f'<rect class="card" x="0.5" y="0.5" width="{panel_w - 1}" height="{h - 1}" rx="12"/>',
        text_el("Languages", 24, 31, 15, "sans ink", "650"),
        text_el("ORIGINAL PUBLIC REPOS", 388, 30, 9.5, "mono faint", "600", "end", "1.1"),
        f'<path class="rule" d="M24 44 H388"/>',
    ]

    total = sum(sizes.values())
    if not total:
        body.append(text_el("No public language data yet.", 24, 84, 13, "sans muted"))
    else:
        top = sizes.most_common(5)
        if len(sizes) > len(top):
            top.append(("Other", total - sum(size for _, size in top)))

        bar_w = 364.0
        shades = theme["lang_shades"]
        body.append(
            '<defs><clipPath id="lang-bar"><rect x="24" y="57" width="364" height="8" rx="4"/></clipPath></defs>'
        )
        body.append(f'<rect x="24" y="57" width="364" height="8" rx="4" fill="{theme["surface2"]}"/>')

        cursor = 24.0
        for idx, (name, size) in enumerate(top):
            color = shades[min(idx, len(shades) - 1)]
            seg_w = bar_w * size / total
            body.append(
                f'<rect x="{cursor:.3f}" y="57" width="{max(seg_w, 1.0):.3f}" height="8" '
                f'fill="{color}" clip-path="url(#lang-bar)"/>'
            )
            cursor += seg_w

            col, row = divmod(idx, 3)
            lx = 24 + col * 194
            ly = 89 + row * 22
            short_name = name if len(name) <= 13 else name[:12] + "…"
            body.append(f'<rect x="{lx}" y="{ly - 7.5}" width="7.5" height="7.5" rx="2" fill="{color}"/>')
            body.append(text_el(short_name, lx + 14, ly, 12, "sans ink", "500"))
            body.append(text_el(f"{size / total:.1%}", lx + 170, ly, 11.5, "mono muted", "500", "end"))

        body.append(
            text_el("Measured by code bytes  ·  Auto-synced daily", 24, 158, 9.5, "mono faint", spacing="0.4")
        )

    body.append("</g>")
    return svg_wrap(w, h, "GitHub Activity and Languages", theme, body)


SKIP_LINE_RE = re.compile(
    r"^(full changelog|what'?s changed|new contributors|downloads?|installers?|checksums?|sha256|assets?|更新日志|更新内容|本次更新|主要更新|下载方式)\b",
    re.IGNORECASE,
)


def clean_release_line(raw: str) -> str:
    line = raw.strip()
    if not line:
        return ""
    if line.startswith(("#", ">", "|", "![", "<", "---", "***", "```")):
        return ""
    line = re.sub(r"^[-*•+]\s+", "", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
    line = re.sub(r"https?://\S+", "", line)
    line = re.sub(r"[`*_~]", "", line)
    line = re.sub(r"\s+", " ", line).strip()
    line = line.strip("—-–·• ")
    line = line.rstrip("。.;；:：,，、")
    if not line or len(line) < 4:
        return ""
    if SKIP_LINE_RE.match(line):
        return ""
    return line


def extract_release_summary(body: str, release_name: str = "", tag: str = "") -> str:
    if release_name:
        stripped = release_name.strip()
        if tag:
            stripped = re.sub(
                rf"^(?:[\w.\-·\s]+?\s+)?{re.escape(tag)}\s*[-—–:：|·]*\s*",
                "",
                stripped,
                flags=re.IGNORECASE,
            )
        cleaned_title = clean_release_line(stripped)
        if cleaned_title and cleaned_title.lower() != tag.lower():
            return cleaned_title[:40].rstrip("，、,：: ") + ("…" if len(cleaned_title) > 40 else "")

    if body:
        for raw_line in body.splitlines():
            line = clean_release_line(raw_line)
            if not line:
                continue
            if len(line) > 42:
                line = line[:41].rstrip("，、,：: ") + "…"
            return line

    return "查看完整版本说明与安装包"


def format_releases_markdown(repo_lookup: dict) -> str:
    items = []
    for project in FEATURED_PROJECTS:
        info = repo_lookup.get(project["repo"], {})
        release = info.get("release")
        if not release or release.get("isDraft") or not release.get("publishedAt"):
            continue
        published = datetime.fromisoformat(release["publishedAt"].replace("Z", "+00:00"))
        date_str = published.strftime("%Y-%m-%d")
        tag = release["tagName"]
        url = release["url"]
        summary = extract_release_summary(
            release.get("description") or "",
            release.get("name") or "",
            tag,
        )
        items.append((published, date_str, project["title"], tag, url, summary))

    items.sort(key=lambda item: item[0], reverse=True)
    if not items:
        return "_暂无公开发布记录。_"

    lines = []
    for _, date_str, title, tag, url, summary in items:
        lines.append(f"- `{date_str}` · **{title}** [`{tag}`]({url}) — {summary}")
    return "\n".join(lines)


def update_readme_releases(releases_md: str):
    if not README.exists():
        return
    content = README.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(RELEASES_START) + r".*?" + re.escape(RELEASES_END),
        re.DOTALL,
    )
    replacement = f"{RELEASES_START}\n{releases_md}\n{RELEASES_END}"
    if pattern.search(content):
        updated = pattern.sub(replacement, content, count=1)
        if updated != content:
            README.write_text(updated, encoding="utf-8", newline="\n")


def render_all(metrics: dict, sizes: Counter, repo_lookup: dict):
    PROFILE.mkdir(parents=True, exist_ok=True)
    generated = {}
    for mode, theme in THEMES.items():
        generated[f"hero-{mode}.svg"] = hero_card(metrics["stars"], metrics["repos"], theme)
        generated[f"overview-{mode}.svg"] = overview_card(metrics, sizes, theme)
        for project in FEATURED_PROJECTS:
            repo_data = repo_lookup[project["repo"]]
            if project["layout"] == "featured":
                svg = featured_project_card(project, repo_data, theme)
            else:
                svg = compact_project_card(project, repo_data, theme)
            generated[f"project-{project['repo']}-{mode}.svg"] = svg

    for filename, svg in generated.items():
        (PROFILE / filename).write_text(svg, encoding="utf-8", newline="\n")

    # Remove obsolete SVG artifacts from previous layouts.
    for existing in PROFILE.glob("*.svg"):
        if existing.name not in generated:
            existing.unlink()

    update_readme_releases(format_releases_markdown(repo_lookup))


def main():
    login = os.environ["PROFILE_LOGIN"]
    account, repositories = fetch_account(login, os.environ["GH_TOKEN"])
    originals = [
        repo
        for repo in repositories
        if not repo["isFork"] and repo["name"].casefold() != login.casefold()
    ]

    sizes = Counter()
    for repo in originals:
        for entry in repo["languages"]["edges"]:
            language = entry["node"]
            sizes[language["name"]] += entry["size"]

    metrics = {
        "stars": sum(repo["stargazerCount"] for repo in originals),
        "commits": account["contributionsCollection"]["totalCommitContributions"],
        "prs": account["pullRequests"]["totalCount"],
        "issues": account["issues"]["totalCount"],
        "repos": len(originals),
    }

    repo_lookup = {}
    for repo in repositories:
        rel = repo.get("latestRelease")
        rel_tag = rel["tagName"] if rel and not rel.get("isDraft") else None
        repo_lookup[repo["name"]] = {
            "stars": repo["stargazerCount"],
            "forks": repo["forkCount"],
            "release_tag": rel_tag,
            "release": rel,
        }

    for project in FEATURED_PROJECTS:
        repo_lookup.setdefault(
            project["repo"],
            {"stars": 0, "forks": 0, "release_tag": None, "release": None},
        )

    render_all(metrics, sizes, repo_lookup)


if __name__ == "__main__":
    main()
