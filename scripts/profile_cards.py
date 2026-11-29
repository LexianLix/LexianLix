"""Render the profile README cards using public GitHub data."""

import json
import os
import re
from collections import Counter
from html import escape
from math import ceil
from pathlib import Path
from urllib.request import Request, urlopen


PROFILE = Path(__file__).resolve().parents[1] / "profile"
PROJECTS = {
    "manxia": ("漫匣 Manxia", "Flutter 开源漫画阅读器，提供立体书架、", "来源插件和 WebDAV 同步。", "Flutter · Android"),
    "asteria": ("Asteria", "本地优先的 AI 论文工作台，支持论文发现、", "阅读、翻译与批注。", "桌面应用 · 本地优先"),
    "hexu-updates": ("禾序", "整理课表与校园服务的 Android 助手。", "从这里获取安装包与版本说明。", "Android · 版本发布"),
}

ACCOUNT = """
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
        languages(first: 100, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

STYLES = """
  svg { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif; }
  .frame { fill: #fff8fa; stroke: #ead7e0; }
  .heading { fill: #9d3c65; font-weight: 650; }
  .body { fill: #29242c; }
  .muted { fill: #655a66; }
  .rule { stroke: #ead7e0; }
  .blue .frame { fill: #f9fbff; stroke: #dbe5f1; }
  .blue .heading { fill: #2b5b97; }
  @media (prefers-color-scheme: dark) {
    .frame { fill: #231a23; stroke: #443142; }
    .heading { fill: #efa5c4; }
    .body { fill: #f1e9ef; }
    .muted { fill: #c6b6c3; }
    .rule { stroke: #443142; }
    .blue .frame { fill: #18222f; stroke: #304156; }
    .blue .heading { fill: #a5cbff; }
  }
"""


def fetch_account(login, token):
    variables = {"login": login, "after": None}
    repositories = []
    while True:
        request = Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": ACCOUNT, "variables": variables}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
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


def label(value, x, y, size, style="body", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" class="{style}" {extra}>{escape(str(value))}</text>'


def card(width, height, title, contents, blue=False):
    theme = ' class="blue"' if blue else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"{theme} role="img">\n'
        f'<title>{escape(title)}</title>\n<style>{STYLES}</style>\n'
        f'<rect class="frame" x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="13"/>\n'
        + "\n".join(contents)
        + "\n</svg>\n"
    )


def stats_card(values):
    title = "GitHub Stats"
    contents = [label(title, 20, 32, 19, "heading")]
    contents.append(label("PUBLIC ACTIVITY", 370, 30, 10, "muted", 'text-anchor="end" letter-spacing="1"'))
    for index, (name, count) in enumerate(values):
        y = 59 + index * 23
        contents.append(label(name, 20, y, 13))
        contents.append(label(f"{count:,}", 370, y, 15, "heading", 'text-anchor="end"'))
        if index < len(values) - 1:
            contents.append(f'<path class="rule" d="M20 {y + 8}H370"/>')
    return card(390, 170, title, contents)


def language_card(sizes, colors, width=298):
    title = "Most Used Languages"
    contents = [label(title, 19, 32, 19, "heading")]
    total = sum(sizes.values())
    if not total:
        contents.append(label("No public language data yet.", 19, 68, 13, "muted"))
        return card(width, 170, title, contents, blue=True)

    top = sizes.most_common(6)
    if len(sizes) > len(top):
        top.append(("Other", total - sum(size for _, size in top)))

    bar_width = width - 38
    contents.append(f'<defs><clipPath id="bar"><rect x="19" y="49" width="{bar_width}" height="8" rx="4"/></clipPath></defs>')
    x = 19
    rows = ceil(len(top) / 2)
    column_width = (width - 30) // 2
    for index, (name, size) in enumerate(top):
        color = colors.get(name) or "#8b8fa4"
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = "#8b8fa4"
        segment = bar_width * size / total
        contents.append(f'<rect x="{x:.3f}" y="49" width="{segment:.3f}" height="8" fill="{color}" clip-path="url(#bar)"/>')
        x += segment

        column, row = divmod(index, rows)
        left, y = 19 + column_width * column, 81 + 19 * row
        short_name = name if len(name) <= 12 else name[:11] + "…"
        contents.append(f'<circle cx="{left + 4}" cy="{y - 4}" r="4" fill="{color}"/>')
        contents.append(label(short_name, left + 13, y, 11.5))
        contents.append(label(f"{size / total:.1%}", left + column_width - 9, y, 11.5, "muted", 'text-anchor="end"'))
    contents.append(label("Original public repositories · by code bytes", 19, 157, 10.5, "muted"))
    return card(width, 170, title, contents, blue=True)


def overview_card(values, sizes, colors, mobile=False):
    width, height = (390, 350) if mobile else (694, 170)
    x, y = (0, 180) if mobile else (396, 0)
    languages = language_card(sizes, colors, width=390 if mobile else 298)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        + stats_card(values)
        + f'<g transform="translate({x} {y})">\n{languages}</g>\n</svg>\n'
    )


def project_card(project, stars, forks, mobile=False):
    title, first_line, second_line, category = project
    width, height = (356, 126) if mobile else (694, 105)
    contents = [
        '<path class="heading" d="M23 18h12v14H25a2 2 0 0 0 0 4h10v2H25a4 4 0 0 1-4-4V22a4 4 0 0 1 2-4zm2 2a2 2 0 0 0-2 2v9a4 4 0 0 1 2-1h8V20z"/>',
        label(title, 45, 34, 20, "heading"),
        label("↗", width - 20, 33, 17, "heading", 'text-anchor="end"'),
        label(first_line if mobile else first_line + second_line, 21, 61, 15),
    ]
    if mobile:
        contents.append(label(second_line, 21, 82, 15))
    contents.append(label(category, 21, height - 17, 12, "muted"))
    contents.append(label(f"★ {stars:,} · Forks {forks:,}", width - 20, height - 17, 12, "muted", 'text-anchor="end"'))
    return card(width, height, title, contents)


def render_cards(values, sizes, colors, repositories):
    cards = {
        "overview.svg": overview_card(values, sizes, colors),
        "overview-mobile.svg": overview_card(values, sizes, colors, mobile=True),
    }
    for name, project in PROJECTS.items():
        stars, forks = repositories[name]
        cards[f"{name}.svg"] = project_card(project, stars, forks)
        cards[f"{name}-mobile.svg"] = project_card(project, stars, forks, mobile=True)
    for filename, svg in cards.items():
        (PROFILE / filename).write_text(svg, encoding="utf-8", newline="\n")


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

    values = [
        ("Stars earned", sum(repo["stargazerCount"] for repo in originals)),
        ("Commits · past year", account["contributionsCollection"]["totalCommitContributions"]),
        ("Pull requests", account["pullRequests"]["totalCount"]),
        ("Issues opened", account["issues"]["totalCount"]),
        ("Repositories contributed to", account["repositoriesContributedTo"]["totalCount"]),
    ]
    projects = {repo["name"]: (repo["stargazerCount"], repo["forkCount"]) for repo in repositories}
    render_cards(values, sizes, colors, projects)


if __name__ == "__main__":
    main()
