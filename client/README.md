# AeryxVPN Android client

Android Xray build workspace based on the public wyusgw/FlClash fork.

## Build output

The workflow Build AeryxVPN FlClash Xray builds an Android ARM64 APK, uploads it as an Actions artifact, and publishes it to the repository release:

- Release: https://github.com/cheesyx-rudy/AeryxVPN/releases/tag/aeryx-flclash-xray
- Artifact: AeryxVPN-FlClash-Xray-arm64.apk

The workflow checks out the Xray application submodule and updates its nested Xray-core source to wyusgw/Xray-core commit 15c042d1290db2efdb4d10d4eea57fb62798c448 before building. This is the latest commit on that fork's main branch verified on 26 December 2026; it retains the fork's protocol extensions. It is not represented as the official upstream XTLS v26.12.22 tree.

## AeryxVPN subscription support

The script client/patches/apply_xray_json_support.py is applied in CI to the Xray fork before build. It adds support for AeryxVPN's array of full Xray profiles: the importer selects the Автовыбор profile, excludes internal freedom/blackhole outbounds, maps country-specific node regions, and resolves VLESS/VMess endpoints from settings.vnext.

The application converts imported nodes into its own Xray runtime configuration. This importer does not claim to preserve every top-level feature of a full Xray config (for example, the source profile's original balancers and burstObservatory objects).

## UI status

The current Xray fork uses its own material_ui interface. The original FlClash v0.9.5 uses the newer prism_ui design system and a significantly different widget and page structure. The original UI has NOT been ported one-to-one in this branch; copying only the theme or home screen would not produce visual parity. A full UI migration still requires porting the upstream UI framework and reconciling its app-level APIs with the Xray runtime.

## Signing

No private release keystore is committed. Unless repository signing secrets are configured in the workflow, the release build uses the fork's .dev application ID and debug signing fallback.
