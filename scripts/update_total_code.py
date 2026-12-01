#!/usr/bin/env python3
"""Count source code lines in the owner's public, non-fork GitHub repositories."""

import json
import os
import pathlib
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone


OWNER = os.environ["GITHUB_OWNER"]
TOKEN = os.environ["GITHUB_TOKEN"]
EXCLUDED_DIRS = (
    "node_modules,vendor,third_party,third-party,dist,build,target,bin,obj,"
    ".venv,venv,coverage,.next,.nuxt,out,release,debug,generated"
)


def get_owned_public_repositories():
    repositories = []
    page = 1

    while True:
        url = (
            f"https://api.github.com/users/{OWNER}/repos"
            f"?type=owner&per_page=100&page={page}"
        )
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {TOKEN}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "total-public-code-counter",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            batch = json.load(response)

        if not batch:
            break

        repositories.extend(
            repository
            for repository in batch
            if repository["owner"]["login"].lower() == OWNER.lower()
            and repository["visibility"] == "public"
            and not repository["fork"]
        )
        page += 1

    return repositories


def count_repository_lines(repository, checkout_dir):
    destination = checkout_dir / repository["name"]
    subprocess.run(
        [
            "git",
            "clone",
            "--quiet",
            "--depth",
            "1",
            repository["clone_url"],
            str(destination),
        ],
        check=True,
        timeout=300,
    )

    result = subprocess.run(
        [
            "cloc",
            "--json",
            f"--exclude-dir={EXCLUDED_DIRS}",
            "--include-ext=rs,py,pyw,cs,cpp,h,hpp,c,html,css,js,jsx,ts,tsx,bat,cmd,ps1,sh,iss,gd,gdshader,java,go,php,rb,lua,vue,svelte,sql,ino",
            "--exclude-ext=lock,map",
            "--not-match-f=(^|/)[^/]*\\.min\\.(js|css)$",
            str(destination),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )
    report = json.loads(result.stdout)
    return report.get("SUM", {}).get("code", 0)


def make_badge(total, repository_count, updated):
    label = "Public repository code"
    value = f"{total:,} lines"
    label_width = len(label) * 7 + 20
    value_width = len(value) * 7 + 20
    width = label_width + value_width
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="28" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}, across {repository_count} public non-fork repositories, updated {updated}</title>
  <linearGradient id="g" x2="0" y2="100%">
    <stop offset="0" stop-color="#555"/>
    <stop offset="1" stop-color="#333"/>
  </linearGradient>
  <clipPath id="r"><rect width="{width}" height="28" rx="4"/></clipPath>
  <g clip-path="url(#r)" font-family="Verdana, DejaVu Sans, sans-serif" font-size="11">
    <rect width="{label_width}" height="28" fill="#444"/>
    <rect x="{label_width}" width="{value_width}" height="28" fill="#176ba0"/>
    <rect width="{width}" height="28" fill="url(#g)" opacity=".18"/>
    <text x="{label_width / 2}" y="18" fill="#fff" text-anchor="middle">{label}</text>
    <text x="{label_width + value_width / 2}" y="18" fill="#fff" text-anchor="middle">{value}</text>
  </g>
</svg>
"""


def main():
    repositories = get_owned_public_repositories()
    if not repositories:
        raise RuntimeError("GitHub returned no public owned repositories")

    total = 0
    with tempfile.TemporaryDirectory(prefix="total-public-code-") as temporary:
        checkout_dir = pathlib.Path(temporary)
        for repository in repositories:
            total += count_repository_lines(repository, checkout_dir)

    now = datetime.now(timezone.utc)
    updated = now.strftime("%Y-%m-%d")
    cache_version = now.strftime("%Y%m%d%H%M%S")
    pathlib.Path("total-code.svg").write_text(
        make_badge(total, len(repositories), updated),
        encoding="utf-8",
    )

    readme_path = pathlib.Path("README.md")
    readme = readme_path.read_text(encoding="utf-8")
    badge_label = "![Total lines of code across public repositories]"
    if readme.count(badge_label) != 1:
        raise RuntimeError("Expected exactly one total-code badge in README.md")
    badge_start = readme.index(badge_label)
    link_end = readme.index(")", badge_start)
    readme = (
        readme[:badge_start]
        + f"{badge_label}(total-code.svg?v={cache_version})"
        + readme[link_end + 1 :]
    )
    readme_path.write_text(readme, encoding="utf-8")

    print(
        f"Counted {total:,} code lines across "
        f"{len(repositories)} public non-fork repositories."
    )


if __name__ == "__main__":
    main()
