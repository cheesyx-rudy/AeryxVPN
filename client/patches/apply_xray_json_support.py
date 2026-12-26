#!/usr/bin/env python3
"""Apply AeryxVPN multi-profile Xray JSON support to the FlClash Xray fork."""
from __future__ import annotations
import argparse
from pathlib import Path

PARSER_BLOCK = r"""
// AeryxVPN full-profile array support: select its auto profile and retain
// region metadata from the country-specific profiles.
Map<String, dynamic>? _jsonObjectMap(Object? value) {
  if (value is Map) return Map<String, dynamic>.from(value);
  return null;
}

Map<String, dynamic>? _firstJsonMap(Object? value) {
  if (value is List) {
    for (final item in value) {
      final result = _jsonObjectMap(item);
      if (result != null) return result;
    }
  }
  return _jsonObjectMap(value);
}

Map<String, dynamic> _outboundEndpoint(Map<String, dynamic> outbound) {
  final settings = _jsonObjectMap(outbound['settings']) ?? <String, dynamic>{};
  final endpoint = _firstJsonMap(settings['vnext']) ??
      _firstJsonMap(settings['servers']);
  return {
    'address': endpoint?['address'] ?? settings['address'] ?? settings['server'],
    'port': endpoint?['port'] ?? settings['port'],
    'users': endpoint?['users'] ?? settings['users'],
  };
}

String? _nodeEndpointKey(Map<String, dynamic> outbound) {
  final endpoint = _outboundEndpoint(outbound);
  final address = endpoint['address']?.toString().trim();
  final port = endpoint['port']?.toString().trim();
  if (address == null || address.isEmpty || port == null || port.isEmpty) {
    return null;
  }
  final user = _firstJsonMap(endpoint['users']);
  final settings = _jsonObjectMap(outbound['settings']) ?? const {};
  final identity = user?['id'] ?? user?['password'] ??
      settings['password'] ?? settings['id'] ?? '';
  final protocol = (outbound['protocol'] ?? '').toString().toLowerCase();
  return protocol + '|' + address.toLowerCase() + '|' + port + '|' + identity.toString();
}

String? _aeryxRegionFromRemarks(String remarks) {
  final name = remarks.toLowerCase();
  if (name.contains('автовыбор') || name.contains('auto')) return null;
  if (name.contains('израил') || name.contains('israel')) return 'IL';
  if (name.contains('польш') || name.contains('poland')) return 'PL';
  if (name.contains('росси') || name.contains('russia')) return 'RU';
  if (name.contains('europe') || name.contains('европ')) return 'EU';
  return null;
}

int _usableOutboundCount(Map profile) {
  final outbounds = profile['outbounds'];
  if (outbounds is! List) return 0;
  return outbounds.whereType<Map>().where((item) {
    final protocol = (item['protocol'] ?? '').toString().toLowerCase();
    return supportedOutboundProtocols.contains(protocol);
  }).length;
}


/// Upstream Xray names the second generation \`hysteria\`, with a \`hysteria\`
/// transport and \`hysteriaSettings\`; this fork uses \`hysteria2\`.
bool _isUpstreamHysteria2(Map<String, dynamic> node) {
  final settings = node['settings'];
  return node['protocol'] == 'hysteria' &&
      settings is Map &&
      '\${settings['version']}' == '2';
}

void _renameHysteria2(Map<String, dynamic> node) {
  node['protocol'] = 'hysteria2';
  final stream = node['streamSettings'];
  if (stream is! Map) return;
  final renamed = Map<String, dynamic>.from(stream);
  if (renamed['network'] == 'hysteria') {
    renamed['network'] = 'hysteria2';
  }
  if (renamed.containsKey('hysteriaSettings')) {
    renamed['hysteria2Settings'] = renamed.remove('hysteriaSettings');
  }
  node['streamSettings'] = renamed;
}

List<Map<String, dynamic>> _normaliseJsonOutbounds(
  List outbounds, {
  Map<String, String> regions = const {},
}) {
  final nodes = <Map<String, dynamic>>[];
  for (final item in outbounds.whereType<Map>()) {
    final node = Map<String, dynamic>.from(item);
    final protocol = (node['protocol'] ?? '').toString().toLowerCase();
    if (!supportedOutboundProtocols.contains(protocol)) continue;
    node['protocol'] = protocol;
    if (_isUpstreamHysteria2(node)) _renameHysteria2(node);

    final key = _nodeEndpointKey(node);
    final region = key == null ? null : regions[key];
    if (region != null) node['region'] = region;

    final tag = (node['tag'] ?? '').toString().trim();
    if (RegExp(r'^proxy-\d+$', caseSensitive: false).hasMatch(tag)) {
      final endpoint = _outboundEndpoint(node);
      final address = endpoint['address']?.toString().trim();
      final port = endpoint['port']?.toString().trim();
      if (address != null && address.isNotEmpty && port != null && port.isNotEmpty) {
        final formatted = address.contains(':') && !address.startsWith('[')
            ? '[' + address + ']'
            : address;
        node['tag'] = formatted + ':' + port;
      }
    }
    nodes.add(node);
  }
  return nodes;
}

List<Map<String, dynamic>> _fromProfileArray(List<Map> profiles) {
  Map? selected;
  for (final profile in profiles) {
    final remarks = (profile['remarks'] ?? '').toString().toLowerCase();
    if (remarks.contains('автовыбор') || remarks.contains('auto')) {
      selected = profile;
      break;
    }
  }

  if (selected == null && profiles.isNotEmpty) {
    var best = profiles.first;
    for (final profile in profiles.skip(1)) {
      if (_usableOutboundCount(profile) > _usableOutboundCount(best)) {
        best = profile;
      }
    }
    selected = best;
  }
  if (selected == null || selected['outbounds'] is! List) return const [];

  final regions = <String, String>{};
  for (final profile in profiles) {
    final region = _aeryxRegionFromRemarks((profile['remarks'] ?? '').toString());
    final outbounds = profile['outbounds'];
    if (region == null || outbounds is! List) continue;
    for (final item in outbounds.whereType<Map>()) {
      final key = _nodeEndpointKey(Map<String, dynamic>.from(item));
      if (key != null) regions[key] = region;
    }
  }
  return _normaliseJsonOutbounds(selected['outbounds'] as List, regions: regions);
}

List<Map<String, dynamic>> _fromJson(String text) {
  final Object? decoded;
  try {
    decoded = json.decode(text);
  } on FormatException {
    return const [];
  }

  if (decoded is List) {
    final profiles = decoded
        .whereType<Map>()
        .where((item) => item['outbounds'] is List)
        .toList();
    if (profiles.isNotEmpty) return _fromProfileArray(profiles);
  }

  final Object? outbounds = decoded is Map ? decoded['outbounds'] : decoded;
  if (outbounds is! List) return const [];
  return _normaliseJsonOutbounds(outbounds);
}
"""

