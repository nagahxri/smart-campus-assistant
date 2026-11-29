# Демо ghost booking в Velxio

Скетч запускает общий C-детектор на эмулируемой XIAO ESP32S3 Sense.
После непрерывной серии симулированных наблюдений `ABSENT` он печатает
событие в Serial Monitor. Оператор переносит строку в терминал,
а локальный скрипт отправляет её в FastAPI и проверяет запись в SQLite.

Это ускоренное демо: **30 секунд по часам симулятора**, а не 30 минут.
Источник события — `simulated`. Камера и физическая плата не используются.

## 1. Подготовить скетч

Из корня репозитория выполни:

```bash
bash firmware/velxio/build_sketch.sh
```

Скопируй весь выведенный код в `.ino` в редакторе Velxio:

1. Открой <https://velxio.dev/xiao-esp32s3-sense-simulator/> и перейди в `Editor`.
2. Выбери **XIAO ESP32S3 Sense** и `Arduino C++`.
3. Замени стартовый код сгенерированным скетчем. Провода и компоненты не нужны.
4. Нажми `Run`, открой `Serial Monitor` и дождись `READY ghost-demo`.
   Если монитор предлагает выбрать скорость, укажи `115200`.

Не редактируй копию алгоритма в браузере: генератор берёт
`firmware/common/ghost_detector.h` и `firmware/common/ghost_detector.c`
из текущего checkout и добавляет `firmware/velxio/adapter.inc`.

## 2. Создать бронь и передать событие

Из корня репозитория запусти:

```bash
uv run python -m firmware.velxio.run_demo
```

Скрипт поднимет FastAPI через `TestClient`, создаст бронь для `STUR01`
во временной SQLite-базе и напечатает команду `BOOK <id>`.
Отдельный сервер запускать не нужно. Локальные `.env` и `data/campus.db`
не используются.

1. Отправь в Serial Monitor команду `BOOK <id>` ровно как напечатал
   терминал, например `BOOK 1`.
2. После `OK booking_key=...` отправь `ABSENT` один раз.
3. Дождись новой строки вида:

   ```text
   GHOST booking_key=1 empty_ms=30030 source=simulated
   ```

   ID должен совпадать с ID текущей брони; `empty_ms` может немного
   превышать `30000`.

4. Скопируй только эту новую строку в терминал после
   `Paste one new GHOST line:` и нажми Enter. Не используй старую
   строку из предыдущего запуска, даже если ID совпадает.

## 3. Проверить результат

Успешный прогон выводит:

```text
POST /ghost -> 201; event_id=...
Replay -> 200; same event
GET booking -> 200; event saved, booking still active
Overlapping booking -> 409
PASS: simulated event relay -> FastAPI -> SQLite
```

Это означает, что сервер сохранил `no_show_event`, вернул ту же запись
при повторе с тем же `event_id` и не освободил слот. Скрипт создаёт
`event_id` на ноутбуке и повторно использует его в рамках одного запуска.
Временная база удаляется при завершении скрипта.

## Быстрая проверка без браузера

```bash
printf '%s\n' 'GHOST booking_key=1 empty_ms=30030 source=simulated' |
  uv run python -m firmware.velxio.run_demo
```

Эта команда подаёт готовую строку. Она проверяет отправитель, FastAPI
и SQLite, но не запускает прошивку и не проверяет 30-секундное окно.
Ручной сценарий выше проверяет вывод прошивки в Velxio, но не является
проверкой автоматического Serial-моста или сетевой доставки.
