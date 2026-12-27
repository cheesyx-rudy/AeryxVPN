from __future__ import annotations

import base64
import copy
import json
import re
from collections import OrderedDict
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from babel import Locale


ROOT = Path(__file__).resolve().parent
TEMPLATE_FILE = ROOT / "mix-profile-template.json"

SCHEMES = ("vless", "vmess", "trojan", "ss", "hysteria2", "hy2", "socks", "socks5", "http", "https")
URI_RE = re.compile(r"(?i)(?:" + "|".join(SCHEMES) + r")://[^\s\"'<>]+")
FLAG_BASE = 0x1F1E6

RU = dict(Locale.parse("ru").territories)
EN = dict(Locale.parse("en").territories)
NAME_TO_CODE: dict[str, str] = {}

for code, name in RU.items():
    if len(code) == 2:
        NAME_TO_CODE[name.casefold()] = code
for code, name in EN.items():
    if len(code) == 2:
        NAME_TO_CODE[name.casefold()] = code

NAME_TO_CODE.update({
    "россия": "RU",
    "russia": "RU",
    "сша": "US",
    "usa": "US",
    "uk": "GB",
    "великобритания": "GB",
    "нидерланды": "NL",
    "голландия": "NL",
    "юар": "ZA",
    "оаэ": "AE",
    "чехия": "CZ",
    "южная корея": "KR",
    "европа": "EU",
})
DISPLAY = {
    "US": "США",
    "GB": "Великобритания",
    "ZA": "ЮАР",
    "AE": "ОАЭ",
    "KR": "Южная Корея",
}


def _display(code: str, fallback: str = "") -> str:
    if code == "EU":
        return "Европа"
    return DISPLAY.get(code, RU.get(code, fallback or code))


def _decode_b64(value: str) -> str:
    compact = "".join(value.strip().split()).replace("-", "+").replace("_", "/")
    raw = base64.b64decode(compact + "=" * (-len(compact) % 4), validate=True)
    return raw.decode("utf-8-sig")


def _text_layers(text: str) -> list[str]:
    layers = [text]
    current = text.strip()
    for _ in range(3):
        compact = "".join(current.split())
        if len(compact) < 24 or not re.fullmatch(r"[A-Za-z0-9_+/-]+={0,2}", compact):
            break
        try:
            decoded = _decode_b64(compact)
        except Exception:
            break
        if decoded.strip() == current:
            break
        layers.append(decoded)
        current = decoded.strip()
    return layers


def _clean_uri(value: str) -> str:
    return value.strip().strip("\"'<>[]{}(),;").rstrip(".,;\"'<>]")


def _flag_code(label: str) -> str | None:
    for match in re.finditer(r"[\U0001F1E6-\U0001F1FF]{2}", label):
        code = "".join(chr(ord(char) - FLAG_BASE + 65) for char in match.group(0))
        if code == "EU" or code in RU:
            return code
    return None


def country_for_node(label: str, host: str = "") -> str:
    label = unquote(label or "").strip()
    code = _flag_code(label)
    if code:
        return _display(code)

    lowered = label.casefold()
    for name in sorted(NAME_TO_CODE, key=len, reverse=True):
        if re.search(r"(?<![\w])" + re.escape(name) + r"(?![\w])", lowered):
            return _display(NAME_TO_CODE[name], name.title())

    try:
        suffix = (urlsplit("//" + host).hostname or host).rsplit(".", 1)[-1].lower()
        code = {"uk": "GB"}.get(suffix, suffix.upper())
        if len(code) == 2 and code in RU:
            return _display(code)
    except Exception:
        pass

    return "Неизвестная локация"


def flag_for_location(location: str) -> str:
    if location == "Европа":
        return "🇪🇺"
    if location == "Неизвестная локация":
        return "🏳️"

    code = None
    lowered = location.casefold().strip()
    for name, candidate in NAME_TO_CODE.items():
        if name == lowered:
            code = candidate
            break
    if not code:
        for candidate, russian_name in RU.items():
            if russian_name.casefold() == lowered:
                code = candidate
                break
    if not code or len(code) != 2 or code not in RU:
        return "🏳️"
    return "".join(chr(0x1F1E6 + ord(char) - 65) for char in code)


