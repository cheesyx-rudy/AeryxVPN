#!/usr/bin/env python3
"""Install the Prism UI shell into the external Xray FlClash submodule."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

HOME_OLD = '''    return HomeBackScopeContainer(
      child: AppSidebarContainer(
        child: _HomeShell(
          child: Consumer(
            builder: (_, ref, _) {
              final navigationItems = ref
                  .watch(currentNavigationItemsStateProvider)
                  .value;
              final isMobile = ref.watch(isMobileViewProvider);
              final floating = ref.watch(_floatingBarProvider);
              return _HomePageView(
                navigationItems: navigationItems,
                pageBuilder: (_, index) {
                  final navigationItem = navigationItems[index];
                  return _NavigationPage(
                    key: ValueKey(navigationItem.label),
                    item: navigationItem,
                    isMobile: isMobile,
                    docked: isMobile && floating,
                    view: navigationItem.builder(context),
                  );
                },
              );
            },
          ),
        ),
      ),
    );'''
HOME_NEW = '''    return HomeBackScopeContainer(
      child: PrismNavigationFrame(
        child: Consumer(
          builder: (_, ref, _) {
            final navigationItems = ref
                .watch(currentNavigationItemsStateProvider)
                .value;
            final isMobile = ref.watch(isMobileViewProvider);
            final floating = ref.watch(_floatingBarProvider);
            return _HomePageView(
              navigationItems: navigationItems,
              pageBuilder: (_, index) {
                final navigationItem = navigationItems[index];
                return _NavigationPage(
                  key: ValueKey(navigationItem.label),
                  item: navigationItem,
                  isMobile: isMobile,
                  docked: isMobile && floating,
                  view: navigationItem.builder(context),
                );
              },
            );
          },
        ),
      ),
    );'''
NAV_ANCHOR = '''      NavigationItem(
        glyph: AppGlyphs.folder,
        label: PageLabel.rules,'''
NAV_REPLACEMENT = '''      NavigationItem(
        glyph: AppGlyphs.folder,
        label: PageLabel.profiles,
        builder: (_) =>
            const ProfilesView(key: GlobalObjectKey(PageLabel.profiles)),
      ),
      NavigationItem(
        glyph: AppGlyphs.folder,
        label: PageLabel.rules,'''


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--original-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    original_root = args.original_root.resolve()
    patch_dir = Path(__file__).resolve().parent / "prism_ui"

    pubspec_path = root / "pubspec.yaml"
    pubspec = pubspec_path.read_text(encoding="utf-8")
    if "  prism_ui:\n" not in pubspec:
        anchor = "  material_ui: ^1.4.0\n"
        if anchor not in pubspec:
            raise RuntimeError("Cannot locate material_ui dependency in pubspec.yaml")
        pubspec = pubspec.replace(
            anchor,
            anchor + "  prism_ui:\n"
            "    git:\n"
            "      url: https://github.com/chen08209/prism_ui.git\n"
            "      ref: db66611e073b940f2385406e3372be8747380c93\n",
            1,
        )
        pubspec_path.write_text(pubspec, encoding="utf-8")

    ui_dir = root / "lib/ui"
    ui_dir.mkdir(parents=True, exist_ok=True)

    original_ui = original_root / "lib/ui"
    if not original_ui.is_dir():
        raise RuntimeError(f"Original FlClash UI directory not found: {original_ui}")
    for source in original_ui.rglob("*.dart"):
        target = ui_dir / source.relative_to(original_ui)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    # Project overlay files adapt the original Prism shell to Xray's providers.
    for name in ("prism_glyphs.dart", "prism_navigation_frame.dart"):
        shutil.copyfile(patch_dir / name, ui_dir / name)

    home_path = root / "lib/pages/home.dart"
    home = home_path.read_text(encoding="utf-8")
    import_line = "import 'package:fl_clash/ui/prism_navigation_frame.dart';"
    if import_line not in home:
        anchor = "import 'package:fl_clash/widgets/widgets.dart';\n"
        if anchor not in home:
            raise RuntimeError("Cannot locate HomePage import insertion point")
        home = home.replace(anchor, anchor + import_line + "\n", 1)
    if "child: PrismNavigationFrame(" not in home:
        if HOME_OLD not in home:
            raise RuntimeError("Cannot locate the original Xray HomePage navigation shell")
        home = home.replace(HOME_OLD, HOME_NEW, 1)
    home_path.write_text(home, encoding="utf-8")

    navigation_path = root / "lib/views/navigation.dart"
    navigation = navigation_path.read_text(encoding="utf-8")
    if "label: PageLabel.profiles," not in navigation:
        if NAV_ANCHOR not in navigation:
            raise RuntimeError("Cannot locate Rules destination in navigation.dart")
        navigation = navigation.replace(NAV_ANCHOR, NAV_REPLACEMENT, 1)
    navigation_path.write_text(navigation, encoding="utf-8")

    print("Prism UI shell, responsive navigation and Profiles destination installed.")


if __name__ == "__main__":
    main()
