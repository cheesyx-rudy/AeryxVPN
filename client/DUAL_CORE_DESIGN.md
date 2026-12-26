# Dual-core integration contract

## Source decisions

- App base: official `concord-net/FlClash`, tag `v0.9.5`, commit
  `deba70d80d2af509171f9c6465de9d14719f0399`.
- Xray implementation reference: `wyusgw/FlClash`, commit
  `c1e515283d73d33a1e859ca582a6a5c26839bef5`.
- Platform for the first implementation: Android only.
- Existing Mihomo implementation remains the default and must not regress.

## Why the Xray reference is not a drop-in replacement

The selected FlClash source exposes Mihomo to Android through Go mobile
bindings in `core/mobile/mobile.go` and `android/core/.../Core.kt`. The Xray
reference uses a separate CGo shared library, a JNI bridge, and its own
`core/lib.go`, `core/engine.go`, and Xray JSON configuration pipeline. Its
`core/go.mod` replaces `github.com/xtls/xray-core` with a local
`Xray-core` submodule; the Mihomo base replaces
`github.com/metacubex/mihomo` with `Clash.Meta`.

The Xray reference also builds Xray JSON from its profile model. The Mihomo
base consumes Clash YAML. Sharing the screen alone is not enough: a dual-core
app needs a deliberate profile/configuration boundary and must not silently
feed one engine the other engine's config.

## Required runtime design

1. Add a persisted `CoreEngine` setting with `mihomo` as the default.
2. Add one home-screen control. It displays the selected engine and uses a
   subtle engine-specific accent; it does not duplicate the settings page.
3. Put engine selection behind one Android runtime facade. Dart/UI code must
   not call JNI directly.
4. Serialize start, stop, and switch operations with one service-level lock.
5. On a switch: stop the active listener, stop the active core, release its
   TUN ownership, establish the VPN interface once, start the target core, and
   publish the new state only after the target accepted the descriptor. On
   failure, tear down the new interface and report a disconnected state; do
   not leave Android routes pointing at an inactive reader.
6. Give the Xray bridge distinct JNI symbols and a distinct shared-library
   name. It must not collide with the existing Mihomo `Core` object or
   `libcore.so`.
7. Keep separate engine configuration paths. The Xray path must either accept
   native Xray JSON/share-link profiles or use a tested Clash-to-Xray
   translator. Unsupported Clash fields/protocols must be reported, not
   silently dropped.
8. Keep traffic, logs, delay tests, and service lifecycle routed to the
   currently selected engine only.
9. Test repeated engine switches, failed starts, VPN revoke, process death,
   always-on VPN, IPv4/IPv6, per-app routing, and descriptor cleanup.

## UI behavior

- Default: Mihomo; existing FlClash theme and behavior stay unchanged.
- Xray: same layout, a small change to the home-screen engine indicator/accent.
- Changing engines while connected performs a controlled reconnect and shows
  progress/error state. It must never start both cores concurrently.

## Verification gate

A release is not complete until Android arm64 builds successfully and the
runtime tests above pass. A source import, UI-only toggle, or successful
compile of only one native core is not proof of dual-core operation.
