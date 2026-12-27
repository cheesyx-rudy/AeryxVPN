# AeryxVPN

Минимальный парсер подписок. Клиентская часть удалена; репозиторий используется для ежедневного получения источников и публикации готовых Xray JSON-подписок.

## Как устроен sources.txt

Одна секция в квадратных скобках — одна отдельная выходная подписка. Все HTTPS-ссылки внутри секции объединяются в неё.

Текущая конфигурация:

```ini
[halyavaboost.vspboost.ru]
https://HalyavaBoost.vspboost.ru/s/Adx2tN
https://admin2.vspboost.ru/s/rZ7ekY
```

Этот блок создаёт файл:

```text
subscriptions/halyavaboost.vspboost.ru.json
```

Чтобы добавить вторую независимую подписку, добавь ещё одну секцию и перечисли под ней один или несколько URL:

```ini
[another-subscription.example]
https://first.example/sub
https://second.example/sub
```

Каждая секция формирует собственный JSON. Источники из разных секций никогда не смешиваются.

## Форматы источников

- Xray JSON-объект или JSON-массив: сохраняются исходные поля, названия и структура. Когда в группе только один JSON-источник, тело JSON публикуется без пересборки и форматирования.
- Несколько JSON-источников в одной секции: объекты профилей объединяются в один JSON-массив; содержимое самих профилей и их названия не меняются.
- Обычные VLESS URI: каждый URI преобразуется в отдельный Xray JSON-профиль. Поддерживаются TCP, WebSocket, gRPC, HTTPUpgrade и XHTTP, а также TLS и REALITY.

Парсер не проверяет работоспособность узлов и не удаляет дубликаты.

## Запрос источников

Для запроса используются те же базовые заголовки Happ, что и в AeryxVPNJSON:

- `User-Agent: Happ/4.4.1/ios CFNetwork/3860.300.31 Darwin/24.3.0`
- `X-HWID`: стабильный UUID-подобный идентификатор GitHub Actions
- `X-Device-OS: iOS`
- `X-Ver-OS: 18.3`
- `X-Device-Model: iPhone 16 Pro Max`
- `Accept: */*`

Значения можно переопределить переменными окружения `HAPP_HWID`, `HAPP_USER_AGENT`, `HAPP_DEVICE_OS`, `HAPP_OS_VERSION` и `HAPP_DEVICE_MODEL`. Никакие дополнительные секреты для публичных источников не нужны.

## Расписание и публикация

GitHub Actions запускает парсер ежедневно по cron `17 3 * * *` (03:17 UTC), а также при изменении парсера/списка источников в `main`. Есть и ручной запуск через **Actions → AeryxVPN Daily Subscription Parser → Run workflow**.

Планировщик GitHub не гарантирует запуск секунда в секунду: фактический старт может задержаться при высокой нагрузке. После успешного получения источников обновлённые JSON-файлы коммитятся в `main`.

Ссылка на готовую подписку:

```text
https://raw.githubusercontent.com/cheesyx-rudy/AeryxVPN/main/subscriptions/halyavaboost.vspboost.ru.json
```

Новая подписка будет доступна по аналогичной ссылке с именем её секции. Первая публикация произойдёт при первом успешном запуске workflow после добавления проекта в `main`.

## Локальный запуск

Требуется Python 3.10+.

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python parser.py
```
