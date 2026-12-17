# Nix-nx2-emulators

An x86_64-linux Nix flake wrapping the upstream PGO AppImages for Lichii and CheezyEmu. Lichii is the default package and app.

```sh
nix run .
nix run .#lichii
nix run .#cheezyemu
```

## Automated updates

The **Update flake packages** workflow runs daily at 10:23 UTC and can be started from Actions → Update flake packages → Run workflow. It runs three independent checks and opens or refreshes one PR per changed dependency.

| Target | Release channel |
| --- | --- |
| Lichii | Numbered, non-prerelease `build-N` releases from `zortos293/Lichii` |
| CheezyEmu | Existing `test-COMMIT` prerelease channel from `CheezerWheezer/CheezyEmu` |
| nixpkgs | Existing `nixos-unstable` flake input |

The updater selects the exact uploaded Linux x86_64 PGO AppImage, converts the GitHub asset SHA-256 to Nix SRI format (or downloads to compute the hash if the API has no digest), and refuses downgrades, unexpected source URLs, or changed hashes at an existing tag. Updated emulator packages are built before a PR is created; nixpkgs updates are checked with `nix flake check --no-build`. One unavailable upstream or failed build does not block the other targets. A failed target keeps its old pin and appears as a failed job in Actions.

GitHub setup (once):

1. Merge the workflow into the default branch.
2. In the repository's **Settings → Actions → General → Workflow permissions**, allow GitHub Actions to create and approve pull requests. The workflow requests the required write permissions only in the PR-publishing job.
3. Run the workflow manually for the first check. Review and merge the resulting PRs as appropriate. Updates are not automatically merged.

Use `automated-update/*` branches for automation only. The workflow refreshes them on subsequent runs rather than creating duplicate PRs. Build checks run in the updater before PR creation; do not assume that a PR opened with the built-in GitHub token will trigger unrelated workflows.

### Manual updates

With Nix and an authenticated GitHub CLI:

```sh
python3 scripts/update_packages.py lichii
nix build --no-link --no-update-lock-file .#lichii
nix flake update
nix flake check --no-build --no-update-lock-file
python3 -m unittest discover -s scripts -p 'test_*.py'
```

Inspect the diff before committing.