ENDPOINT_BLOCK = r"""
// Native Xray VLESS/VMess endpoints are nested under settings.vnext.
Map<String, dynamic> _proxyEndpoint(Map<String, dynamic> outbound) =>
    _outboundEndpoint(outbound);

String _endpointLabel(Object address, Object port) {
  final host = address.toString();
  final formatted = host.contains(':') && !host.startsWith('[')
      ? '[' + host + ']'
      : host;
  return formatted + ':' + port.toString();
}

Proxy nodeToProxy(Map<String, dynamic> outbound) {
  final endpoint = _proxyEndpoint(outbound);
  final host = endpoint['address'];
  final port = endpoint['port'];
  final protocol = (outbound['protocol'] ?? '').toString();
  final String network;
  if (protocol == 'mieru') {
    final settings = _jsonObjectMap(outbound['settings']) ?? const {};
    network = (settings['transport'] ?? 'tcp').toString().toLowerCase();
  } else if (protocol == 'hysteria') {
    network = 'udp';
  } else {
    final stream = _jsonObjectMap(outbound['streamSettings']) ?? const {};
    final raw = (stream['network'] ?? 'tcp').toString();
    network = raw == 'raw' ? 'tcp' : raw;
  }
  return Proxy(
    name: (outbound['tag'] ?? '').toString(),
    type: protocol,
    network: network,
    address: host == null
        ? null
        : (port == null ? host.toString() : _endpointLabel(host, port)),
    region: _regionOf(outbound),
  );
}
"""