def _first(query: dict[str, list[str]], key: str, default: str = "") -> str:
    values = query.get(key, [])
    return str(values[0]) if values else default


def _parse_vmess(uri: str) -> tuple[dict, str, str]:
    parsed = urlsplit(uri)
    payload = json.loads(_decode_b64(unquote(parsed.netloc + parsed.path)))
    host = str(payload.get("add") or payload.get("address") or "")
    try:
        port = int(payload.get("port") or 0)
    except (TypeError, ValueError):
        port = 0
    uid = str(payload.get("id") or "")
    if not host or not (1 <= port <= 65535) or not uid:
        raise ValueError("VMess address, port, or UUID missing")

    network = str(payload.get("net") or "tcp").lower()
    stream: dict = {"network": network}
    if str(payload.get("tls") or "").lower() in {"tls", "true", "1"}:
        tls = {"serverName": str(payload.get("sni") or host)}
        if payload.get("fp"):
            tls["fingerprint"] = str(payload["fp"])
        stream.update({"security": "tls", "tlsSettings": tls})

    if network == "ws":
        ws = {"path": str(payload.get("path") or "/")}
        if payload.get("host"):
            ws["headers"] = {"Host": str(payload["host"])}
        stream["wsSettings"] = ws
    elif network == "grpc":
        stream["grpcSettings"] = {
            "serviceName": str(payload.get("path") or payload.get("serviceName") or "")
        }
    elif network in {"xhttp", "httpupgrade"}:
        key = "xhttpSettings" if network == "xhttp" else "httpupgradeSettings"
        opts = {"path": str(payload.get("path") or "/")}
        if payload.get("host"):
            opts["host"] = str(payload["host"])
        stream[key] = opts

    user = {
        "id": uid,
        "alterId": int(payload.get("aid") or 0),
        "security": str(payload.get("scy") or "auto"),
        "level": 8,
    }
    out = {
        "tag": "proxy",
        "protocol": "vmess",
        "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]},
        "streamSettings": stream,
    }
    return out, str(payload.get("ps") or unquote(parsed.fragment) or ""), host


def _parse_ss(uri: str) -> tuple[dict, str, str]:
    parsed = urlsplit(uri)
    host, port = parsed.hostname, parsed.port
    method = password = ""

    if parsed.username is not None and parsed.password is not None:
        method, password = unquote(parsed.username), unquote(parsed.password)
    else:
        token = (parsed.netloc or parsed.path).split("@", 1)[0]
        decoded = _decode_b64(unquote(token))
        if "@" in decoded:
            credentials, server = decoded.rsplit("@", 1)
            method, password = credentials.split(":", 1)
            endpoint = urlsplit("//" + server)
            host, port = endpoint.hostname, endpoint.port
        elif ":" in decoded:
            method, password = decoded.split(":", 1)

    if not host or not port or not method or not password:
        raise ValueError("Shadowsocks fields missing")

    out = {
        "tag": "proxy",
        "protocol": "shadowsocks",
        "settings": {
            "servers": [{
                "address": host,
                "port": int(port),
                "method": method,
                "password": password,
            }]
        },
    }
    return out, unquote(parsed.fragment), host


