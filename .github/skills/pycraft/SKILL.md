---
name: pycraft
description: Describe what this skill does and when to use it. Include keywords that help agents identify relevant tasks.
---

# AGENTS.md — справочник по `pycraftide-lib` для AI-ассистентов

Это файл-подсказка для AI-инструментов (Claude Code, Cursor, Copilot, ChatGPT,
Claude Projects и т.п.), которые помогают пользователям писать скрипты для
**PyCraftIDE**.

## Зачем этот файл

Раньше библиотека раздавалась как один локальный файл `craftcode_api.py`
с подробными docstring'ами. Он лежал прямо в папке проекта пользователя,
поэтому любой AI, читающий эту папку, автоматически видел весь API.

После перехода на `pip install pycraftide-lib` исходники уезжают в
`site-packages` и сами по себе в контекст модели не попадают. Этот файл
восполняет разницу: он даёт AI сжатый, но точный справочник по API, не
заставляя его гадать или галлюцинировать имена методов.

## Что делать AI в первую очередь

1. **Если есть доступ к выполнению кода** (Claude Code, Cursor Agent и т.п.) —
   интроспекция всегда точнее любого справочника, используй её:
   ```bash
   python -c "import pycraftide_lib; help(pycraftide_lib.MinecraftAPI)"
   python -c "import inspect, pycraftide_lib; print(inspect.getsource(pycraftide_lib.craftcode_api))"
   ```
   Все docstring'и сохранены в установленном пакете — они являются
   источником истины при любом расхождении с этим файлом.
2. **Если доступа к выполнению кода нет** (обычный чат) — используй
   справочник ниже.
3. Импортируй так:
   ```python
   from pycraftide_lib import MinecraftAPI, ChatEvent, APIConnectionError
   ```
   Не пиши `from craftcode_api import ...` — это старое имя модуля времён
   ручной раздачи файла, до перехода на pip-пакет.

## Подключение

```python
from pycraftide_lib import MinecraftAPI, APIConnectionError

try:
    mc = MinecraftAPI()                    # localhost:25575 по умолчанию
    # mc = MinecraftAPI(host="192.168.1.5", port=25575, timeout=10)
except APIConnectionError as e:
    print("Нет подключения к PyCraftIDE:", e)
    raise SystemExit(1)
```

`MinecraftAPI.__init__` сразу пингует сервер и кидает `APIConnectionError`,
если PyCraftIDE не запущен — оборачивай создание клиента в try/except.

## Карта методов `MinecraftAPI`

### Чат — отправка
- `sendChat(*args, sep=" ", end="", color=None, bold=False, italic=False, player=None)`
  — как `print()`; без `player` — бродкаст всем.
- `sendTitle(player, title, subtitle="")`

### Чат — простой фоновый слушатель
- `mc.chat(poll_interval=0.2, category=None, history=200) -> ChatListener`
  — запускает фоновый поток чтения. В скрипте должен быть один такой объект.
- `chat.read(prompt=None, timeout=30.0, **filters) -> Optional[str]`
  — как `input()`: отправляет подсказку и ждёт сообщение игрока.
- `chat.wait(player=None, players=None, contains=None, pattern=None, category="player") -> ChatFuture`
  — не блокирует; `future.get(timeout)` возвращает `ChatEvent` или `None`.
  Несколько таких ожиданий работают параллельно.
- `chat.on_message(callback, **filters)` — колбэк в фоновом потоке.
- `chat.stop()` / `with mc.chat() as chat:` — остановить поток.

