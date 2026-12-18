#!/usr/bin/env python3
"""Update one pinned PGO AppImage using its upstream GitHub releases."""

import argparse
import base64
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Package:
    repo: str
    field: str
    prefix: str
    version_pattern: str
    asset_template: str
    prereleases: bool = False
    numeric: bool = True

    def tag(self, version):
        return self.prefix + version

    def asset(self, version):
        return self.asset_template.format(version=version)

    def url(self, version):
        return f"https://github.com/{self.repo}/releases/download/{self.tag(version)}/{self.asset(version)}"

    def version(self, tag):
        match = re.fullmatch(re.escape(self.prefix) + f"({self.version_pattern})", tag)
        return match.group(1) if match else None


PACKAGES = {
    "lichii": Package("zortos293/Lichii", "build", "build-", r"\d+", "lichii-linux-x86_64-pgo.AppImage"),
    # Keep the existing test-build channel (hash-based tags, not numeric builds).
    "cheezyemu": Package("CheezerWheezer/CheezyEmu", "build", "test-", r"[0-9a-f]{7,40}", "cheezyemu-linux-x86_64-pgo.AppImage", prereleases=True, numeric=False),
}


def releases_for(package):
    data = subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", f"repos/{package.repo}/releases?per_page=100"],
        text=True,
    )
    return [release for page in json.loads(data) for release in page]


def latest_release(package, releases, current):
    candidates = []
    for release in releases:
        version = package.version(release["tag_name"])
        if not version or release["draft"] or (release["prerelease"] and not package.prereleases):
            continue
        if not release.get("published_at"):
            continue
        matching = [
            asset for asset in release["assets"]
            if asset["name"] == package.asset(version)
            and asset["state"] == "uploaded"
        ]
        if not matching:
            continue
        if len(matching) != 1 or matching[0]["browser_download_url"] != package.url(version):
            raise ValueError(f"Unexpected asset URL or duplicate assets for {release['tag_name']}")
        key = tuple(map(int, version.split("."))) if package.numeric else release["published_at"]
        candidates.append((key, version, matching[0]))

    if not candidates:
        raise ValueError(f"No matching published PGO AppImage releases found in {package.repo}")

    _, version, asset = max(candidates, key=lambda item: item[0])
    if package.numeric:
        if tuple(map(int, version.split("."))) < tuple(map(int, current.split("."))):
            raise ValueError(f"Latest available version {version} is older than pinned {current}; refusing downgrade")
    elif not any(item[1] == current for item in candidates):
        # Commit hashes cannot be compared numerically; do not switch blindly
        # if upstream has removed the currently pinned release.
        raise ValueError(f"Pinned test build {current} is not in upstream releases; review manually")

    return version, asset


def sri_hash(asset):
    digest = asset.get("digest")
    if digest:
        if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
            raise ValueError("Unexpected release asset digest")
        return "sha256-" + base64.b64encode(bytes.fromhex(digest[7:])).decode("ascii")
    # Older GitHub assets sometimes lack digests. Fetch without executing.
    result = subprocess.check_output(
        ["nix", "store", "prefetch-file", "--json", "--hash-type", "sha256", asset["browser_download_url"]],
        text=True,
    )
    value = json.loads(result)["hash"]
    if not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", value):
        raise ValueError("Unexpected prefetch hash")
    return value


def replace_one(pattern, replacement, text):
    updated, count = re.subn(pattern, lambda _: replacement, text, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Expected exactly one match for {pattern}, got {count}")
    return updated


def update_text(text, name, releases, get_hash=sri_hash):
    package = PACKAGES[name]
    block = re.search(rf"(?ms)^  {re.escape(name)} =\n.*?(?=^  \w+ =\n|^}})", text)
    if block is None:
        raise ValueError(f"Cannot locate package block for {name}")
    body = block.group(0)
    version_re = rf'^      {package.field} = "([^"]+)";$'
    hash_re = r'^        hash = "(sha256-[A-Za-z0-9+/]{43}=)";$'
    versions = re.findall(version_re, body, flags=re.MULTILINE)
    hashes = re.findall(hash_re, body, flags=re.MULTILINE)
    if len(versions) != 1 or len(hashes) != 1 or not package.version(package.tag(versions[0])):
        raise ValueError(f"Unexpected version/hash layout for {name}")

    old_version, old_hash = versions[0], hashes[0]
    # This updater must never re-pin a different repo or an unrelated asset.
    variable = "${" + package.field + "}"
    expected_url = f'        url = "{package.url(variable)}";'
    if body.count(expected_url) != 1:
        raise ValueError(f"Unexpected fetchurl for {name}; review updater configuration")

    new_version, asset = latest_release(package, releases, old_version)
    new_hash = get_hash(asset)
    if new_version == old_version:
        if new_hash != old_hash:
            raise ValueError(f"{name} asset digest changed at the same tag; review manually")
        return text, f"{name} is already at {old_version}"

    body = replace_one(version_re, f'      {package.field} = "{new_version}";', body)
    body = replace_one(hash_re, f'        hash = "{new_hash}";', body)
    updated = text[:block.start()] + body + text[block.end():]
    return updated, f"{name}: {old_version} → {new_version} ({package.tag(new_version)})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", choices=PACKAGES)
    parser.add_argument("--file", type=Path, default=Path(__file__).resolve().parents[1] / "package.nix")
    args = parser.parse_args()
    original = args.file.read_text()
    updated, summary = update_text(original, args.package, releases_for(PACKAGES[args.package]))
    if updated != original:
        args.file.write_text(updated)
    print(summary)


if __name__ == "__main__":
    main()
