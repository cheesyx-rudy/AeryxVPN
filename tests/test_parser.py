import json
import unittest

from parser import (
    combine_sources,
    parse_source_content,
    parse_sources,
    vless_uri_to_profile,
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
        self.assertEqual(combine_sources_for_test([parsed]), raw)

    def test_multiple_json_arrays_are_combined_without_mutating_profiles(self):
        first = parse_source_content('[{"remarks":"A","outbounds":[]}]', "https://a.test")
        second = parse_source_content('[{"remarks":"B","outbounds":[]}]', "https://b.test")
        result = json.loads(combine_sources_for_test([first, second]))
        self.assertEqual([item["remarks"] for item in result], ["A", "B"])

    def test_vless_reality_becomes_xray_profile(self):
        uri = (
            "vless://00000000-0000-4000-8000-000000000001@example.com:443"
            "?encryption=none&security=reality&sni=example.com&fp=chrome"
            "&pbk=public-key&sid=1234&type=ws&host=cdn.example.com"
            "&path=%2Fedge#Example"
        )
        profile = vless_uri_to_profile(uri)
        outbound = profile["outbounds"][0]
        self.assertEqual(profile["remarks"], "Example")
        self.assertEqual(outbound["protocol"], "vless")
        self.assertEqual(outbound["streamSettings"]["security"], "reality")
        self.assertEqual(outbound["streamSettings"]["wsSettings"]["path"], "/edge")
        self.assertEqual(outbound["streamSettings"]["realitySettings"]["publicKey"], "public-key")

    def test_invalid_vless_uri_is_reported_but_valid_nodes_are_kept(self):
        valid = (
            "vless://00000000-0000-4000-8000-000000000001@example.com:443"
            "?security=reality&sni=example.com&pbk=public-key#Good"
        )
        parsed = parse_source_content(
            valid + "\\n" + "vless://admin2.vspboost.ru",
            "https://admin2.vspboost.ru/s/example",
        )
        self.assertEqual(len(parsed["profiles"]), 1)
        self.assertEqual(parsed["skipped"], 1)
        combined = json.loads(combine_sources_for_test([parsed]))
        self.assertEqual(combined[0]["remarks"], "Good")


def combine_sources_for_test(parsed):
    return combine_sources(parsed)


if __name__ == "__main__":
    unittest.main()
