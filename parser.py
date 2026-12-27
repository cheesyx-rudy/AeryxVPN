from __future__ import annotations

import hashlib
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from xray_grouping import build_grouped_subscription, parse_source_content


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
        if not urlsplit(line).hostname:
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
    # Keep the same six Happ headers and defaults as AeryxVPNJSON's fetcher.
    return {
        "User-Agent": os.environ.get("HAPP_USER_AGENT", "").strip() or DEFAULT_UA,
        "X-HWID": default_hwid(),
        "X-Device-OS": os.environ.get("HAPP_DEVICE_OS", "").strip() or "iOS",
        "X-Ver-OS": os.environ.get("HAPP_OS_VERSION", "").strip() or "18.3",
        "X-Device-Model": os.environ.get("HAPP_DEVICE_MODEL", "").strip() or "iPhone 16 Pro Max",
        "Accept": "*/*",
    }


def safe_source_label(url: str) -> str:
    return urlsplit(url).hostname or "unknown-host"


def fetch_source(session: requests.Session, url: str) -> str:
    last_error = "unknown error"
    for attempt in range(RETRIES + 1):
        try:
            response = session.get(
                url,
                headers=request_headers(),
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


def update_group(
    session: requests.Session,
    group: dict[str, object],
) -> tuple[Path, int, int]:
    name = str(group["name"])
    urls = group["urls"]
    assert isinstance(urls, list)

    parsed_sources: list[dict[str, object]] = []
    for url in urls:
        label = safe_source_label(str(url))
        print(f"[{name}] Загрузка: {label}")
        parsed = parse_source_content(fetch_source(session, str(url)), str(url))
        parsed_sources.append(parsed)
        count = len(parsed["records"])
        skipped = int(parsed.get("skipped", 0))
        suffix = f" · пропущено повреждённых записей: {skipped}" if skipped else ""
        print(f"[{name}] {label}: {count} узлов ({parsed['kind']}){suffix}")

    # Preserve a single JSON source byte-for-byte, including profile titles.
    if len(parsed_sources) == 1 and parsed_sources[0]["kind"] == "json":
        output = str(parsed_sources[0]["raw"])
        node_count = len(parsed_sources[0]["records"])
        profile_count = len(parsed_sources[0]["profiles"])
    else:
        all_records = [
            record
            for source in parsed_sources
            for record in source["records"]
        ]
        output, node_count, profile_count = build_grouped_subscription(name, all_records)

    path = OUTPUT_DIR / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(output, encoding="utf-8")
    temporary.replace(path)
    return path, node_count, profile_count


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
            path, node_count, profile_count = update_group(session, group)
            print(
                f"[{name}] Готово: {path.relative_to(ROOT)} · "
                f"{node_count} уникальных узлов · {profile_count} профилей"
            )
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
