#!/usr/bin/env python3
"""Apply the FLCXRAP screen and shared-component migration to the Xray app."""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    patch = Path(__file__).resolve().parent / "flcxrap_ui"
    archive = patch / "flcxrap_ui.zip"
    if not archive.is_file():
        raise FileNotFoundError(f"Missing FLCXRAP UI archive: {archive}")

    files = {
        "grouped_page.dart": root / "lib/widgets/grouped_page.dart",
        "grouped_list.dart": root / "lib/widgets/grouped_list.dart",
        "dashboard.dart": root / "lib/views/dashboard.dart",
        "navigation.dart": root / "lib/views/navigation.dart",
    }
    with zipfile.ZipFile(archive) as source:
        names = set(source.namelist())
        for name, destination in files.items():
            if name not in names:
                raise RuntimeError(f"{name} missing from FLCXRAP UI archive")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read(name))

    enum_path = root / "lib/enum/enum.dart"
    enum_source = enum_path.read_text(encoding="utf-8")
    match = re.search(r"enum\s+PageLabel\s*\{([^}]*)\}", enum_source, re.S)
    if not match:
        raise RuntimeError("Cannot find PageLabel enum in Xray fork")
    labels = [part.strip() for part in match.group(1).split(",") if part.strip()]
    for label in ("dashboard", "proxies", "profiles", "rules", "tools", "logs", "usage"):
        if label not in labels:
            labels.append(label)
    enum_source = (
        enum_source[:match.start()]
        + "enum PageLabel { " + ", ".join(labels) + " }"
        + enum_source[match.end():]
    )
    enum_path.write_text(enum_source, encoding="utf-8")

    labels_path = root / "lib/common/l10n_labels.dart"
    labels_source = labels_path.read_text(encoding="utf-8")
    extension_start = labels_source.find("extension PageLabelL10n")
    if extension_start < 0:
        raise RuntimeError("Cannot find PageLabelL10n extension")
    switch_start = labels_source.find("return switch (this) {", extension_start)
    switch_end = labels_source.find("\n    };", switch_start)
    if switch_start < 0 or switch_end < 0:
        raise RuntimeError("Cannot find PageLabelL10n switch")
    switch = """return switch (this) {
      PageLabel.dashboard => appLocalizations.home,
      PageLabel.proxies => appLocalizations.proxies,
      PageLabel.profiles => appLocalizations.profiles,
      PageLabel.rules => appLocalizations.rules,
      PageLabel.tools => appLocalizations.settings,
      PageLabel.logs => appLocalizations.logs,
      PageLabel.usage => appLocalizations.statistics,"""
    labels_source = labels_source[:switch_start] + switch + labels_source[switch_end:]
    labels_path.write_text(labels_source, encoding="utf-8")

    home_path = root / "lib/views/home/home.dart"
    home_source = home_path.read_text(encoding="utf-8")
    home_source, count = re.subn(
        r"title:\s*editing\s*\?\s*''\s*:\s*(?:appName|context\.appLocalizations\.proxies)",
        "title: editing ? '' : context.appLocalizations.proxies",
        home_source,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Cannot set the former node list title to Proxies")
    home_path.write_text(home_source, encoding="utf-8")

    print("FLCXRAP navigation, Dashboard and shared Prism page components installed.")


if __name__ == "__main__":
    main()
