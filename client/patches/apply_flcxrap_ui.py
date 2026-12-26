#!/usr/bin/env python3
"""Apply FLCXRAP navigation compatibility changes.

The previous implementation depended on a truncated ZIP containing four UI
files. Do not let an invalid optional overlay prevent the Xray application
from reaching analysis/build; preserve the fork's working screens instead.
"""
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

    files = {
        "grouped_page.dart": root / "lib/widgets/grouped_page.dart",
        "grouped_list.dart": root / "lib/widgets/grouped_list.dart",
        "dashboard.dart": root / "lib/views/dashboard.dart",
        "navigation.dart": root / "lib/views/navigation.dart",
    }
    overlay_valid = False
    if archive.is_file():
        try:
            with zipfile.ZipFile(archive) as source:
                bad_member = source.testzip()
                names = set(source.namelist())
                overlay_valid = bad_member is None and all(name in names for name in files)
                if overlay_valid:
                    for name, destination in files.items():
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(source.read(name))
                else:
                    print("WARNING: incomplete/corrupt UI overlay; retaining Xray fork screens.")
        except (OSError, zipfile.BadZipFile, EOFError) as error:
            print(f"WARNING: invalid UI overlay ({error}); retaining Xray fork screens.")
    else:
        print("WARNING: optional UI overlay is absent; retaining Xray fork screens.")

    enum_path = root / "lib/enum/enum.dart"
    enum_source = enum_path.read_text(encoding="utf-8")
    match = re.search(r"enum\\s+PageLabel\\s*\\{([^}]*)\\}", enum_source, re.S)
    if not match:
        raise RuntimeError("Cannot find PageLabel enum in Xray fork")
    labels = [part.strip() for part in match.group(1).split(",") if part.strip()]
    for label in ("dashboard", "proxies", "profiles", "rules", "tools", "logs", "usage"):
        if label not in labels:
            labels.append(label)
    enum_source = enum_source[:match.start()] + "enum PageLabel { " + ", ".join(labels) + " }" + enum_source[match.end():]
    enum_path.write_text(enum_source, encoding="utf-8")

    labels_path = root / "lib/common/l10n_labels.dart"
    labels_source = labels_path.read_text(encoding="utf-8")
    extension_start = labels_source.find("extension PageLabelL10n")
    if extension_start < 0:
        raise RuntimeError("Cannot find PageLabelL10n extension")
    switch_start = labels_source.find("return switch (this) {", extension_start)
    switch_end = labels_source.find("\\n    };", switch_start)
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
    labels_path.write_text(labels_source[:switch_start] + switch + labels_source[switch_end:], encoding="utf-8")

    if overlay_valid:
        home_path = root / "lib/views/home/home.dart"
        home_source = home_path.read_text(encoding="utf-8")
        home_source, count = re.subn(
            r"title:\\s*editing\\s*\\?\\s*''\\s*:\\s*(?:appName|context\\.appLocalizations\\.proxies)",
            "title: editing ? '' : context.appLocalizations.proxies",
            home_source,
            count=1,
        )
        if count == 1:
            home_path.write_text(home_source, encoding="utf-8")

    print("FLCXRAP compatibility migration applied.")
    

if __name__ == "__main__":
    main()
