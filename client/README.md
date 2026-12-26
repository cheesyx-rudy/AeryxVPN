# AeryxVPN Android client

Android Xray build workspace based on the public wyusgw/FLCXRAP fork.

## Build output

The workflow Build FLCXRAP builds an Android ARM64 APK, uploads it as an Actions artifact, and publishes it to the repository release:

- Release: https://github.com/cheesyx-rudy/AeryxVPN/releases/tag/flcxrap-android
- Artifact: FLCXRAP-arm64.apk

The workflow checks out the Xray application submodule and updates its nested Xray-core source to wyusgw/Xray-core commit 15c042d1290db2efdb4d10d4eea57fb62798c448 before building. This is the latest commit on that fork's main branch verified on 26 December 2026; it retains the fork's protocol extensions. It is not represented as the official upstream XTLS v26.12.22 tree.

## AeryxVPN subscription support

The script client/patches/apply_xray_json_support.py is applied in CI to the Xray fork before build. It adds support for AeryxVPN's array of full Xray profiles: the importer selects the Автовыбор profile, excludes internal freedom/blackhole outbounds, maps country-specific node regions, and resolves VLESS/VMess endpoints from settings.vnext.

The application converts imported nodes into its own Xray runtime configuration. This importer does not claim to preserve every top-level feature of a full Xray config (for example, the source profile's original balancers and burstObservatory objects).

## UI migration

The build applies a Prism UI migration overlay from client/patches. It pins the original FlClClash Prism UI submodule revision, adapts the upstream responsive navigation shell to the Xray fork's Riverpod navigation state, and exposes the existing Profiles screen in the navigation. Desktop navigation uses the Prism sidebar; mobile uses the Prism floating dock or bottom bar.

The Xray runtime, page providers, profile model, and AeryxVPN JSON importer remain in the Xray fork. The existing page bodies still contain Xray-fork Material UI components; they have not all been rewritten to their upstream Prism UI counterparts yet, so this is a staged UI migration rather than a claim of complete pixel-for-pixel parity.

## Signing

No private release keystore is committed. Unless repository signing secrets are configured in the workflow, the release build uses the fork's .dev application ID and debug signing fallback.


Application display name: **FLCXRAP**. The Dart package namespace and Android application ID remain unchanged to preserve source imports and avoid breaking in-place upgrades.
