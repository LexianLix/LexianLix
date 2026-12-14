"""Render editorial-minimal SVG profile cards and sync recent releases in README.md."""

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
        "bg": "#FBFBFA",
        "surface2": "#F3F2EE",
        "border": "#E6E4DF",
        "rule": "#ECEAE5",
        "ink": "#18181B",
        "muted": "#6E6D69",
        "faint": "#9A9893",
        "accent": "#B2466A",
        "accent_soft": "#F6DCE5",
        "motif_stroke": "#D9D6CE",
        "pills": {
            "sakura": ("#F9ECF1", "#9E3B5D"),
            "slate": ("#ECF3F9", "#2E5A80"),
            "sage": ("#EEF4EE", "#36633D"),
        },
    },
    "dark": {
        "bg": "#15171A",
        "surface2": "#1D2025",
        "border": "#2C3038",
        "rule": "#252932",
        "ink": "#F2F1EC",
        "muted": "#9E9C96",
        "faint": "#6E6D68",
        "accent": "#E792AE",
        "accent_soft": "#4A2A37",
        "motif_stroke": "#2E323B",
        "pills": {
            "sakura": ("#2E1E26", "#ECA0B9"),
            "slate": ("#1C2733", "#8BBCE6"),
            "sage": ("#1C2A20", "#8CC998"),
        },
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
        "tag": "FLAGSHIP READER",
        "pill": "sakura",
        "line1": "120Hz 纯白实体书廊开源漫画阅读器，",
        "line2": "3D 烫金书脊、AI 竖排翻译、GPU 超分与 OPDS。",
        "stack": "Flutter · Dart · GLSL · Android · MIT",
        "layout": "featured",
        "icon": "book",
    },
    {
        "repo": "ondune",
        "index": "02",
        "title": "Ondune · 音潋",
        "tag": "NATIVE AUDIO",
        "pill": "slate",
        "line1": "原生 Android 音乐、播客与听书客户端，",
        "line2": "Liquid Glass 2.0 AGSL、3D 唱片架与 Media3。",
        "stack": "Kotlin · Compose · AGSL",
        "layout": "compact",
        "icon": "disc",
    },
    {
        "repo": "echora",
        "index": "03",
        "title": "Echora · 聆汐",
        "tag": "ON-DEVICE ML",
        "pill": "sage",
        "line1": "降噪耳机端侧声学哨兵与 5s/10s 纯内存回溯，",
        "line2": "集成 YAMNet 521 与离线 Whisper 语音助手。",
        "stack": "Kotlin · TFLite · DSP",
        "layout": "compact",
        "icon": "wave",
    },
    {
        "repo": "foliora",
        "index": "04",
        "title": "Foliora · 阅屿",
        "tag": "LOCAL-FIRST",
        "pill": "sage",
        "line1": "Windows 本地 PDF 精读与个人知识工作台，",
        "line2": "脑图证据网、双文档对读与 FSRS v5 复习。",
        "stack": "TypeScript · Electron",
        "layout": "compact",
        "icon": "book",
    },
    {
        "repo": "Codara",
        "index": "05",
        "title": "Codara · 构川",
        "tag": "MULTI-AGENT LAB",
        "pill": "slate",
        "line1": "基于 Code-OSS 与 Aexus Code 的工程实验室，",
        "line2": "融合 IDE、ADE 协作与 Worktree 平行实验。",
        "stack": "TypeScript · Code-OSS",
        "layout": "compact",
        "icon": "code",
    },
    {
        "repo": "asteria",
        "index": "06",
        "title": "Asteria",
        "tag": "RESEARCH AI",
        "pill": "sakura",
        "line1": "本地优先的 AI 论文工作台，集文献发现、",
        "line2": "双语对照精读、译文质检与批注于一体。",
        "stack": "Python · FastAPI · Desktop",
        "layout": "compact",
        "icon": "star",
    },
    {
        "repo": "hexu-updates",
        "index": "07",
        "title": "Hexu · 禾序",
        "tag": "CAMPUS APP",
        "pill": "sage",
        "line1": "面向南财学生的校园助手 Android 发布仓，",
        "line2": "整合课表、校园服务与课程学习资料。",
        "stack": "Flutter · Android",
        "homepage_label": "myhexu.xyz",
        "layout": "compact",
        "icon": "grid",
    },
]

ACCOUNT_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    pullRequests(first: 1) { totalCount }
    issues(first: 1) { totalCount }
    repositoriesContributedTo(first: 1, includeUserRepositories: true, privacy: PUBLIC) { totalCount }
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


def pill_el(label_text: str, x: float, y: float, palette: tuple[str, str], width: int) -> str:
    bg, fg = palette
    cx = x + width / 2
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="21" rx="10.5" fill="{bg}"/>\n'
        f'<text x="{cx:.1f}" y="{y + 13.8:.1f}" font-size="9.5" font-weight="600" '
        f'letter-spacing="0.8" text-anchor="middle" class="mono" fill="{fg}">'
        f"{escape(label_text)}</text>"
    )