TEST_BLOCK = r"""
  group('AeryxVPN profile arrays', () {
    Map<String, dynamic> node(String tag, String host, String id) => {
      'tag': tag,
      'protocol': 'vless',
      'settings': {
        'vnext': [
          {
            'address': host,
            'port': 443,
            'users': [
              {'id': id, 'encryption': 'none'},
            ],
          },
        ],
      },
      'streamSettings': {
        'network': 'tcp',
        'security': 'reality',
        'realitySettings': {
          'serverName': host,
          'fingerprint': 'chrome',
          'publicKey': 'AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA',
          'shortId': '6ba85179e30d4fc2',
        },
      },
    };

    test('selects auto profile, ignores direct outbounds, and retains regions', () {
      final eu = node('proxy-1', 'eu.example.com', 'eu-id');
      final il = node('proxy-2', 'il.example.com', 'il-id');
      final pl = node('proxy-3', 'pl.example.com', 'pl-id');
      final source = json.encode([
        {
          'remarks': '🇪🇺 Автовыбор',
          'outbounds': [
            eu,
            il,
            pl,
            {'tag': 'direct', 'protocol': 'freedom'},
            {'tag': 'block', 'protocol': 'blackhole'},
          ],
        },
        {'remarks': '🇪🇺 Europe', 'outbounds': [eu]},
        {'remarks': '🇮🇱 Израиль', 'outbounds': [il]},
        {'remarks': '🇵🇱 Польша', 'outbounds': [pl]},
      ]);

      final nodes = parseSubscription(source);

      expect(nodes, hasLength(3));
      expect(nodes.map((item) => item['tag']), [
        'eu.example.com:443',
        'il.example.com:443',
        'pl.example.com:443',
      ]);
      expect(nodes.map((item) => item['region']), ['EU', 'IL', 'PL']);
      expect(nodeToProxy(nodes.first).address, 'eu.example.com:443');
      expect(nodeToProxy(nodes[1]).address, 'il.example.com:443');
    });

    test('uses the largest profile when the array has no auto entry', () {
      final small = node('proxy-1', 'one.example.com', 'one');
      final largeA = node('proxy-1', 'a.example.com', 'a');
      final largeB = node('proxy-2', 'b.example.com', 'b');
      final nodes = parseSubscription(json.encode([
        {'remarks': 'Small', 'outbounds': [small]},
        {'remarks': 'Large', 'outbounds': [largeA, largeB]},
      ]));

      expect(nodes, hasLength(2));
      expect(nodes.map((item) => item['tag']), [
        'a.example.com:443',
        'b.example.com:443',
      ]);
    });
  });

"""

def replace_between(source: str, start: str, end: str, replacement: str) -> str:
    first = source.find(start)
    if first < 0:
        raise RuntimeError(f"Could not find patch start: {start}")
    last = source.find(end, first)
    if last < 0:
        raise RuntimeError(f"Could not find patch end: {end}")
    return source[:first] + replacement.strip("\n") + "\n\n" + source[last:]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    root = parser.parse_args().root.resolve()

    subscription_path = root / "lib/common/subscription.dart"
    test_path = root / "test/common/subscription_test.dart"
    subscription = subscription_path.read_text(encoding="utf-8")
    tests = test_path.read_text(encoding="utf-8")

    if "AeryxVPN full-profile array support" not in subscription:
        subscription = replace_between(
            subscription,
            "List<Map<String, dynamic>> _fromJson(String text) {",
            "\nList<String> _linkLines(",
            PARSER_BLOCK,
        )

    if "Native Xray VLESS/VMess endpoints" not in subscription:
        subscription = replace_between(
            subscription,
            "Proxy nodeToProxy(Map<String, dynamic> outbound) {",
            "\nString? _regionOf(",
            ENDPOINT_BLOCK,
        )

    if "group('AeryxVPN profile arrays'" not in tests:
        anchor = "  group('tags', () {"
        position = tests.find(anchor)
        if position < 0:
            raise RuntimeError("Could not find test insertion point: tags group")
        tests = tests[:position] + TEST_BLOCK + tests[position:]

    subscription_path.write_text(subscription, encoding="utf-8")
    test_path.write_text(tests, encoding="utf-8")
    print("AeryxVPN Xray JSON support patch applied.")


if __name__ == "__main__":
    main()
