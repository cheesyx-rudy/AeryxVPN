# Build notes

- App source: wyusgw/FLCXRAP, pinned by client/XrayReference.
- Xray engine: wyusgw/Xray-core commit 15c042d1290db2efdb4d10d4eea57fb62798c448, selected from the fork's main branch.
- Android target: ARM64 only.
- Importer overlay: client/patches/apply_xray_json_support.py.
- Build/test/release workflow: .github/workflows/build-xray-flclash.yml.

The overlay is applied during CI because the Xray app is a third-party submodule and this repository does not have write access to its upstream. The generated APK, not a modified upstream fork commit, is stored as a GitHub Release asset.

The CI overlay adds the original FLCXRAP Prism UI dependency at submodule revision cae9a43572bddb9b20b9350ef7fde3f434a758c7.

- The HomePage shell is adapted to Prism responsive desktop sidebar and mobile navigation dock/bar, using the Xray fork's existing navigation providers.
- The existing Profiles page is included in the navigation.
- Xray runtime, providers and subscription importer remain in place. Page bodies still include Xray-fork Material UI widgets; full page-by-page visual parity is not yet complete.


The Android launcher label, notification title and release artifact are branded FLCXRAP. The package namespace/application ID remain stable for compatibility.