def parse_share_uri(uri: str) -> tuple[dict, str, str]:
    parsed = urlsplit(uri)
    scheme = parsed.scheme.lower()

    if scheme == "vmess":
        return _parse_vmess(uri)
    if scheme == "ss":
        return _parse_ss(uri)

    query = parse_qs(parsed.query, keep_blank_values=True)
    host = parsed.hostname or ""
    try:
        port = parsed.port or 0
    except ValueError as exc:
        raise ValueError("invalid server port") from exc
    if not host or not (1 <= port <= 65535):
        raise ValueError("host or port missing")

    label = unquote(parsed.fragment or "")
    network = _first(query, "type", _first(query, "network", "tcp")).lower()
    network = {
        "http-upgrade": "httpupgrade",
        "h2": "http",
        "splithttp": "xhttp",
    }.get(network, network)
    if network not in {"tcp", "ws", "grpc", "httpupgrade", "xhttp", "http", "kcp"}:
        raise ValueError("unsupported transport: " + network)

    security = _first(query, "security", "none").lower()
    stream: dict = {"network": network}

    if security == "reality":
        reality = {
            "serverName": _first(query, "sni", host),
            "fingerprint": _first(query, "fp", "chrome"),
            "publicKey": _first(query, "pbk"),
            "shortId": _first(query, "sid"),
        }
        if _first(query, "spx"):
            reality["spiderX"] = _first(query, "spx")
        stream.update({"security": "reality", "realitySettings": reality})
    elif security == "tls" or scheme in {"trojan", "hysteria2", "hy2", "https"}:
        tls = {"serverName": _first(query, "sni", host)}
        if _first(query, "fp"):
            tls["fingerprint"] = _first(query, "fp")
        if _first(query, "alpn"):
            tls["alpn"] = [part.strip() for part in _first(query, "alpn").split(",") if part.strip()]
        stream.update({"security": "tls", "tlsSettings": tls})
    elif security not in {"", "none"}:
        raise ValueError("unsupported security: " + security)

    if network == "ws":
        ws = {"path": _first(query, "path", "/")}
        if _first(query, "host"):
            ws["headers"] = {"Host": _first(query, "host")}
        stream["wsSettings"] = ws
    elif network == "grpc":
        stream["grpcSettings"] = {
            "serviceName": _first(query, "serviceName", _first(query, "path"))
        }
        if _first(query, "authority"):
            stream["grpcSettings"]["authority"] = _first(query, "authority")
    elif network in {"xhttp", "httpupgrade"}:
        key = "xhttpSettings" if network == "xhttp" else "httpupgradeSettings"
        opts = {"path": _first(query, "path", "/")}
        if _first(query, "mode") and network == "xhttp":
            opts["mode"] = _first(query, "mode")
        if _first(query, "host"):
            opts["host"] = _first(query, "host")
        if network == "xhttp" and _first(query, "extra"):
            try:
                extra = json.loads(_first(query, "extra"))
            except Exception:
                extra = None
            if isinstance(extra, dict):
                opts["extra"] = extra
        stream[key] = opts
    elif network == "http":
        opts = {"path": _first(query, "path", "/")}
        if _first(query, "host"):
            opts["host"] = [_first(query, "host")]
        stream["httpSettings"] = opts

    if security in {"", "none"} and scheme not in {"trojan", "hysteria2", "hy2", "https"}:
        stream.pop("security", None)

    if scheme == "vless":
        user = {
            "id": unquote(parsed.username or ""),
            "encryption": _first(query, "encryption", "none"),
            "level": 8,
        }
        if _first(query, "flow"):
            user["flow"] = _first(query, "flow")
        if not user["id"]:
            raise ValueError("VLESS UUID missing")
        out = {
            "tag": "proxy",
            "protocol": "vless",
            "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]},
            "streamSettings": stream,
        }
    elif scheme == "trojan":
        password = unquote(parsed.username or "")
        if not password:
            raise ValueError("Trojan password missing")
        out = {
            "tag": "proxy",
            "protocol": "trojan",
            "settings": {"servers": [{"address": host, "port": port, "password": password}]},
            "streamSettings": stream,
        }
    elif scheme in {"hysteria2", "hy2"}:
        password = unquote(parsed.username or parsed.password or "")
        stream = {
            "network": "hysteria",
            "security": "tls",
            "method": "hysteria",
            "tlsSettings": stream.get("tlsSettings", {"serverName": host}),
            "hysteriaSettings": {"version": 2, "auth": password},
        }
        obfs = _first(query, "obfs")
        obfs_password = _first(query, "obfs-password", _first(query, "obfs_password"))
        if obfs == "salamander" and obfs_password:
            stream["finalmask"] = {
                "udp": [{"type": "salamander", "settings": {"password": obfs_password}}]
            }
        out = {
            "tag": "proxy",
            "protocol": "hysteria",
            "settings": {"version": 2, "address": host, "port": port},
            "streamSettings": stream,
        }
    elif scheme in {"socks", "socks5", "http", "https"}:
        protocol = "socks" if scheme in {"socks", "socks5"} else "http"
        server = {"address": host, "port": port}
        if parsed.username is not None:
            server["users"] = [{
                "user": unquote(parsed.username),
                "pass": unquote(parsed.password or ""),
            }]
        out = {"tag": "proxy", "protocol": protocol, "settings": {"servers": [server]}}
        if scheme == "https":
            out["streamSettings"] = stream
    else:
        raise ValueError("unsupported scheme: " + scheme)

    return out, label, host