### Чат — чтение событий (старое, синхронное)
- `getChatEvents(category=None, player=None, players=None, contains=None, pattern=None, since=None, consume=True) -> List[ChatEvent]`
- `clearChatEvents(category=None)`
- `waitForChat(player=None, players=None, contains=None, pattern=None, timeout=30.0, poll_interval=0.4) -> Optional[ChatEvent]` — **блокирующий**, только категория `"player"`.
- `waitForChatCategory(category, ..., timeout=30.0)` — как выше, но категория произвольная.
- `waitForChatFrom(players, ...)`
- `onChatMessage(callback, ..., duration=60.0)` — poll-loop, вызывает `callback(event)`.
- `readServerOutput(...)` — шорткат на категорию `"system"`.
- `readCommandBlockOutput(...)` — шорткат на категорию `"command_block"`.

Категории событий чата: `"player"` | `"command"` | `"system"` | `"command_block"`.

### Блоки
- `setBlock(x, y, z, block)` — **порядок аргументов: x, y, z, потом block**.
- `getBlock(x, y, z) -> str`
- `fill(x1, y1, z1, x2, y2, z2, block) -> int` (кол-во блоков)
- `getBlocksAround(x, y, z, range=5) -> List[BlockEntry]`

### Фигуры
- `buildSphere(cx, cy, cz, radius, block, hollow=True) -> int`
- `buildPyramid(cx, cy, cz, base_size, block) -> int`
- `buildWall(x1, y, z1, x2, z2, height, block) -> int`
- `buildFloor(x1, y, z1, x2, z2, block) -> int`
- `buildCylinder(cx, cy, cz, radius, height, block, hollow=True) -> int`

### Игроки
- `getPlayers() -> List[str]`
- `getPlayerPos(player) -> PlayerInfo` (есть `.pos -> Vec3`, `.yaw`, `.pitch`, `.world`)
- `teleportPlayer(player, x, y, z)`
- `getPlayerHealth(player) -> PlayerHealth`
- `setPlayerHealth(player, health)`
- `setGameMode(player, mode)` — `"survival"` | `"creative"` | ...
- `giveItem(player, item, count=1)`

### Мир
- `setTime(time_val)`, `setWeather(weather)`, `runCommand(command)` (кидает `CommandError` при ошибке),
  `getWorldInfo() -> WorldInfo` (есть `.is_day`), `ping() -> bool`

### Кнопки / рычаги (мгновенно, по ПКМ)
- `getBlockEvents(player=None, x=None, y=None, z=None, block_type=None, since=None, consume=True) -> list[dict]`
  — `block_type`: `"button"` | `"lever"` | `"pressure_plate"`.
- `clearBlockEvents()`
- `isButtonPressed(x, y, z) -> bool`, `getButtonPresser(x, y, z) -> Optional[str]`
- `waitForButton(x, y, z, timeout=30.0)`, `waitForAnyButton(coords, timeout=30.0)`,
  `waitForPlayerButton(player, x, y, z, timeout=30.0)`
- `onButtonPressed(x, y, z, callback, duration=60.0)`

### Нажимные плиты (тик-поллинг, **НЕ по ПКМ**)
⚠️ Ключевое отличие от кнопок: плиты активируются **любой сущностью**
(игрок, моб, предмет — для деревянных), а не правым кликом. Не путай их с
кнопками/рычагами в логике скрипта.

- `watchPressurePlate(x, y, z)` — зарегистрировать плиту для отслеживания.
  Обязательно вызывать явно для плит **далеко от игроков** (рядом с игроком
  они детектятся автоматически). Все `waitForPlate*`/`onPlatePowered`/
  `watchPlates` делают это сами внутри — вручную нужно только для
  `isPlatePowered`/`getPlateSignal`, если плита далеко от игрока.
- `isPlatePowered(x, y, z) -> bool` — текущее состояние, без очереди событий.
- `getPlateSignal(x, y, z) -> int` — редстоун-сигнал 0-15.
  Обычные (дерево/камень) плиты: только 0 или 15.
  Утяжелённые (золото/железо): 1-15, пропорционально числу сущностей —
  считает сам Minecraft, мод это не аппроксимирует.
