import 'package:fl_clash/common/common.dart';
import 'package:fl_clash/enum/enum.dart';
import 'package:fl_clash/models/models.dart';
import 'package:fl_clash/providers/providers.dart';
import 'package:fl_clash/ui/icons/app_glyphs.dart';
import 'package:fl_clash/widgets/inherited.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:prism_ui/icons/animated_glyph.dart' show AnimatedGlyph;
import 'package:prism_ui/icons/glyph.dart' show Glyph;
import 'package:prism_ui/prism_ui.dart' as prism;

/// Prism UI navigation frame adapted to the Xray fork's existing page/provider
/// model. Xray runtime, configuration and page implementations are retained.
class PrismNavigationFrame extends ConsumerWidget {
  const PrismNavigationFrame({super.key, required this.child});

  final Widget child;

  Glyph _glyph(PageLabel label) => switch (label) {
    PageLabel.dashboard => AppGlyphs.dashboard,
    PageLabel.proxies => AppGlyphs.proxies,
    PageLabel.profiles => AppGlyphs.profiles,
    PageLabel.rules => AppGlyphs.rules,
    PageLabel.logs => AppGlyphs.logs,
    PageLabel.usage => AppGlyphs.dataUsage,
    PageLabel.tools => AppGlyphs.tools,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final navigation = ref.watch(navigationStateProvider);
    final isMobile = ref.watch(isMobileViewProvider);
    final floating = ref.watch(
      appSettingProvider.select((state) => state.floatingNavigationBar),
    );
    final expanded = ref.watch(
      appSettingProvider.select((state) => state.showSidebar),
    );
    final brightness = ref.watch(currentBrightnessProvider);
    final seedColor = ref.watch(
      genColorSchemeProvider(brightness).select((scheme) => scheme.primary),
    );
    final colorScheme = prism.ColorScheme.fromSeed(
      seedColor: seedColor,
      brightness: brightness,
    );
    final theme = prism.ThemeData(colorScheme: colorScheme);

    void selectPage(int index) {
      if (index < 0 || index >= navigation.navigationItems.length) return;
      ref
          .read(currentPageLabelProvider.notifier)
          .toPage(navigation.navigationItems[index].label);
    }

    return prism.Theme(
      data: theme,
      child: prism.Surface(
        color: prism.SurfaceLevel.page.colorOf(colorScheme),
        child: isMobile
            ? _MobileNavigationFrame(
                items: navigation.navigationItems,
                selectedIndex: navigation.currentIndex,
                floating: floating,
                onSelected: selectPage,
                child: child,
              )
            : Row(
                children: [
                  prism.AnimatedVisibility.sidebar(
                    visible: true,
                    child: prism.NavigationSidebar(
                      destinations: [
                        for (final item in navigation.navigationItems)
                          prism.SidebarDestination(
                            glyph: _glyph(item.label),
                            label: item.label.label,
                          ),
                      ],
                      selectedIndex: navigation.currentIndex,
                      expanded: expanded,
                      onToggle: () => ref
                          .read(appSettingProvider.notifier)
                          .update(
                            (state) => state.copyWith(
                              showSidebar: !state.showSidebar,
                            ),
                          ),
                      onSelected: selectPage,
                    ),
                  ),
                  Expanded(child: child),
                ],
              ),
      ),
    );
  }
}

class _MobileNavigationFrame extends StatelessWidget {
  const _MobileNavigationFrame({
    required this.items,
    required this.selectedIndex,
    required this.floating,
    required this.onSelected,
    required this.child,
  });

  final List<NavigationItem> items;
  final int selectedIndex;
  final bool floating;
  final ValueChanged<int> onSelected;
  final Widget child;

  Glyph _glyph(PageLabel label) => switch (label) {
    PageLabel.dashboard => AppGlyphs.dashboard,
    PageLabel.proxies => AppGlyphs.proxies,
    PageLabel.profiles => AppGlyphs.profiles,
    PageLabel.rules => AppGlyphs.rules,
    PageLabel.logs => AppGlyphs.logs,
    PageLabel.usage => AppGlyphs.dataUsage,
    PageLabel.tools => AppGlyphs.tools,
  };

  @override
  Widget build(BuildContext context) {
    final destinations = [
      for (final item in items)
        prism.NavigationDockDestination(
          glyph: _glyph(item.label),
          label: item.label.label,
        ),
    ];
    return Column(
      children: [
        Expanded(
          child: BottomInsetScope(
            inset: floating ? prism.NavigationDock.insetOf(context) : 0,
            child: child,
          ),
        ),
        prism.AnimatedVisibility.bottomNavigation(
          visible: floating,
          child: prism.BarItemPresence.held(
            child: prism.NavigationDock(
              destinations: destinations,
              selectedIndex: selectedIndex,
              onSelected: onSelected,
            ),
          ),
        ),
        prism.AnimatedVisibility.bottomNavigation(
          visible: !floating,
          child: prism.NavigationBar(
            destinations: [
              for (final (index, item) in items.indexed)
                prism.NavigationDestination(
                  icon: AnimatedGlyph(
                    glyph: _glyph(item.label),
                    filled: index == selectedIndex,
                  ),
                  label: item.label.label,
                ),
            ],
            selectedIndex: selectedIndex,
            onDestinationSelected: onSelected,
          ),
        ),
      ],
    );
  }
}
