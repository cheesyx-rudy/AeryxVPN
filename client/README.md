# FLCXRAP Android client

Android Xray client based on the public FlClash Xray fork, with the original FlClash Prism UI layer ported onto the Xray application.

## Build output

The workflow **Build FLCXRAP Android** builds an Android ARM64 APK, uploads it as an Actions artifact, and publishes it to the repository release:

- Release: https://github.com/cheesyx-rudy/AeryxVPN/releases/tag/flcxrap-android
- APK: FLCXRAP-arm64.apk

The workflow initializes both source submodules, pins the Xray-core snapshot, applies the AeryxVPN JSON importer, ports the original FlClash UI support layer and shared screens, and builds the Android package in the stable environment (without the PRE banner).

## UI port

FLCXRAP uses the original FlClash Prism UI scaffolding, glyphs, navigation patterns and app-level UI components. The Xray implementation retains its native runtime, profile model, providers and actions. The main navigation includes Dashboard, Proxies, Profiles, Rules, Logs, Usage and Tools. Shared grouped settings/profile/data components are rendered through Prism surfaces and rows; Xray-specific workflows remain backed by their existing providers.

## AeryxVPN subscription support

The importer in `client/patches/apply_xray_json_support.py` accepts AeryxVPN's array of full Xray profiles, selects the Автовыбор profile, excludes internal freedom/blackhole outbounds, maps country-specific node regions, and resolves VLESS/VMess endpoints from `settings.vnext`. It converts imported nodes into the app's Xray runtime configuration; it does not claim to preserve every advanced top-level Xray config feature.

## Signing

No private release keystore is committed. Unless repository signing secrets are configured, the package uses the fork's development signing fallback and its `.dev` application ID. The display name, Android launcher label and notification title are **FLCXRAP**; the package/application ID remain stable for compatibility.

The Prism UI library is pinned to the exact submodule commit referenced by the original FlClash source (`db66611e073b940f2385406e3372be8747380c93`) to keep its UI API in sync.