- `waitForPlate(x, y, z, powered=True, min_signal=0, timeout=30.0) -> Optional[dict]`
- `waitForPlayerPlate(player, x, y, z, timeout=30.0)`
- `waitForAnyPlate(coords, timeout=30.0)`
- `onPlatePowered(x, y, z, callback, on_release=None, duration=60.0)`
- `watchPlates(callback, coords=None, player=None, duration=60.0)`

Event dict плиты: `timestamp, player ("<name>"/"mob"/"item"/""), x, y, z, block, type="pressure_plate", powered, signal`.

### Сломанные блоки
- `getBlockBreaks(player=None, x=None, y=None, z=None, block=None, since=None, consume=True) -> list[dict]`
  — `block` фильтрует по **частичному** совпадению строки (напр. `block="log"` ловит любой лог).
- `clearBlockBreaks()`
- `wasBlockBroken(x, y, z) -> bool`, `getBlockBreaker(x, y, z) -> Optional[str]`
- `waitForBlockBreak(x, y, z, block=None, timeout=60.0)`
- `waitForAnyBlockBreak(coords, block=None, timeout=60.0)`
- `waitForAllBlocksBreak(coords, block=None, timeout=300.0, on_progress=None) -> bool`
  — главный метод для квестов "сломай N блоков"; `on_progress(broken, total, event)`.
- `watchBlockBreaks(callback, player=None, block=None, duration=60.0)`

### Гайды (учительский API)
- `listGuides() -> List[GuideMeta]`
- `openGuide(player, guide_id)`, `openGuideForAll(guide_id)`
- `shareGuide(guide_id, target_player, from_player="")`
- `getStudentGuides(player) -> List[str]`
- `addGuideToPortfolio(player, guide_id)`
- Все кидают `GuideError` при ошибке (гайд не найден, уже есть и т.п.).

## Датаклассы

- `Vec3(x, y, z)` — итерируемый, `x, y, z = vec`.
- `PlayerInfo(x, y, z, yaw, pitch, world)` — `.pos -> Vec3`.
- `PlayerHealth(health, max_health, food)`
- `WorldInfo(time, day_time, difficulty, player_count, seed)` — `.is_day -> bool`.
- `BlockEntry(x, y, z, block)`
- `GuideMeta(id, title, author_name, description, updated_at)`
- `ChatEvent(timestamp, category, player, message, raw_message, command, source)`
  — методы `.is_player()/.is_command()/.is_system()/.is_command_block()`,
  `.contains(text)`, `.matches(regex)`.

## Исключения

`MinecraftAPIError` (база) → `APIConnectionError`, `CommandError`, `GuideError`.

## Правила, о которых AI часто забывает

- Все `waitFor*` / `on*` / `watch*` — **синхронные блокирующие** poll-loop'ы.
  Исключение: `mc.chat()` запускает настоящий фоновый поток, его
  `wait()`/`read()` можно использовать параллельно.
- Не смешивай `mc.chat()` с `getChatEvents`/`waitForChat`: они делят одну
  очередь событий и будут забирать сообщения друг у друга.
- Плиты ≠ кнопки: разная механика активации, разные методы.
- `setBlock`/`fill`/`buildSphere` и т.п. принимают блок **последним**
  позиционным/именованным аргументом, координаты — первыми.
- `consume=True` по умолчанию у методов чтения событий — событие после
  чтения удаляется из очереди; `consume=False` только «подсматривает».
- Не изобретай новые методы `MinecraftAPI` — если нужного метода нет в этом
  списке (и в интроспекции), скорее всего его не существует, и нужно
  собрать нужное поведение из перечисленных примитивов.

## Если этот файл разошёлся с кодом

Источник истины — установленный пакет (`site-packages/pycraftide_lib/craftcode_api.py`)
и его docstring'и. Обновляй этот файл вручную при каждом релизе с изменением
публичного API `MinecraftAPI`.

Define the functionality provided by this skill, including detailed instructions and examples
