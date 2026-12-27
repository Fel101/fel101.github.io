"""Refresh installer links and sizes from GitHub's latest stable release assets."""

import argparse
import html
import json
import os
import re
import struct
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
OWNER = "Fel101"
APPS = {
    "slate": ("fels-voice-slate", "Voice Slate"),
    "lab": ("fels-voice-lab", "Voice Lab"),
    "forge": ("fels-npc-forge", "NPC Forge"),
    "altera": ("fels-altera", "Altera"),
}


def open_url(url, **headers):
    return urlopen(Request(url, headers={"User-Agent": "FelsStudio-downloads", **headers}), timeout=30)


def latest_assets(repo, *, verify=False):
    repository = f"https://github.com/{OWNER}/{repo}"
    token = os.environ.get("GITHUB_TOKEN")          # in the daily workflow, where the shared address runs out of nameless requests
    with open_url(f"https://api.github.com/repos/{OWNER}/{repo}/releases/latest", Accept="application/vnd.github+json",
                  **({"Authorization": f"Bearer {token}"} if token else {})) as response:
        release = json.load(response)
    tag = release["tag_name"]
    downloads = release["assets"]
    installers = [item for item in downloads if item["name"].lower().endswith(".exe")]
    if len(installers) != 1:
        raise ValueError(f"{repo} {tag} must publish one Windows installer")
    installer = installers[0]
    checksum = next(item for item in downloads if item["name"] == "SHA256SUMS")
    if installer["size"] <= 0:
        raise ValueError(f"{repo} {tag} lists an empty installer")
    for item in (installer, checksum):
        expected = f"{repository}/releases/download/{quote(tag, safe='')}/{quote(item['name'], safe='')}"
        if item["browser_download_url"] != expected:
            raise ValueError(f"{repo} lists an unexpected download URL")
    notes = f"{repository}/releases/tag/{quote(tag, safe='')}"
    if verify:
        verify_download(installer, checksum)
    return tag.removeprefix("v"), installer, checksum, notes


def verify_download(installer, checksum):
    """Check the public executable destination and checksum without running the installer."""
    with open_url(installer["browser_download_url"], Range="bytes=0-4095") as response:
        served_size = response.headers.get("Content-Range", "/").rsplit("/", 1)[-1]
        if not served_size:
            served_size = response.headers.get("Content-Length")
        if int(served_size or 0) != installer["size"]:
            raise ValueError("Installer size differs from release metadata")
        header = response.read(4096)
    if not header.startswith(b"MZ"):
        raise ValueError("Installer destination does not serve a Windows executable")
    pe_offset = struct.unpack_from("<I", header, 60)[0]
    if header[pe_offset:pe_offset + 4] != b"PE\0\0":
        raise ValueError("Installer destination does not serve a PE file")
    header_offset = pe_offset + 24
    magic = struct.unpack_from("<H", header, header_offset)[0]
    if magic not in (0x10B, 0x20B):
        raise ValueError("Installer PE format was not recognized")
    certificate_offset = header_offset + (96 if magic == 0x10B else 112) + 4 * 8
    _, certificate_size = struct.unpack_from("<II", header, certificate_offset)
    with open_url(checksum["browser_download_url"]) as response:
        sums = response.read(65536).decode("utf-8-sig")
    digest = installer.get("digest", "").removeprefix("sha256:")
    if not re.search(rf"^{re.escape(digest)}[ \t]+\*?{re.escape(installer['name'])}\r?$", sums, re.M) or not re.fullmatch(
        r"[a-f0-9]{64}", digest
    ):
        raise ValueError(f"GitHub and SHA256SUMS disagree for {installer['name']}")
    signature = "certificate table present" if certificate_size else "no Authenticode certificate table"
    print(f"{installer['name']}: HTTP destination and SHA-256 listing checked, {signature}")


def render(app_name, release):
    version, installer, checksum, notes = release
    size = f"{installer['size'] / 1_000_000:.1f} MB"
    return [
        f'<a class="button primary" data-installer href="{html.escape(installer["browser_download_url"])}" '
        f'aria-label="Download {app_name} for Windows, version {html.escape(version)}, {size}">Download for Windows</a>',
        f'<span class="release-size" data-release-size>v{html.escape(version)} · {size}</span>',
        f'<a data-release-notes href="{html.escape(notes)}" aria-label="{app_name} release notes">Release notes</a>',
        f'<a data-checksum href="{html.escape(checksum["browser_download_url"])}" aria-label="{app_name} SHA-256 checksums">SHA-256</a>',
    ]


def refresh(page, releases):
    def block(match):
        indent, key = match.groups()
        links = render(APPS[key][1], releases[key])
        return "\n".join([f"{indent}<!-- download:{key} -->", *(indent + line for line in links),
                          f"{indent}<!-- /download -->"])

    return re.sub(r"^([ \t]*)<!-- download:(\w+) -->\n.*?^[ \t]*<!-- /download -->", block, page, flags=re.M | re.S)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check each public installer and checksum download")
    options = parser.parse_args()
    releases = {key: latest_assets(repo, verify=options.verify) for key, (repo, _) in APPS.items()}
    for path in (ROOT / "index.html", ROOT / "voice-lab" / "index.html"):
        original = path.read_text(encoding="utf-8")
        updated = refresh(original, releases)
        if updated != original:
            path.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