def _xray_record(out: dict, label: str = "") -> tuple[dict, str, str] | None:
    protocol = str(out.get("protocol") or "").lower()
    if protocol not in {"vless", "vmess", "trojan", "shadowsocks", "socks", "http", "hysteria"}:
        return None

    copied = copy.deepcopy(out)
    copied["tag"] = "proxy"
    settings = copied.get("settings") or {}
    entries = settings.get("vnext") or settings.get("servers") or []
    host = str((entries[0] if entries else {}).get("address") or settings.get("address") or "")
    return (copied, label or str(out.get("tag") or ""), host) if host else None


def _records_from_object(obj: object, inherited_label: str = "") -> list[tuple[dict, str, str]]:
    result: list[tuple[dict, str, str]] = []

    if isinstance(obj, list):
        ordered = sorted(
            obj,
            key=lambda item: (
                1 if isinstance(item, dict) and "автовыбор" in str(item.get("remarks", "")).casefold() else 0
            ),
        )
        for item in ordered:
            result.extend(_records_from_object(item, inherited_label))

    elif isinstance(obj, dict):
        label = str(
            obj.get("remarks")
            or obj.get("name")
            or obj.get("profile-title")
            or inherited_label
        )

        outbounds = obj.get("outbounds", [])
        if isinstance(outbounds, list):
            for outbound in outbounds:
                if isinstance(outbound, dict):
                    record = _xray_record(outbound, label)
                    if record:
                        result.append(record)

        proxies = obj.get("proxies", [])
        if isinstance(proxies, list):
            for proxy in proxies:
                if not isinstance(proxy, dict):
                    continue
                converted = _mihomo_record(proxy)
                if converted:
                    result.append(converted)

        for key, value in obj.items():
            if key not in {"outbounds", "proxies"} and isinstance(value, (dict, list)):
                result.extend(_records_from_object(value, label))

    return result


