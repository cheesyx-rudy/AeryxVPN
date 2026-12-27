from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import requests


ROOT = Path(__file__).resolve().parent
SOURCES_FILE = ROOT / "sources.txt"
OUTPUT_DIR = ROOT / "subscriptions"
MAX_SOURCE_BYTES = 20 * 1024 * 1024
RETRIES = 2
TIMEOUT = (8, 25)

DEFAULT_UA = "Happ/4.4.1/ios CFNetwork/3860.300.31 Darwin/24.3.0"


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = re.sub(r"[-_.]{2,}", "-", value)
    value = value.strip("-._")
    if not value:
        raise ValueError("Имя группы не может быть пустым.")
    return value[:80]


def parse_sources(text: str) -> list[dict[str, object]]:
    groups: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    used_names: set[str] = set()

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue

        if line.startswith("[") and line.endswith("]"):
            name = slugify(line[1:-1])
            if name in used_names:
                raise ValueError(f"Повторяется имя группы [{name}] (строка {line_number}).")
            used_names.add(name)
            current = {"name": name, "urls": []}
            groups.append(current)
            continue

        if current is None:
            raise ValueError(
                f"URL вне секции в строке {line_number}. "
                "Сначала укажи имя подписки в формате [имя]."
            )

        if not line.lower().startswith("https://"):
            raise ValueError(f"Разрешены только HTTPS-источники (строка {line_number}).")

        parsed = urlsplit(line)
        if not parsed.hostname:
            raise ValueError(f"Некорректный URL в строке {line_number}.")

        urls = current["urls"]
        assert isinstance(urls, list)
        urls.append(line)

    if not groups:
        raise ValueError("В sources.txt не найдено ни одной группы источников.")

    for group in groups:
        if not group["urls"]:
            raise ValueError(f"В группе [{group['name']}] нет URL.")

    return groups


def default_hwid() -> str:
    configured = os.environ.get("HAPP_HWID", "").strip()
    if configured and re.fullmatch(r"[A-Za-z0-9=-]{10,64}", configured):
        return configured

    repository = os.environ.get("GITHUB_REPOSITORY", "").strip() or "AeryxVPN"
    digest = hashlib.sha256(f"{repository}-vpn-parser".encode("utf-8")).hexdigest().upper()
    return (
        f"{digest[0:8]}-{digest[8:12]}-4{digest[13:16]}-"
        f"8{digest[17:20]}-{digest[20:32]}"
    )


def request_headers() -> dict[str, str]:
    device_os = os.environ.get("HAPP_DEVICE_OS", "").strip() or "iOS"
    os_version = os.environ.get("HAPP_OS_VERSION", "").strip() or "18.3"
    device_model = os.environ.get("HAPP_DEVICE_MODEL", "").strip() or "iPhone 16 Pro Max"
    user_agent = os.environ.get("HAPP_USER_AGENT", "").strip() or DEFAULT_UA

    # Same Happ request identity and header names as AeryxVPNJSON's fetcher.
    return {
        "User-Agent": user_agent,
        "X-HWID": default_hwid(),
        "X-Device-OS": device_os,
        "X-Ver-OS": os_version,
        "X-Device-Model": device_model,
        "Accept": "*/*",
    }


def safe_source_label(url: str) -> str:
    return urlsplit(url).hostname or "unknown-host"


def fetch_source(session: requests.Session, url: str) -> str:
    headers = request_headers()
    last_error = "unknown error"

    for attempt in range(RETRIES + 1):
        try:
            response = session.get(
                url,
                headers=headers,
                timeout=TIMEOUT,
                allow_redirects=True,
            )
            if response.status_code in {429, 500, 502, 503, 504} and attempt < RETRIES:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = min(5.0, max(0.25, float(retry_after)))
                except ValueError:
                    delay = 0.5 * (2 ** attempt)
                time.sleep(delay)
                continue

            response.raise_for_status()
            raw = response.content
            if len(raw) > MAX_SOURCE_BYTES:
                raise ValueError(f"источник превысил лимит {MAX_SOURCE_BYTES} байт")
            return raw.decode("utf-8-sig", errors="strict")

        except (requests.RequestException, UnicodeDecodeError, ValueError) as exc:
            last_error = type(exc).__name__
            if attempt < RETRIES:
                time.sleep(0.5 * (2 ** attempt))

    raise RuntimeError(f"не удалось загрузить источник: {last_error}")


def maybe_decode_base64(text: str) -> str:
    compact = "".join(text.split())
    if not compact or len(compact) < 24:
        return text
    if not re.fullmatch(r"[A-Za-z0-9_+/=-]+", compact):
        return text

    try:
        padded = compact + "=" * (-len(compact) % 4)
        decoded = base64.b64decode(padded, altchars=b"-_", validate=True)
        candidate = decoded.decode("utf-8-sig")
    except (ValueError, UnicodeDecodeError):
        return text

    if candidate.lstrip().startswith(("[", "{")) or "://" in candidate:
        return candidate
    return text