def project_icon(kind: str, x: int, y: int, stroke_color: str, accent_color: str) -> str:
    if kind == "book":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M2.5 3.5h6.5a2 2 0 0 1 2 2v11.5a1.5 1.5 0 0 0-1.5-1.5H2.5z"/>'
            f'<path d="M17.5 3.5H11a2 2 0 0 0-2 2v11.5a1.5 1.5 0 0 1 1.5-1.5h7z"/>'
            f'<circle cx="14.2" cy="8.2" r="1.4" fill="{accent_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "disc":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="9.5" cy="9.5" r="7.5"/>'
            f'<circle cx="9.5" cy="9.5" r="2.2" fill="{accent_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "wave":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M2 9.5h2.5l2-5.2 2.8 10.4 2.4-6.8 1.8 1.6H17"/>'
            f'<circle cx="15.5" cy="5" r="1.4" fill="{accent_color}" stroke="none"/>'
            f"</g>"
        )
    if kind == "code":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M6.5 5.2L2.5 9.5l4 4.3"/>'
            f'<path d="M12.5 5.2l4 4.3-4 4.3"/>'
            f'<path d="M10.8 4L8.2 15" stroke="{accent_color}"/>'
            f"</g>"
        )
    if kind == "star":
        return (
            f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M9.5 1.8l1.9 5.3 5.3 1.9-5.3 1.9-1.9 5.3-1.9-5.3-5.3-1.9 5.3-1.9z"/>'
            f'<circle cx="9.5" cy="9" r="1.4" fill="{accent_color}" stroke="none"/>'
            f"</g>"
        )
    return (
        f'<g transform="translate({x} {y})" fill="none" stroke="{stroke_color}" '
        f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="2.2" y="2.2" width="6.2" height="6.2" rx="1.4"/>'
        f'<rect x="10.6" y="2.2" width="6.2" height="6.2" rx="1.4" stroke="{accent_color}"/>'
        f'<rect x="2.2" y="10.6" width="6.2" height="6.2" rx="1.4"/>'
        f'<rect x="10.6" y="10.6" width="6.2" height="6.2" rx="1.4"/>'
        f"</g>"
    )


def hero_card(total_stars: int, active_count: int, theme: dict) -> str:
    w, h = 840, 158
    motif = f"""
  <g transform="translate(758 76)" fill="none">
    <circle cx="0" cy="0" r="33" stroke="{theme["motif_stroke"]}" stroke-width="1" stroke-dasharray="2.5 3.5"/>
    <circle cx="0" cy="0" r="20" stroke="{theme["motif_stroke"]}" stroke-width="1"/>
    <path d="M0 -28V28M-28 0H28" stroke="{theme["motif_stroke"]}" stroke-width="0.9"/>
    <path d="M0 -15 C4 -7.5 11 -4 15 0 C11 4 4 7.5 0 15 C-4 7.5 -11 4 -15 0 C-11 -4 -4 -7.5 0 -15 Z"
          fill="{theme["accent_soft"]}" stroke="{theme["accent"]}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="2.6" fill="{theme["accent"]}"/>
  </g>"""
    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        motif,
        text_el("LEXIAN  /  NANJING, CHINA", 28, 31, 10.5, "mono faint", "600", spacing="1.4"),
        f'<circle cx="624" cy="27.5" r="3" fill="{theme["accent"]}"/>',
        text_el("ANDROID  ·  LOCAL-FIRST AI", 812, 31, 10.5, "mono muted", "500", "end", "1.0"),
        text_el("Beyond the known.", 28, 72, 31, "serif ink", "700", spacing="-0.4"),
        text_el(
            "专注于 120Hz 实体质感移动应用、本地优先桌面工作台与多智能体工程工具。",
            28,
            99,
            13.8,
            "sans muted",
        ),
        f'<path class="rule" d="M28 119 H812"/>',
        text_el("FOCUS", 28, 140, 10, "mono faint", "600", spacing="1.2"),
        text_el("Flutter · Kotlin / Compose · TypeScript / Electron · Python · Java", 84, 140, 11.2, "mono muted"),
        text_el(
            f"{active_count} FEATURED PROJECTS  ·  {total_stars:,} STARS",
            812,
            140,
            10.5,
            "mono faint",
            "600",
            "end",
            "0.8",
        ),
    ]
    return svg_wrap(w, h, "Lexian — Editorial GitHub Profile", theme, body)