def _mihomo_record(proxy: dict) -> tuple[dict, str, str] | None:
    kind = str(proxy.get("type") or "").lower()
    host = str(proxy.get("server") or "")
    name = str(proxy.get("name") or "")
    try:
        port = int(proxy.get("port") or 0)
    except (TypeError, ValueError):
        return None
    if not host or not (1 <= port <= 65535):
        return None

    network = str(proxy.get("network") or "tcp").lower()
    stream: dict = {"network": network}
    if proxy.get("tls") or kind in {"trojan", "hysteria2", "hy2"}:
        tls = {"serverName": str(proxy.get("servername") or proxy.get("sni") or host)}
        if proxy.get("client-fingerprint"):
            tls["fingerprint"] = str(proxy["client-fingerprint"])
        stream.update({"security": "tls", "tlsSettings": tls})

    if network == "ws":
        ws = proxy.get("ws-opts") or {}
        stream["wsSettings"] = {"path": str(ws.get("path") or "/"), "headers": ws.get("headers") or {}}
    elif network == "grpc":
        grpc = proxy.get("grpc-opts") or {}
        stream["grpcSettings"] = {
            "serviceName": str(grpc.get("grpc-service-name") or grpc.get("service-name") or "")
        }
    elif network in {"httpupgrade", "xhttp"}:
        key = "httpupgradeSettings" if network == "httpupgrade" else "xhttpSettings"
        opts = proxy.get("http-upgrade-opts" if network == "httpupgrade" else "xhttp-opts") or {}
        stream[key] = {
            "path": str(opts.get("path") or "/"),
            **({"host": opts.get("host")} if opts.get("host") else {}),
        }
        if network == "xhttp":
            if opts.get("mode"):
                stream[key]["mode"] = str(opts["mode"])
            extra = opts.get("extra") if isinstance(opts.get("extra"), dict) else {}
            extra = dict(extra)
            for source_key, target_key in (
                ("x-padding-bytes", "xPaddingBytes"),
                ("reuse-settings", "xmux"),
                ("no-sse-header", "noSSEHeader"),
            ):
                if source_key in opts and target_key not in extra:
                    extra[target_key] = opts[source_key]
            if extra:
                stream[key]["extra"] = extra

    if kind == "vless":
        user = {"id": str(proxy.get("uuid") or ""), "encryption": "none", "level": 8}
        if proxy.get("flow"):
            user["flow"] = str(proxy["flow"])
        out = {
            "tag": "proxy",
            "protocol": "vless",
            "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]},
            "streamSettings": stream,
        }
        if proxy.get("reality-opts"):
            reality = proxy["reality-opts"]
            stream.update({
                "security": "reality",
                "realitySettings": {
                    "serverName": str(proxy.get("servername") or host),
                    "fingerprint": str(proxy.get("client-fingerprint") or "chrome"),
                    "publicKey": str(reality.get("public-key") or ""),
                    "shortId": str(reality.get("short-id") or ""),
                },
            })
    elif kind == "vmess":
        user = {
            "id": str(proxy.get("uuid") or ""),
            "alterId": int(proxy.get("alterId") or 0),
            "security": str(proxy.get("cipher") or "auto"),
            "level": 8,
        }
        out = {
            "tag": "proxy",
            "protocol": "vmess",
            "settings": {"vnext": [{"address": host, "port": port, "users": [user]}]},
            "streamSettings": stream,
        }
    elif kind == "trojan":
        out = {
            "tag": "proxy",
            "protocol": "trojan",
            "settings": {
                "servers": [{
                    "address": host,
                    "port": port,
                    "password": str(proxy.get("password") or ""),
                }]
            },
            "streamSettings": stream,
        }
    elif kind == "ss":
        out = {
            "tag": "proxy",
            "protocol": "shadowsocks",
            "settings": {
                "servers": [{
                    "address": host,
                    "port": port,
                    "method": str(proxy.get("cipher") or ""),
                    "password": str(proxy.get("password") or ""),
                }]
            },
        }
    elif kind in {"socks5", "http"}:
        server = {"address": host, "port": port}
        if proxy.get("username"):
            server["users"] = [{
                "user": str(proxy["username"]),
                "pass": str(proxy.get("password") or ""),
            }]
        out = {
            "tag": "proxy",
            "protocol": "socks" if kind == "socks5" else "http",
            "settings": {"servers": [server]},
        }
    elif kind in {"hysteria2", "hy2"}:
        stream.update({
            "network": "hysteria",
            "security": "tls",
            "method": "hysteria",
            "hysteriaSettings": {"version": 2, "auth": str(proxy.get("password") or "")},
        })
        out = {
            "tag": "proxy",
            "protocol": "hysteria",
            "settings": {"version": 2, "address": host, "port": port},
            "streamSettings": stream,
        }
    else:
        return None

    return out, name, host


def _extract_records(text: str) -> tuple[list[tuple[dict, str, str]], int]:
    result: list[tuple[dict, str, str]] = []
    skipped = 0
    seen_layers: set[str] = set()

    for layer in _text_layers(text):
        if layer in seen_layers:
            continue
        seen_layers.add(layer)

        for match in URI_RE.finditer(layer):
            uri = _clean_uri(match.group(0))
            try:
                result.append(parse_share_uri(uri))
            except Exception:
                skipped += 1

        try:
            result.extend(_records_from_object(json.loads(layer)))
        except Exception:
            pass

    return result, skipped