def query_value(query: dict[str, list[str]], name: str, default: str = "") -> str:
    values = query.get(name, [])
    return str(values[0]) if values else default


def vless_uri_to_profile(uri: str) -> dict[str, object]:
    parsed = urlsplit(uri)
    if parsed.scheme.lower() != "vless":
        raise ValueError(f"неподдерживаемая URI-схема: {parsed.scheme or 'unknown'}")

    query = parse_qs(parsed.query, keep_blank_values=True)
    host = parsed.hostname or query_value(query, "address", query_value(query, "server"))
    user_id = unquote(parsed.username or query_value(query, "uuid", query_value(query, "id")))

    try:
        port = parsed.port
    except ValueError:
        port = None
    if not port:
        raw_port = query_value(query, "port", query_value(query, "server_port"))
        try:
            port = int(raw_port) if raw_port else None
        except ValueError:
            port = None

    missing = []
    if not user_id:
        missing.append("UUID")
    if not host:
        missing.append("host")
    if not port or not 1 <= port <= 65535:
        missing.append("port")
    if missing:
        query_keys = ",".join(sorted(query.keys())) or "none"
        raise ValueError(
            "VLESS URI: отсутствуют или некорректны "
            + ", ".join(missing)
            + f" (userinfo={'yes' if parsed.username else 'no'}, "
            + f"hostname={'yes' if parsed.hostname else 'no'}, "
            + f"explicit_port={'yes' if parsed.port else 'no'}, "
            + f"query_keys={query_keys})."
        )

    security = query_value(query, "security", "none").lower()
    network = query_value(query, "type", "tcp").lower()
    name = unquote(parsed.fragment).strip() or host

    settings: dict[str, object] = {
        "address": host,
        "port": port,
        "id": user_id,
        "encryption": query_value(query, "encryption", "none") or "none",
    }
    flow = query_value(query, "flow")
    if flow:
        settings["flow"] = flow

    stream: dict[str, object] = {"network": network or "tcp"}

    if security == "reality":
        public_key = query_value(query, "pbk", query_value(query, "publicKey"))
        if not public_key:
            raise ValueError("В VLESS REALITY URI отсутствует pbk.")
        reality: dict[str, object] = {
            "serverName": query_value(query, "sni", host),
            "fingerprint": query_value(query, "fp", "chrome"),
            "publicKey": public_key,
            "shortId": query_value(query, "sid", query_value(query, "shortId")),
        }
        spider_x = query_value(query, "spx")
        if spider_x:
            reality["spiderX"] = spider_x
        stream["security"] = "reality"
        stream["realitySettings"] = reality
    elif security == "tls":
        tls: dict[str, object] = {"serverName": query_value(query, "sni", host)}
        fingerprint = query_value(query, "fp")
        if fingerprint:
            tls["fingerprint"] = fingerprint
        alpn = query_value(query, "alpn")
        if alpn:
            tls["alpn"] = [part for part in alpn.split(",") if part]
        stream["security"] = "tls"
        stream["tlsSettings"] = tls
    elif security in {"", "none"}:
        pass
    else:
        raise ValueError(f"неподдерживаемый тип security: {security}")

    if network == "ws":
        ws: dict[str, object] = {"path": query_value(query, "path", "/")}
        host_header = query_value(query, "host")
        if host_header:
            ws["host"] = host_header
        stream["wsSettings"] = ws
    elif network == "grpc":
        grpc: dict[str, object] = {
            "serviceName": query_value(query, "serviceName", query_value(query, "path"))
        }
        authority = query_value(query, "authority")
        if authority:
            grpc["authority"] = authority
        mode = query_value(query, "mode").lower()
        if mode:
            grpc["multiMode"] = mode in {"multi", "multi-mode", "true", "1"}
        stream["grpcSettings"] = grpc
    elif network == "httpupgrade":
        upgrade: dict[str, object] = {"path": query_value(query, "path", "/")}
        host_header = query_value(query, "host")
        if host_header:
            upgrade["host"] = host_header
        stream["httpupgradeSettings"] = upgrade
    elif network in {"xhttp", "splithttp"}:
        xhttp: dict[str, object] = {"path": query_value(query, "path", "/")}
        mode = query_value(query, "mode")
        host_header = query_value(query, "host")
        if mode:
            xhttp["mode"] = mode
        if host_header:
            xhttp["host"] = host_header
        extra = query_value(query, "extra")
        if extra:
            try:
                parsed_extra = json.loads(extra)
            except json.JSONDecodeError as exc:
                raise ValueError("Некорректный JSON в параметре extra.") from exc
            if not isinstance(parsed_extra, dict):
                raise ValueError("Параметр extra должен быть JSON-объектом.")
            xhttp["extra"] = parsed_extra
        stream["xhttpSettings"] = xhttp
    elif network not in {"", "tcp"}:
        raise ValueError(f"неподдерживаемый транспорт VLESS: {network}")

    proxy = {
        "protocol": "vless",
        "settings": settings,
        "streamSettings": stream,
        "tag": "proxy",
    }

    return {
        "remarks": name,
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "listen": "127.0.0.1",
                "port": 10808,
                "protocol": "socks",
                "settings": {"auth": "noauth", "udp": True},
                "tag": "socks",
            },
            {
                "listen": "127.0.0.1",
                "port": 10809,
                "protocol": "http",
                "settings": {},
                "tag": "http",
            },
        ],
        "outbounds": [
            proxy,
            {"protocol": "freedom", "settings": {}, "tag": "direct"},
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {"type": "field", "network": "tcp,udp", "outboundTag": "proxy"}
            ],
        },
    }


