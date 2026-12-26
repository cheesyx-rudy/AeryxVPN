# FLCXRAP build notes

- App source: `wyusgw/FlClash`, pinned under `client/XrayReference`.
- Original UI reference: `concord-net/FlClash`, pinned under `client/FlClash`.
- Prism UI dependency: `chen08209/prism_ui` at original submodule commit `db66611e073b940f2385406e3372be8747380c93`.
- Xray engine: `wyusgw/Xray-core` commit `15c042d1290db2efdb4d10d4eea57fb62798c448`.
- Android target: ARM64.
- Importer overlay: `client/patches/apply_xray_json_support.py`.
- UI overlays: `client/patches/apply_prism_ui.py` and `client/patches/apply_flcxrap_ui.py`.
- Build/test/release workflow: `.github/workflows/build-xray-flclash.yml`.

The original FlClash `lib/ui` application layer is copied into the Xray source during CI. FLCXRAP then applies an Xray-adapted Prism navigation frame, a new Xray-provider-backed dashboard, and Prism-based shared grouped-page/card/row components. This migrates the original UI language into the Xray fork without copying Mihomo-specific runtime, providers or profile serialization.

The Xray runtime, JNI bridge, Xray-core submodule, profile model and AeryxVPN JSON importer remain authoritative. Screens that are Xray-specific retain their existing behavior while shared visual primitives use the original Prism UI system.

The Android build uses the stable app environment to avoid the PRE banner. The launcher label and notification branding are FLCXRAP; the package namespace and application ID are intentionally preserved.