def parse_source_content(content: str, source_url: str) -> dict[str, object]:
    text = content.lstrip("\ufeff")
    layers = _text_layers(text)

    for candidate in layers:
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue

        if isinstance(value, dict):
            profiles = [value]
        elif isinstance(value, list) and all(isinstance(item, dict) for item in value):
            profiles = value
        else:
            raise ValueError("JSON должен быть объектом Xray или массивом объектов Xray.")

        if not profiles:
            raise ValueError("JSON-массив профилей пуст.")
        return {
            "kind": "json",
            "raw": candidate,
            "profiles": profiles,
            "records": _records_from_object(value),
            "skipped": 0,
        }

    records, skipped = _extract_records(text)
    if not records:
        host = urlsplit(source_url).hostname or "unknown-host"
        raise ValueError(f"{host}: ответ не содержит поддерживаемых URI или Xray JSON outbound.")

    return {
        "kind": "uri",
        "records": records,
        "profiles": [],
        "skipped": skipped,
    }


def _group_records(records: list[tuple[dict, str, str]]) -> OrderedDict[str, list[dict]]:
    groups: OrderedDict[str, list[dict]] = OrderedDict()
    seen: set[str] = set()

    for outbound, label, host in records:
        fingerprint = json.dumps(outbound, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        groups.setdefault(country_for_node(label, host), []).append(outbound)

    return groups


def _profile(template: dict, title: str, outbounds: list[dict]) -> dict:
    profile = copy.deepcopy(template)
    profile["remarks"] = title

    items = []
    for index, original in enumerate(outbounds, 1):
        outbound = copy.deepcopy(original)
        outbound["tag"] = f"proxy-{index}"

        if outbound.get("protocol") in {"vless", "vmess"}:
            for server in (outbound.get("settings") or {}).get("vnext", []):
                for user in server.get("users", []):
                    if isinstance(user, dict):
                        user.setdefault("level", 8)

        if isinstance(outbound.get("streamSettings"), dict):
            sockopt = {
                "domainStrategy": "UseIPv4",
                "tcpKeepAliveIdle": 60,
                "tcpKeepAliveInterval": 15,
                "tcpNoDelay": True,
            }
            sockopt.update(outbound["streamSettings"].get("sockopt") or {})
            outbound["streamSettings"]["sockopt"] = sockopt

        items.append(outbound)

    base = [
        item for item in profile.get("outbounds", [])
        if not str(item.get("tag", "")).startswith("proxy")
    ]
    profile["outbounds"] = items + base
    profile.setdefault("burstObservatory", {})["subjectSelector"] = ["proxy"]

    balancers = profile.setdefault("routing", {}).setdefault("balancers", [])
    if not balancers:
        balancers.append({
            "tag": "balancer",
            "selector": ["proxy"],
            "strategy": {"type": "leastPing"},
        })
    else:
        balancers[0]["tag"] = "balancer"
        balancers[0]["selector"] = ["proxy"]
        balancers[0]["strategy"] = {"type": "leastPing"}

    return profile


def build_grouped_subscription(
    subscription_name: str,
    records: list[tuple[dict, str, str]],
) -> tuple[str, int, int]:
    groups = _group_records(records)
    unique_count = sum(len(nodes) for nodes in groups.values())
    if not unique_count:
        raise ValueError("Не найдено ни одного поддерживаемого Xray outbound.")

    template = json.loads(TEMPLATE_FILE.read_text(encoding="utf-8-sig"))
    if not isinstance(template, dict):
        raise ValueError("Шаблон профиля должен быть JSON-объектом.")

    all_nodes = [node for nodes in groups.values() for node in nodes]
    profiles = [
        _profile(template, f"🇪🇺 Автовыбор | {subscription_name}", all_nodes)
    ]

    for location in sorted(groups, key=lambda value: (value == "Неизвестная локация", value.casefold())):
        flag = flag_for_location(location)
        profiles.append(
            _profile(template, f"{flag} {location} | {subscription_name}", groups[location])
        )

    payload = json.dumps(profiles, ensure_ascii=False, indent=2) + "\n"
    return payload, unique_count, len(profiles)
