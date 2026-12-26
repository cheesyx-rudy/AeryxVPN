# Build notes

- App source: wyusgw/FlClash, pinned by client/XrayReference.
- Xray engine: wyusgw/Xray-core commit 15c042d1290db2efdb4d10d4eea57fb62798c448, selected from the fork's main branch.
- Android target: ARM64 only.
- Importer overlay: client/patches/apply_xray_json_support.py.
- Build/test/release workflow: .github/workflows/build-xray-flclash.yml.

The overlay is applied during CI because the Xray app is a third-party submodule and this repository does not have write access to its upstream. The generated APK, not a modified upstream fork commit, is stored as a GitHub Release asset.

The UI migration to the original FlClash v0.9.5 Prism UI is not complete. The current source still uses the Xray fork's Material UI implementation.
