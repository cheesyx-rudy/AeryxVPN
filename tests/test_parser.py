import json
import unittest

from parser import parse_sources
from xray_grouping import (
    build_grouped_subscription,
    country_for_node,
    parse_share_uri,
    parse_source_content,
)


def vless(country: str, host: str, uid: str) -> str:
    return (
        f"vless://{uid}@{host}:443?encryption=none&security=reality"
        f"&sni={host}&fp=chrome&pbk=public-key&sid=1234"
        f"#{country}"
    )


class ParserTests(unittest.TestCase):
    def test_sources_group_multiple_urls_into_one_subscription(self):
        groups = parse_sources(
            "[alpha.example]\nhttps://one.example/sub\nhttps://two.example/sub\n"
            "[beta.example]\nhttps://three.example/sub\n"
        )
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(groups[0]["urls"]), 2)
        self.assertEqual(groups[0]["name"], "alpha.example")

    def test_single_json_is_returned_unchanged(self):
        raw = '[\n  {"remarks": "Original name", "outbounds": []}\n]\n'
        parsed = parse_source_content(raw, "https://example.test/sub")
        self.assertEqual(parsed["kind"], "json")
        self.assertEqual(parsed["raw"], raw)

    def test_single_vless_uri_becomes_a_country_grouped_subscription(self):
        uri_de = vless(
            "🇩🇪 Германия",
            "node.de",
            "00000000-0000-4000-8000-000000000001",
        )
        uri_us = vless(
            "🇺🇸 США",
            "node.us",
            "00000000-0000-4000-8000-000000000002",
        )
        parsed = parse_source_content(
            uri_de + "\n" + uri_us,
            "https://feeds.example/sub",
        )
        payload, unique_nodes, profile_count = build_grouped_subscription(
            "feeds.example",
            parsed["records"],
        )
        profiles = json.loads(payload)

        self.assertEqual(unique_nodes, 2)
        self.assertEqual(profile_count, 3)
        self.assertEqual(len(profiles), 3)
        self.assertEqual(profiles[0]["remarks"], "🇪🇺 Автовыбор | feeds.example")
        self.assertEqual(len([x for x in profiles[0]["outbounds"] if x["tag"].startswith("proxy-")]), 2)
        self.assertIn("🇩🇪 Германия | feeds.example", [x["remarks"] for x in profiles])
        self.assertIn("🇺🇸 США | feeds.example", [x["remarks"] for x in profiles])

    def test_duplicates_are_removed_inside_subscription(self):
        uri = vless(
            "🇩🇪 Германия",
            "node.de",
            "00000000-0000-4000-8000-000000000001",
        )
        parsed = parse_source_content(uri + "\n" + uri, "https://feeds.example/sub")
        _, unique_nodes, profile_count = build_grouped_subscription(
            "feeds.example",
            parsed["records"],
        )
        self.assertEqual(unique_nodes, 1)
        self.assertEqual(profile_count, 2)

    def test_invalid_vless_uri_is_skipped_without_dropping_valid_nodes(self):
        valid = vless(
            "🇸🇰 Словакия",
            "node.sk",
            "00000000-0000-4000-8000-000000000001",
        )
        parsed = parse_source_content(
            valid + "\n" + "vless://admin2.vspboost.ru",
            "https://admin2.vspboost.ru/s/example",
        )
        self.assertEqual(len(parsed["records"]), 1)
        self.assertEqual(parsed["skipped"], 1)

    def test_xray_json_records_use_existing_country_remarks(self):
        source = [{
            "remarks": "🇫🇮 Финляндия | upstream",
            "outbounds": [{
                "tag": "proxy-1",
                "protocol": "vless",
                "settings": {
                    "vnext": [{
                        "address": "fi.example",
                        "port": 443,
                        "users": [{"id": "00000000-0000-4000-8000-000000000001"}],
                    }]
                },
                "streamSettings": {"network": "tcp", "security": "tls"},
            }],
        }]
        parsed = parse_source_content(json.dumps(source), "https://example.test/sub")
        self.assertEqual(len(parsed["records"]), 1)
        self.assertEqual(country_for_node(*parsed["records"][0][1:]), "Финляндия")

    def test_country_falls_back_to_server_suffix(self):
        self.assertEqual(country_for_node("node", "gateway.de"), "Германия")
        self.assertEqual(country_for_node("node", "gateway.uk"), "Великобритания")

    def test_vless_reality_converts_to_xray_outbound(self):
        outbound, label, host = parse_share_uri(vless(
            "🇸🇰 Словакия",
            "node.sk",
            "00000000-0000-4000-8000-000000000001",
        ))
        self.assertEqual(outbound["protocol"], "vless")
        self.assertEqual(outbound["streamSettings"]["security"], "reality")
        self.assertEqual(outbound["streamSettings"]["realitySettings"]["publicKey"], "public-key")
        self.assertEqual(label, "🇸🇰 Словакия")
        self.assertEqual(host, "node.sk")


if __name__ == "__main__":
    unittest.main()