def parse_source_content(content: str, source_url: str) -> dict[str, object]:
    original = content.lstrip("\ufeff")
    candidates = [original]
    decoded = maybe_decode_base64(original)
    if decoded != original:
        candidates.append(decoded)

    for candidate in candidates:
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
        return {"kind": "json", "raw": candidate, "profiles": profiles}

    text = candidates[-1]
    matches: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        if "://" not in stripped:
            continue
        for token in stripped.split():
            if token.lower().startswith("vless://"):
                matches.append(token.rstrip(",;"))

    if not matches:
        host = safe_source_label(source_url)
        raise ValueError(f"{host}: ответ не является Xray JSON и не содержит VLESS URI.")

    profiles: list[dict[str, object]] = []
    skipped = 0
    for uri in matches:
        try:
            profiles.append(vless_uri_to_profile(uri))
        except (ValueError, TypeError):
            # A URI without the UUID/server/port required by Xray is not a usable
            # proxy profile. Keep valid entries from the same feed; never invent
            # credentials or endpoint values to make a malformed link look valid.
            skipped += 1

    return {
        "kind": "uri",
        "profiles": profiles,
        "skipped": skipped,
    }


def combine_sources(parsed_sources: list[dict[str, object]]) -> str:
    if len(parsed_sources) == 1 and parsed_sources[0]["kind"] == "json":
        # A single JSON subscription is passed through without changing names,
        # key order, whitespace, profile fields or the original array structure.
        return str(parsed_sources[0]["raw"])

    profiles: list[dict[str, object]] = []
    for source in parsed_sources:
        source_profiles = source["profiles"]
        assert isinstance(source_profiles, list)
        profiles.extend(source_profiles)

    if not profiles:
        raise ValueError("После объединения не осталось ни одного профиля.")
    return json.dumps(profiles, ensure_ascii=False, indent=2) + "\n"


def update_group(
    session: requests.Session,
    group: dict[str, object],
) -> tuple[Path, int]:
    name = str(group["name"])
    urls = group["urls"]
    assert isinstance(urls, list)

    parsed_sources: list[dict[str, object]] = []
    for url in urls:
        label = safe_source_label(str(url))
        print(f"[{name}] Загрузка: {label}")
        content = fetch_source(session, str(url))
        parsed = parse_source_content(content, str(url))
        parsed_sources.append(parsed)
        count = len(parsed["profiles"])
        skipped = int(parsed.get("skipped", 0))
        suffix = f" · пропущено некорректных URI: {skipped}" if skipped else ""
        print(f"[{name}] {label}: {count} профилей ({parsed['kind']}){suffix}")

    output = combine_sources(parsed_sources)
    path = OUTPUT_DIR / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(output, encoding="utf-8")
    temporary.replace(path)
    profile_count = sum(len(source["profiles"]) for source in parsed_sources)
    return path, profile_count


def main() -> int:
    if not SOURCES_FILE.is_file():
        print("Ошибка: sources.txt не найден.", file=sys.stderr)
        return 2

    try:
        groups = parse_sources(SOURCES_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Ошибка sources.txt: {exc}", file=sys.stderr)
        return 2

    failed = 0
    session = requests.Session()
    session.trust_env = False

    for group in groups:
        name = str(group["name"])
        try:
            path, count = update_group(session, group)
            print(f"[{name}] Готово: {path.relative_to(ROOT)} · {count} профилей")
        except Exception as exc:
            failed += 1
            print(f"::error::[{name}] {type(exc).__name__}: {exc}", file=sys.stderr)
            print(f"[{name}] Прежний JSON не изменён.", file=sys.stderr)

    if failed:
        print(f"Завершено с ошибками: не обновлено групп — {failed}.", file=sys.stderr)
        return 1

    print(f"Успешно обновлено подписок: {len(groups)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
