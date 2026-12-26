#!/usr/bin/env python3
"""Apply FLCXRAP Android branding without changing package/application IDs."""
from __future__ import annotations

import argparse
from pathlib import Path


def replace(path: Path, pairs: tuple[tuple[str, str], ...]) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    original = text
    for before, after in pairs:
        text = text.replace(before, after)
    if text != original:
        path.write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    root = parser.parse_args().root.resolve()

    replace(
        root / "lib/common/constant.dart",
        (("const appName = 'FlClash';", "const appName = 'FLCXRAP';"),),
    )
    replace(
        root / "android/common/src/main/res/values/strings.xml",
        (
            ('<string name="app_name">FlClash</string>', '<string name="app_name">FLCXRAP</string>'),
            ('<string name="service_channel_name">FlClash Service</string>', '<string name="service_channel_name">FLCXRAP Service</string>'),
        ),
    )
    replace(
        root / "android/app/src/debug/AndroidManifest.xml",
        (("FlClash Debug", "FLCXRAP Debug"),),
    )
    replace(
        root / "android/common/src/main/java/com/follow/clash/common/GlobalState.kt",
        (
            ('const val NOTIFICATION_CHANNEL = "FlClash"', 'const val NOTIFICATION_CHANNEL = "FLCXRAP"'),
            ('Log.d("FlClash", text)', 'Log.d("FLCXRAP", text)'),
        ),
    )
    replace(
        root / "android/service/src/main/java/com/follow/clash/service/modules/NotificationModule.kt",
        (('setContentTitle("FlClash")', 'setContentTitle("FLCXRAP")'),),
    )
    replace(
        root / "android/service/src/main/java/com/follow/clash/service/models/NotificationParams.kt",
        (('val title: String = "FlClash"', 'val title: String = "FLCXRAP"'),),
    )
    replace(
        root / "android/app/src/main/kotlin/com/follow/clash/models/State.kt",
        (('val currentProfileName: String = "FlClash"', 'val currentProfileName: String = "FLCXRAP"'),),
    )

    checks = {
        "Flutter app title": (root / "lib/common/constant.dart", "const appName = 'FLCXRAP';"),
        "Android launcher title": (root / "android/common/src/main/res/values/strings.xml", '<string name="app_name">FLCXRAP</string>'),
        "VPN notification title": (root / "android/service/src/main/java/com/follow/clash/service/modules/NotificationModule.kt", 'setContentTitle("FLCXRAP")'),
        "Debug launcher title": (root / "android/app/src/debug/AndroidManifest.xml", "FLCXRAP Debug"),
    }
    for label, (path, expected) in checks.items():
        if expected not in path.read_text(encoding="utf-8"):
            raise SystemExit(f"FLCXRAP branding validation failed: {label}")
    print("FLCXRAP branding applied and validated; package/application ID preserved.")


if __name__ == "__main__":
    main()