def featured_project_card(project: dict, repo_data: dict, theme: dict) -> str:
    w, h = 840, 148
    stars = repo_data["stars"]
    forks = repo_data["forks"]
    tag = repo_data["release_tag"] or "—"
    pill_palette = theme["pills"][project["pill"]]

    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        text_el(project["index"], 28, 37, 11, "mono faint", "600", spacing="0.8"),
        project_icon(project["icon"], 52, 22, theme["ink"], theme["accent"]),
        text_el(project["title"], 82, 38, 19, "sans ink", "650"),
        pill_el(project["tag"], 226, 20, pill_palette, 100),
        text_el(project["line1"], 28, 73, 14, "sans muted"),
        text_el(project["line2"], 28, 95, 14, "sans muted"),
        text_el(project["stack"], 28, 127, 11.5, "mono faint"),
        f'<path class="rule" d="M612 22 V126"/>',
        text_el("↗", 812, 36, 16, "sans accent", "500", "end"),
        text_el("STARS", 636, 44, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(f"{stars:,}", 636, 77, 26, "mono accent", "700"),
        text_el("FORKS", 726, 44, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(f"{forks:,}", 726, 77, 26, "mono ink", "700"),
        f'<path class="rule" d="M636 96 H812"/>',
        text_el("LATEST", 636, 123, 9.5, "mono faint", "600", spacing="1.1"),
        text_el(tag, 812, 123, 12.5, "mono ink", "600", "end"),
    ]
    return svg_wrap(w, h, project["title"], theme, body)


def compact_project_card(project: dict, repo_data: dict, theme: dict) -> str:
    w, h = 412, 180
    stars = repo_data["stars"]
    tag = repo_data["release_tag"] or "—"
    pill_palette = theme["pills"][project["pill"]]
    pill_width = 114 if len(project["tag"]) <= 14 else 130

    if stars > 0:
        right_meta = f"{tag}  ·  ★ {stars:,}"
    elif project.get("homepage_label"):
        right_meta = f"{tag}  ·  {project['homepage_label']}"
    else:
        right_meta = tag

    body = [
        f'<rect class="card" x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12"/>',
        text_el(project["index"], 24, 34, 11, "mono faint", "600", spacing="0.8"),
        project_icon(project["icon"], 46, 20, theme["ink"], pill_palette[1]),
        text_el(project["title"], 73, 35, 18, "sans ink", "650"),
        text_el("↗", 388, 34, 15, "sans muted", "500", "end"),
        pill_el(project["tag"], 24, 49, pill_palette, pill_width),
        text_el(project["line1"], 24, 95, 13.5, "sans muted"),
        text_el(project["line2"], 24, 117, 13.5, "sans muted"),
        f'<path class="rule" d="M24 139 H388"/>',
        text_el(project["stack"], 24, 160, 11.5, "mono faint"),
        text_el(right_meta, 388, 160, 11.5, "mono muted", "600", "end"),
    ]
    return svg_wrap(w, h, project["title"], theme, body)


def overview_card(metrics: dict, sizes: Counter, colors: dict, theme: dict) -> str:
    w, h = 840, 176
    panel_w = 412
    right_x = 428

    body = [
        # Left panel: Activity
        f'<rect class="card" x="0.5" y="0.5" width="{panel_w - 1}" height="{h - 1}" rx="12"/>',
        text_el("Activity", 24, 31, 15, "sans ink", "650"),
        text_el("PAST 12 MONTHS", 388, 30, 9.5, "mono faint", "600", "end", "1.1"),
        f'<path class="rule" d="M24 44 H388"/>',
        text_el(f'{metrics["stars"]:,}', 24, 83, 27, "mono accent", "700"),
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
        text_el("REPOSITORIES", 280, 156, 9, "mono faint", "600", spacing="0.8"),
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
        body.append(
            '<defs><clipPath id="lang-bar"><rect x="24" y="57" width="364" height="8" rx="4"/></clipPath></defs>'
        )
        body.append(f'<rect x="24" y="57" width="364" height="8" rx="4" fill="{theme["surface2"]}"/>')

        cursor = 24.0
        for idx, (name, size) in enumerate(top):
            color = colors.get(name) or "#8E8D88"
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                color = "#8E8D88"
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


def extract_release_summary(body: str) -> str:
    if not body:
        return "查看完整版本说明与安装包"
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*•]\s+", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"[`*_]", "", line).strip()
        if not line:
            continue
        line = line.rstrip("。.;；")
        if len(line) > 32:
            line = line[:31].rstrip("，、, ") + "…"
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
        summary = extract_release_summary(release.get("description") or "")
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


def render_all(metrics: dict, sizes: Counter, colors: dict, repo_lookup: dict):
    PROFILE.mkdir(parents=True, exist_ok=True)
    generated = {}
    for mode, theme in THEMES.items():
        generated[f"hero-{mode}.svg"] = hero_card(metrics["stars"], len(FEATURED_PROJECTS), theme)
        generated[f"overview-{mode}.svg"] = overview_card(metrics, sizes, colors, theme)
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
    originals = [repo for repo in repositories if not repo["isFork"]]

    sizes, colors = Counter(), {}
    for repo in originals:
        if repo["name"].casefold() == login.casefold():
            continue
        for entry in repo["languages"]["edges"]:
            language = entry["node"]
            sizes[language["name"]] += entry["size"]
            colors[language["name"]] = language["color"]

    metrics = {
        "stars": sum(repo["stargazerCount"] for repo in originals),
        "commits": account["contributionsCollection"]["totalCommitContributions"],
        "prs": account["pullRequests"]["totalCount"],
        "issues": account["issues"]["totalCount"],
        "repos": account["repositoriesContributedTo"]["totalCount"],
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

    render_all(metrics, sizes, colors, repo_lookup)


if __name__ == "__main__":
    main()
