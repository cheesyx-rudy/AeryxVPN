# AeryxVPN Android client workspace

The application baseline is the official **FlClash** repository, pinned to tag
`v0.9.5` (commit `deba70d80d2af509171f9c6465de9d14719f0399`). This is the last
selected Mihomo baseline before the upstream move to Concord in `v0.9.6`.

`XrayReference` is a source reference only. It is the `wyusgw/FlClash` fork at
commit `c1e515283d73d33a1e859ca582a6a5c26839bef5`. It contains a working
Xray-core integration, including the Android JNI bridge and a nested
`core/Xray-core` submodule. It is **not** used as the app base: that fork
replaces Mihomo with Xray rather than offering two selectable engines.

Initialize both repositories and nested submodules:

```bash
git submodule update --init --recursive
```

The required implementation contract is in [DUAL_CORE_DESIGN.md](DUAL_CORE_DESIGN.md).

## Current scope

Android only. The FlClash UI and existing Mihomo path must remain the default.
Xray is an alternate engine selected from the home screen. Engine changes must
restart the Android VPN service transactionally; both engines must never own
the same TUN descriptor at the same time.

This workspace pins the source inputs. It does not claim that dual-core
switching or an APK has been completed.
