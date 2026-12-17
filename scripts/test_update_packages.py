import base64
import unittest
from unittest.mock import patch

from update_packages import PACKAGES, latest_release, sri_hash, update_text

DIGEST = "ab" * 32
HASH = "sha256-" + base64.b64encode(bytes.fromhex(DIGEST)).decode()
OLD_DIGEST = "01" * 32
OLD_HASH = "sha256-" + base64.b64encode(bytes.fromhex(OLD_DIGEST)).decode()


def release(name, version, *, date="2026-01-02T01:00:00Z", pre=False, draft=False, asset=True, digest=DIGEST):
    package = PACKAGES[name]
    return {
        "tag_name": package.tag(version),
        "draft": draft,
        "prerelease": pre,
        "published_at": date,
        "assets": [
            {"name": package.asset(version), "state": "uploaded", "browser_download_url": package.url(version), "digest": "sha256:" + digest}
        ] if asset else [],
    }


def fixture():
    blocks = []
    for name, version in (("lichii", "650"), ("cheezyemu", "c1eecfd")):
        package = PACKAGES[name]
        url = package.url("${" + package.field + "}")
        blocks.append(f'''  {name} =
    let
      {package.field} = "{version}";
    in
    mkEmulator {{
      src = fetchurl {{
        url = "{url}";
        hash = "{OLD_HASH}";
      }};
    }};
''')
    return "{\n" + "".join(blocks) + "}\n"


class UpdateTests(unittest.TestCase):
    def test_lichii_only_own_block_changes(self):
        old = fixture()
        updated, _ = update_text(old, "lichii", [
            release("lichii", "715"),
            release("lichii", "716", pre=True),
            release("lichii", "717", draft=True),
            release("lichii", "718", asset=False),
        ])
        expected = old.replace('build = "650"', 'build = "715"').replace(OLD_HASH, HASH, 1)
        self.assertEqual(updated, expected)

    def test_lichii_numeric_build_not_nightly(self):
        releases = [release("lichii", "1000"), release("lichii", "999"), release("lichii", "2000", asset=False)]
        nightly = release("lichii", "9000", pre=True)
        nightly["tag_name"] = "nightly"
        releases.append(nightly)
        version, _ = latest_release(PACKAGES["lichii"], releases, "650")
        self.assertEqual(version, "1000")

    def test_cheezyemu_test_channel_and_date(self):
        old = release("cheezyemu", "c1eecfd", date="2026-01-01T00:00:00Z", pre=True)
        latest = release("cheezyemu", "0abc123", date="2026-01-03T00:00:00Z", pre=True)
        main = release("cheezyemu", "abcd123", date="2026-01-04T00:00:00Z", pre=True)
        main["tag_name"] = "build-12"
        updated, _ = update_text(fixture(), "cheezyemu", [latest, main, old])
        self.assertIn('build = "0abc123"', updated)
        self.assertIn(HASH, updated)

    def test_missing_current_test_pin_rejected(self):
        with self.assertRaisesRegex(ValueError, "Pinned test build"):
            latest_release(PACKAGES["cheezyemu"], [release("cheezyemu", "abcd123", pre=True)], "c1eecfd")

    def test_no_matching_asset_rejected(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            latest_release(PACKAGES["lichii"], [release("lichii", "715", asset=False)], "650")

    def test_no_downgrade(self):
        with self.assertRaisesRegex(ValueError, "refusing downgrade"):
            latest_release(PACKAGES["lichii"], [release("lichii", "649")], "650")

    def test_same_pin_is_noop(self):
        old = fixture()
        updated, _ = update_text(old, "lichii", [release("lichii", "650", digest=OLD_DIGEST)])
        self.assertEqual(updated, old)

    def test_same_tag_different_hash_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest changed"):
            update_text(fixture(), "lichii", [release("lichii", "650")])

    def test_unexpected_upstream_url_rejected(self):
        item = release("lichii", "651")
        item["assets"][0]["browser_download_url"] = "https://example.com/untrusted"
        with self.assertRaisesRegex(ValueError, "Unexpected asset URL"):
            update_text(fixture(), "lichii", [item])

    def test_missing_digest_falls_back_to_nix(self):
        url = PACKAGES["lichii"].url("651")
        with patch("update_packages.subprocess.check_output", return_value='{"hash":"' + HASH + '"}') as prefetch:
            self.assertEqual(sri_hash({"browser_download_url": url}), HASH)
            prefetch.assert_called_once_with(
                ["nix", "store", "prefetch-file", "--json", "--hash-type", "sha256", url], text=True
            )


if __name__ == "__main__":
    unittest.main()
