"""
craftcode_api.py  —  Python-клиент для PyCraft мода
=====================================================
Этот файл создаётся автоматически модом PyCraft.
НЕ УДАЛЯЙ его — он нужен для работы всех скриптов.

Использование:
    from craftcode_api import MinecraftAPI
    mc = MinecraftAPI()          # localhost:25575

    # Блоки:
    mc.setBlock(0, 64, 0, "stone")
    mc.fill(-5, 63, -5, 5, 63, 5, "grass_block")

    # Кнопки / рычаги:
    event = mc.waitForButton(10, 64, -5)
    if event:
        print(f"{event['player']} нажал кнопку!")

    # Нажимные плиты (активируются существами, не ПКМ):
    mc.watchPressurePlate(5, 64, 0)          # зарегистрировать для отслеживания
    powered = mc.isPlatePowered(5, 64, 0)   # текущее состояние (без очереди)
    signal  = mc.getPlateSignal(5, 64, 0)   # редстоун-сигнал 0-15
    event = mc.waitForPlate(5, 64, 0)       # ждать активацию
    if event:
        print(f"Плита активирована: {event['player']}, сигнал: {event['signal']}")

    # Утяжелённые плиты (золотая/железная) — уровень сигнала зависит от числа сущностей:
    event = mc.waitForPlate(5, 64, 0)
    if event and event['signal'] >= 5:
        print("На плите 5 или более сущностей!")

    # Сломанные блоки:
    event = mc.waitForBlockBreak(10, 64, -5)
    if event:
        print(f"{event['player']} сломал {event['block']}!")

    # Чтение чата:
    event = mc.waitForChat(player="Steve", timeout=30)
    if event:
        print(f"Steve написал: {event.message}")

    # Ждать конкретный ответ в чате:
    mc.sendChat("Steve, напиши 'готово' когда закончишь!", player="Steve")
    event = mc.waitForChat(player="Steve", contains="готово", timeout=120)

    # Системные сообщения / сервер:
    mc.runCommand("/say Привет!")
    sys_msgs = mc.getChatEvents(category="system")

    # Гайды:
    mc.openGuide("StudentName", "guide-uuid-here")
    guides = mc.listGuides()
    mc.shareGuide("guide-id", "StudentName", from_player="TeacherName")

Категории чата:
    "player"        — обычные сообщения игроков
    "command"       — команды введённые игроками (/tp, /give ...)
    "system"        — системные сообщения сервера (ответы команд, RCON)
    "command_block" — вывод от командных блоков

Поля события нажимной плиты (dict):
    "timestamp"  — unix ms
    "player"     — имя игрока / "mob" / "item" / "" (деактивация)
    "x", "y", "z"
    "block"      — e.g. "minecraft:oak_pressure_plate"
    "type"       — "pressure_plate"
    "powered"    — bool: True = активирована
    "signal"     — int 0-15: редстоун-сигнал
                   Для деревянных и каменных плит: 0 или 15.
                   Для утяжелённых (золото/железо): 1-15 в зависимости
                   от числа сущностей — Minecraft рассчитывает сам.
"""

import json
import threading
import time
import urllib.request
import urllib.error
from collections import deque
from dataclasses import dataclass
from typing import Callable, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
#  Data classes
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Vec3:
    x: float
    y: float
    z: float

    def __repr__(self):
        return f"Vec3({self.x:.2f}, {self.y:.2f}, {self.z:.2f})"

    def __iter__(self):
        return iter((self.x, self.y, self.z))


@dataclass
class PlayerInfo:
    x: float
    y: float
    z: float
    yaw: float
    pitch: float
    world: str

    @property
    def pos(self) -> Vec3:
        return Vec3(self.x, self.y, self.z)

    def __repr__(self):
        return f"PlayerInfo(x={self.x:.1f}, y={self.y:.1f}, z={self.z:.1f}, world={self.world!r})"


@dataclass
class PlayerHealth:
    health: float
    max_health: float
    food: int

    def __repr__(self):
        return f"PlayerHealth({self.health}/{self.max_health}, food={self.food})"


@dataclass
class WorldInfo:
    time: int
    day_time: int
    difficulty: str
    player_count: int
    seed: int

    @property
    def is_day(self) -> bool:
        return self.day_time < 12000

    def __repr__(self):
        phase = "день" if self.is_day else "ночь"
        return f"WorldInfo(time={self.time}, {phase}, difficulty={self.difficulty!r}, players={self.player_count})"


@dataclass
class BlockEntry:
    x: int
    y: int
    z: int
    block: str

    def __repr__(self):
        return f"Block({self.x},{self.y},{self.z} → {self.block!r})"


@dataclass
class GuideMeta:
    """Metadata of a teacher-created guide book."""
    id: str
    title: str
    author_name: str
    description: str
    updated_at: int = 0

    def __repr__(self):
        return f"GuideMeta(id={self.id[:8]}..., title={self.title!r}, author={self.author_name!r})"


@dataclass
class ChatEvent:
    """
    A single chat / command event captured from the server.

    Attributes
    ----------
    timestamp   : Unix epoch in milliseconds.
    category    : "player" | "command" | "system" | "command_block"
    player      : Player name, or empty string for non-player sources.
    message     : Plain-text message (§-codes stripped).
    raw_message : Original message, may contain §-colour codes.
    command     : Command text without leading "/" (only for category "command").
    source      : Human-readable source label (player name, "Server", etc.).

    Convenience helpers
    -------------------
    .is_player()        True if category == "player"
    .is_command()       True if category == "command"
    .is_system()        True if category == "system"
    .is_command_block() True if category == "command_block"
    .contains(text)     True if message contains `text` (case-sensitive)
    .matches(regex)     True if re.search(regex, message) is not None
    """
    timestamp:   int
    category:    str
    player:      str
    message:     str
    raw_message: str
    command:     str
    source:      str

    # ── Category helpers ──────────────────────────────────────────────────

    def is_player(self) -> bool:
        return self.category == "player"

    def is_command(self) -> bool:
        return self.category == "command"

    def is_system(self) -> bool:
        return self.category == "system"

    def is_command_block(self) -> bool:
        return self.category == "command_block"

    # ── Content helpers ───────────────────────────────────────────────────

    def contains(self, text: str) -> bool:
        """Return True if the plain-text message contains `text`."""
        return text in self.message

    def matches(self, regex: str) -> bool:
        """Return True if re.search(regex, message) finds a match."""
        import re
        return re.search(regex, self.message) is not None

    def __repr__(self):
        tail = f" /{self.command}" if self.command else f" {self.message!r}"
        return f"ChatEvent({self.category} {self.source}{tail})"


class ChatFuture:
    """A pending chat wait returned by :meth:`ChatListener.wait`.

    Usage::

        future = chat.wait(player="Steve")
        # Do other work here.
        event = future.get(timeout=30)   # ChatEvent or None
    """

    def __init__(self):
        self._event = threading.Event()
        self._value = None
        self._cancelled = False

    def get(self, timeout: Optional[float] = None) -> Optional["ChatEvent"]:
        """Block until the message arrives. Returns None on timeout.

        A timeout also ends the wait: the listener stops checking this future.
        """
        if self._event.wait(timeout):
            return self._value
        self.cancel()
        return None

    def done(self) -> bool:
        """True when the message arrived or the wait was cancelled."""
        return self._event.is_set()

    def cancel(self):
        """Stop waiting. A pending ``get()`` returns None."""
        self._cancelled = True
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def _set(self, event: "ChatEvent"):
        self._value = event
        self._event.set()

    def __repr__(self):
        state = "done" if self.done() else "waiting"
        return f"ChatFuture({state})"


class ChatListener:
    """Background chat reader for simple, input()-style scripts.

    Basic use (blocks like ``input``)::

        chat = mc.chat()
        text = chat.read("Напишите имя")     # sends the prompt and waits
        print("Ответ:", text)

    Wait for several different messages at the same time::

        chat = mc.chat()
        steve = chat.wait(player="Steve")
        alex  = chat.wait(player="Alex", contains="да")

        mc.buildHouse(...)                   # runs while both waits are active

        print(steve.get(timeout=60))
        print(alex.get(timeout=60))
        chat.stop()

    Filter parameters (same names as :meth:`MinecraftAPI.getChatEvents`):
    ``player``, ``players``, ``contains``, ``pattern``, ``category``.
    Default category is ``"player"``. Use ``category=None`` for all
    categories.

    Only one ``mc.chat()`` object should read the queue at a time. Do not mix
    it with ``getChatEvents``/``waitForChat`` in the same script.
    """

    def __init__(self, api: "MinecraftAPI", *, poll_interval: float = 0.2,
                 category: Optional[str] = None, history: int = 200):
        self._api = api
        self._poll = max(0.05, float(poll_interval))
        self._category = category
        self._inbox = deque(maxlen=max(1, int(history)))
        self._waiters = []
        self._handlers = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.last_error = None
        self._thread = threading.Thread(target=self._run, name="PyCraftChat", daemon=True)
        self._thread.start()

    # ── Public API ────────────────────────────────────────────────────────

    def wait(self, *, player: Optional[str] = None,
             players: Optional[List[str]] = None,
             contains: Optional[str] = None,
             pattern: Optional[str] = None,
             category: Optional[str] = "player") -> ChatFuture:
        """Start waiting for one message. Returns a :class:`ChatFuture`."""
        filters = self._filters(player, players, contains, pattern, category)
        future = ChatFuture()
        with self._lock:
            for event in list(self._inbox):
                if self._matches(event, filters):
                    self._inbox.remove(event)
                    future._set(event)
                    return future
            self._waiters.append((filters, future))
        return future

    def read(self, prompt: Optional[str] = None, *, timeout: float = 30.0,
             **filters) -> Optional[str]:
        """Wait for the next chat message and return its text.

        Like ``input(prompt)``: if ``prompt`` is given, it is sent to chat
        first. Returns ``None`` when the timeout expires.
        """
        if prompt is not None:
            self._api.sendChat(str(prompt))
        event = self.wait(**filters).get(timeout)
        return event.message if event is not None else None

    def on_message(self, callback: Callable[[ChatEvent], None], *,
                   player: Optional[str] = None,
                   players: Optional[List[str]] = None,
                   contains: Optional[str] = None,
                   pattern: Optional[str] = None,
                   category: Optional[str] = "player") -> "ChatListener":
        """Call ``callback(event)`` for every matching message.

        The callback runs in the listener thread. Keep it short, or start a
        thread for long work.
        """
        filters = self._filters(player, players, contains, pattern, category)
        with self._lock:
            self._handlers.append((filters, callback))
        return self

    def stop(self):
        """Stop the background thread. Safe to call more than once."""
        self._stop.set()
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)
        with self._lock:
            for _, future in self._waiters:
                future.cancel()
            self._waiters.clear()
            self._handlers.clear()

    close = stop

    @property
    def running(self) -> bool:
        return self._thread.is_alive() and not self._stop.is_set()

    def __enter__(self) -> "ChatListener":
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()
        return False

    # ── Internals ─────────────────────────────────────────────────────────

    @staticmethod
    def _filters(player, players, contains, pattern, category) -> dict:
        return {
            "player": player,
            "players": list(players) if players is not None else None,
            "contains": contains,
            "pattern": pattern,
            "category": category,
        }

    @staticmethod
    def _matches(event: ChatEvent, filters: dict) -> bool:
        category = filters.get("category")
        if category is not None and event.category != category:
            return False
        player = filters.get("player")
        if player is not None and event.player != player:
            return False
        players = filters.get("players")
        if players is not None and event.player not in players:
            return False
        contains = filters.get("contains")
        if contains is not None and contains not in event.message:
            return False
        pattern = filters.get("pattern")
        if pattern is not None:
            import re
            if re.search(pattern, event.message) is None:
                return False
        return True

    def _run(self):
        while not self._stop.is_set():
            try:
                events = self._api.getChatEvents(category=self._category, consume=True)
                self.last_error = None
                for event in events:
                    self._dispatch(event)
            except Exception as error:  # keep listening after a network error
                self.last_error = error
            self._stop.wait(self._poll)

    def _dispatch(self, event: ChatEvent):
        with self._lock:
            matched = False
            alive = []
            for filters, future in self._waiters:
                if future.cancelled or future.done():
                    continue
                if self._matches(event, filters):
                    future._set(event)
                    matched = True
                else:
                    alive.append((filters, future))
            self._waiters = alive

            for filters, callback in list(self._handlers):
                if self._matches(event, filters):
                    matched = True
                    try:
                        callback(event)
                    except Exception as error:
                        self.last_error = error

            if not matched:
                self._inbox.append(event)

            # Drop futures that were cancelled or timed out.
            self._waiters = [(f, fut) for f, fut in self._waiters
                             if not (fut.cancelled or fut.done())]


# ─────────────────────────────────────────────────────────────────────────────
#  Exceptions
# ─────────────────────────────────────────────────────────────────────────────

class MinecraftAPIError(Exception):
    pass

class APIConnectionError(MinecraftAPIError):
    pass

class CommandError(MinecraftAPIError):
    pass

class GuideError(MinecraftAPIError):
    """Raised when a guide operation fails (e.g. guide not found, already owned)."""
    pass


# ─────────────────────────────────────────────────────────────────────────────
#  MinecraftAPI
# ─────────────────────────────────────────────────────────────────────────────

class MinecraftAPI:
    """
    Python client for the PyCraft HTTP API (localhost:25575).

    Pressure plate notes
    --------------------
    Pressure plates are NOT activated by right-clicking — they respond to any
    entity (player, mob, item) standing or lying on them.  The mod detects
    state changes by polling the BlockState every server tick (~50 ms).
    Minecraft's own activation logic is used as the source of truth: wooden
    plates respond to items, stone plates don't, weighted plates scale the
    redstone signal by entity count — none of this is re-implemented here.

    Plates near online players are discovered automatically.  For plates that
    are far from players, call mc.watchPressurePlate(x, y, z) once to register
    them explicitly so they are polled even when no player is nearby.

    Fields in pressure plate event dicts
    -------------------------------------
    "player"  : "<name>"  — a player is on the plate
                "mob"     — a mob is on the plate
                "item"    — an item stack is on the plate (wooden plates only)
                ""        — the plate was deactivated (nothing on it),
                            OR the presser could not be identified
    "powered" : True = activated, False = deactivated
    "signal"  : int 0-15 redstone signal level.
                Non-weighted plates: always 0 or 15.
                Weighted plates (gold/iron): 1-15 proportional to entity count,
                calculated by Minecraft — not approximated by the mod.

    Categories
    ----------
    All chat tracking uses these category strings:
        "player"        — normal player chat messages
        "command"       — slash-commands typed by players
        "system"        — server feedback, RCON output, etc.
        "command_block" — command-block output
    """

    def __init__(self, host: str = "localhost", port: int = 25575, timeout: int = 10):
        self.base_url  = f"http://{host}:{port}"
        self.api_url   = f"{self.base_url}/api"
        self.guide_url = f"{self.base_url}/api/guide"
        self.timeout   = timeout
        self._check_connection()

    # ══════════════════════════════════════════════════════════════════════════
    #  Low-level HTTP helpers
    # ══════════════════════════════════════════════════════════════════════════

    def _request(self, action: str, **kwargs):
        """POST to /api/<action> with kwargs as the JSON body."""
        url  = f"{self.api_url}/{action}"
        data = json.dumps(kwargs).encode("utf-8")
        req  = urllib.request.Request(url, data=data, method="POST",
                                      headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise APIConnectionError(
                f"Не удалось подключиться к серверу ({self.api_url}).\n"
                f"Убедись что Minecraft запущен с модом PyCraft.\nПодробности: {e}"
            ) from e
        if result.get("status") == "error":
            raise CommandError(result.get("message", "Ошибка сервера"))
        return result

    def _guide_request(self, path: str, method: str = "POST", body=None, params: dict = None):
        """Request to /api/guide/<path>."""
        url = f"{self.guide_url}/{path}"
        if params:
            qs  = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{qs}"
        if method == "GET":
            req = urllib.request.Request(url, method="GET")
        elif method == "DELETE":
            req = urllib.request.Request(url, method="DELETE")
        else:
            data = json.dumps(body or {}).encode("utf-8")
            req  = urllib.request.Request(url, data=data, method=method,
                                          headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise APIConnectionError(f"Guide API error: {e}") from e

    def _check_connection(self):
        url = f"{self.base_url}/ping"
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                if resp.read() != b"pong":
                    raise APIConnectionError("Unexpected response from server")
        except urllib.error.URLError as e:
            raise APIConnectionError(
                f"Cannot connect to PyCraft API at {url}.\n"
                f"Make sure Minecraft is running with the PyCraft mod."
            ) from e

    def _parse_chat_event(self, raw: dict) -> ChatEvent:
        """Convert a raw dict from the server into a ChatEvent dataclass."""
        return ChatEvent(
            timestamp   = raw.get("timestamp",  0),
            category    = raw.get("category",   ""),
            player      = raw.get("player",     ""),
            message     = raw.get("message",    ""),
            raw_message = raw.get("rawMessage", ""),
            command     = raw.get("command",    ""),
            source      = raw.get("source",     ""),
        )

    # ══════════════════════════════════════════════════════════════════════════
    #  CHAT SEND
    # ══════════════════════════════════════════════════════════════════════════

    def sendChat(self, *args, sep: str = " ", end: str = "",
                 color=None, bold: bool = False, italic: bool = False,
                 player: Optional[str] = None):
        """
        Broadcast a message in chat (or send to a specific player).

        Parameters
        ----------
        *args    : Values to concatenate (like print()).
        sep      : Separator between args (default " ").
        end      : String appended at the end (default "").
        color    : Named color (e.g. "gold", "aqua") or hex "#RRGGBB".
        bold     : If True, text is bold.
        italic   : If True, text is italic.
        player   : If given, send only to this player; otherwise broadcast.
        """
        message = sep.join(str(a) for a in args) + end
        kwargs  = dict(message=message)
        if color  is not None: kwargs["color"]  = str(color)
        if bold:               kwargs["bold"]   = True
        if italic:             kwargs["italic"] = True
        if player is not None: kwargs["player"] = str(player)
        self._request("sendChat", **kwargs)

    def sendTitle(self, player: str, title: str, subtitle: str = ""):
        """Display an action-bar title to a player."""
        self._request("sendTitle", player=player, title=title, subtitle=subtitle)

    def chat(self, *, poll_interval: float = 0.2,
             category: Optional[str] = None,
             history: int = 200) -> "ChatListener":
        """Start a background chat reader. Returns a :class:`ChatListener`.

        Simple blocking read (like ``input``)::

            chat = mc.chat()
            text = chat.read("Напишите имя", timeout=60)

        Parallel waits::

            steve = chat.wait(player="Steve")
            alex = chat.wait(player="Alex")
            mc.buildHouse(...)
            print(steve.get(30), alex.get(30))
        """
        return ChatListener(self, poll_interval=poll_interval,
                            category=category, history=history)

    # ══════════════════════════════════════════════════════════════════════════
    #  CHAT EVENTS  —  reading chat from the server
    # ══════════════════════════════════════════════════════════════════════════

    def getChatEvents(
        self,
        *,
        category: Optional[str]       = None,
        player:   Optional[str]       = None,
        players:  Optional[List[str]] = None,
        contains: Optional[str]       = None,
        pattern:  Optional[str]       = None,
        since:    Optional[int]       = None,
        consume:  bool                = True,
    ) -> List[ChatEvent]:
        """
        Returns matching chat/command events from the server queue.

        Parameters
        ----------
        category : Restrict to one category.
                   "player" | "command" | "system" | "command_block"
                   None (default) = all categories.
        player   : Only events where event.player == this value.
        players  : Only events where event.player is in this list.
                   Ignored when ``player`` is also set.
        contains : Only events where event.message contains this substring.
        pattern  : Only events where event.message matches this regex.
        since    : Unix timestamp in ms — return only events newer than this.
        consume  : True (default): remove matched events from the queue.
                   False: peek without consuming.
        """
        kwargs: dict = {"consume": consume}
        if category is not None: kwargs["category"] = str(category)
        if player   is not None: kwargs["player"]   = str(player)
        if players  is not None: kwargs["players"]  = list(players)
        if contains is not None: kwargs["contains"] = str(contains)
        if pattern  is not None: kwargs["pattern"]  = str(pattern)
        if since    is not None: kwargs["since"]    = int(since)
        raw = self._request("chatEvents", **kwargs).get("events", [])
        return [self._parse_chat_event(e) for e in raw]

    def clearChatEvents(self, category: Optional[str] = None):
        """
        Clears the chat event queue.

        Parameters
        ----------
        category : If given, clear only that category's queue.
                   If None (default), clear ALL category queues.
        """
        kwargs: dict = {}
        if category is not None:
            kwargs["category"] = str(category)
        self._request("chatEventsClear", **kwargs)

    def waitForChat(
        self,
        *,
        player:        Optional[str]       = None,
        players:       Optional[List[str]] = None,
        contains:      Optional[str]       = None,
        pattern:       Optional[str]       = None,
        timeout:       float               = 30.0,
        poll_interval: float               = 0.4,
    ) -> Optional[ChatEvent]:
        """
        Blocks until a player sends a matching chat message, or timeout expires.
        Only looks at the "player" category (normal chat messages).
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getChatEvents(
                category="player",
                player=player,
                players=players,
                contains=contains,
                pattern=pattern,
                consume=True,
            )
            if events:
                return events[0]
            time.sleep(poll_interval)
        return None

    def waitForChatCategory(
        self,
        *,
        category:      str,
        player:        Optional[str]       = None,
        players:       Optional[List[str]] = None,
        contains:      Optional[str]       = None,
        pattern:       Optional[str]       = None,
        timeout:       float               = 30.0,
        poll_interval: float               = 0.4,
    ) -> Optional[ChatEvent]:
        """
        Blocks until an event matching the given category (and optional filters)
        arrives, or timeout expires.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getChatEvents(
                category=category,
                player=player,
                players=players,
                contains=contains,
                pattern=pattern,
                consume=True,
            )
            if events:
                return events[0]
            time.sleep(poll_interval)
        return None

    def waitForChatFrom(
        self,
        players: List[str],
        *,
        contains:      Optional[str] = None,
        pattern:       Optional[str] = None,
        timeout:       float         = 30.0,
        poll_interval: float         = 0.4,
    ) -> Optional[ChatEvent]:
        """Blocks until any player in ``players`` sends a matching chat message."""
        return self.waitForChat(
            players=players,
            contains=contains,
            pattern=pattern,
            timeout=timeout,
            poll_interval=poll_interval,
        )

    def onChatMessage(
        self,
        callback: Callable[[ChatEvent], None],
        *,
        category:      Optional[str]       = None,
        player:        Optional[str]       = None,
        players:       Optional[List[str]] = None,
        contains:      Optional[str]       = None,
        pattern:       Optional[str]       = None,
        duration:      float               = 60.0,
        poll_interval: float               = 0.4,
    ):
        """
        Poll loop: calls ``callback(event)`` for every matching chat event
        over the next ``duration`` seconds.
        """
        deadline = time.time() + duration
        while time.time() < deadline:
            for event in self.getChatEvents(
                category=category,
                player=player,
                players=players,
                contains=contains,
                pattern=pattern,
                consume=True,
            ):
                callback(event)
            time.sleep(poll_interval)

    def readServerOutput(
        self,
        *,
        contains: Optional[str] = None,
        pattern:  Optional[str] = None,
        since:    Optional[int] = None,
        consume:  bool          = True,
    ) -> List[ChatEvent]:
        """Returns accumulated system / server messages (category "system")."""
        return self.getChatEvents(
            category="system",
            contains=contains,
            pattern=pattern,
            since=since,
            consume=consume,
        )

    def readCommandBlockOutput(
        self,
        *,
        contains: Optional[str] = None,
        pattern:  Optional[str] = None,
        consume:  bool          = True,
    ) -> List[ChatEvent]:
        """Returns messages from command blocks (category "command_block")."""
        return self.getChatEvents(
            category="command_block",
            contains=contains,
            pattern=pattern,
            consume=consume,
        )

    # ══════════════════════════════════════════════════════════════════════════
    #  BLOCKS
    # ══════════════════════════════════════════════════════════════════════════

    def setBlock(self, x, y, z, block: str):
        self._request("setBlock", x=int(x), y=int(y), z=int(z), block=block)

    def getBlock(self, x, y, z) -> str:
        return self._request("getBlock", x=int(x), y=int(y), z=int(z))["block"]

    def fill(self, x1, y1, z1, x2, y2, z2, block: str) -> int:
        r = self._request("fill",
                          x1=int(x1), y1=int(y1), z1=int(z1),
                          x2=int(x2), y2=int(y2), z2=int(z2),
                          block=block)
        return r.get("count", 0)

    def getBlocksAround(self, x, y, z, range: int = 5) -> List[BlockEntry]:
        r = self._request("getBlocksAround", x=int(x), y=int(y), z=int(z), range=range)
        return [BlockEntry(b["x"], b["y"], b["z"], b["block"]) for b in r.get("blocks", [])]

    # ══════════════════════════════════════════════════════════════════════════
    #  SHAPES
    # ══════════════════════════════════════════════════════════════════════════

    def buildSphere(self, cx, cy, cz, radius: int, block: str, hollow: bool = True) -> int:
        return self._request("buildSphere", cx=int(cx), cy=int(cy), cz=int(cz),
                             radius=radius, block=block, hollow=hollow).get("count", 0)

    def buildPyramid(self, cx, cy, cz, base_size: int, block: str) -> int:
        return self._request("buildPyramid", cx=int(cx), cy=int(cy), cz=int(cz),
                             base_size=base_size, block=block).get("count", 0)

    def buildWall(self, x1, y, z1, x2, z2, height: int, block: str) -> int:
        return self._request("buildWall", x1=int(x1), y=int(y), z1=int(z1),
                             x2=int(x2), z2=int(z2), height=height, block=block).get("count", 0)

    def buildFloor(self, x1, y, z1, x2, z2, block: str) -> int:
        return self._request("buildFloor", x1=int(x1), y=int(y), z1=int(z1),
                             x2=int(x2), z2=int(z2), block=block).get("count", 0)

    def buildCylinder(self, cx, cy, cz, radius: int, height: int, block: str, hollow: bool = True) -> int:
        return self._request("buildCylinder", cx=int(cx), cy=int(cy), cz=int(cz),
                             radius=radius, height=height, block=block, hollow=hollow).get("count", 0)

    # ══════════════════════════════════════════════════════════════════════════
    #  PLAYERS
    # ══════════════════════════════════════════════════════════════════════════

    def getPlayers(self) -> List[str]:
        return self._request("getPlayers")["players"]

    def getPlayerPos(self, player: str) -> PlayerInfo:
        r = self._request("getPlayerPos", player=player)
        return PlayerInfo(r["x"], r["y"], r["z"],
                          r.get("yaw", 0), r.get("pitch", 0), r.get("world", ""))

    def teleportPlayer(self, player: str, x, y, z):
        self._request("teleportPlayer", player=player, x=float(x), y=float(y), z=float(z))

    def getPlayerHealth(self, player: str) -> PlayerHealth:
        r = self._request("getPlayerHealth", player=player)
        return PlayerHealth(r["health"], r["maxHealth"], r["food"])

    def setPlayerHealth(self, player: str, health: float):
        self._request("setPlayerHealth", player=player, health=health)

    def setGameMode(self, player: str, mode: str):
        self._request("setGameMode", player=player, mode=mode)

    def giveItem(self, player: str, item: str, count: int = 1):
        self._request("giveItem", player=player, item=item, count=count)

    # ══════════════════════════════════════════════════════════════════════════
    #  WORLD
    # ══════════════════════════════════════════════════════════════════════════

    def setTime(self, time_val: int):
        self._request("setTime", time=int(time_val))

    def setWeather(self, weather: str):
        self._request("setWeather", weather=weather)

    def runCommand(self, command: str):
        self._request("runCommand", command=command)

    def getWorldInfo(self) -> WorldInfo:
        r = self._request("getWorldInfo")
        return WorldInfo(r["time"], r["dayTime"], r["difficulty"],
                         r["playerCount"], r["seed"])

    def ping(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/ping", timeout=3) as resp:
                return resp.read() == b"pong"
        except Exception:
            return False

    # ══════════════════════════════════════════════════════════════════════════
    #  BLOCK EVENTS  —  кнопки, рычаги, нажимные плиты
    # ══════════════════════════════════════════════════════════════════════════
    #
    # Кнопки и рычаги детектируются при нажатии ПКМ (мгновенно).
    # Нажимные плиты детектируются тик-поллингом (~50 мс задержка).
    #
    # Все три типа складываются в одну очередь blockEvents.
    # Фильтрация по type: "button" | "lever" | "pressure_plate"
    #
    # Поле "signal" в событиях:
    #   Кнопки/рычаги: 15 (вкл) или 0 (выкл)
    #   Обычные плиты: 15 (нажата) или 0 (не нажата)
    #   Утяжелённые плиты: 0-15 (рассчитывается Minecraft по числу сущностей)
    # ══════════════════════════════════════════════════════════════════════════

    def getBlockEvents(self, *, player=None, x=None, y=None, z=None,
                       block_type=None, since=None, consume=True) -> list:
        """
        Returns block activation events (buttons, levers, pressure plates).

        Each event is a dict with keys:
            timestamp, player, x, y, z, block, type, powered (bool), signal (int 0-15)

        Parameters
        ----------
        player     : Filter by player name (use "mob" / "item" for non-players).
        x, y, z    : Filter by coordinates.
        block_type : "button" | "lever" | "pressure_plate"
        since      : Unix ms — only events newer than this timestamp.
        consume    : Remove matched events from the queue (default True).
        """
        kwargs: dict = {"consume": consume}
        if player     is not None: kwargs["player"] = str(player)
        if x          is not None: kwargs["x"]      = int(x)
        if y          is not None: kwargs["y"]      = int(y)
        if z          is not None: kwargs["z"]      = int(z)
        if block_type is not None: kwargs["type"]   = str(block_type)
        if since      is not None: kwargs["since"]  = int(since)
        return self._request("blockEvents", **kwargs).get("events", [])

    def clearBlockEvents(self):
        """Clear all queued block activation events."""
        self._request("blockEventsClear")

    # ── Кнопки и рычаги ───────────────────────────────────────────────────────

    def isButtonPressed(self, x: int, y: int, z: int) -> bool:
        """Return True if there is a queued 'powered' event for this button/lever."""
        events = self.getBlockEvents(x=x, y=y, z=z, consume=True)
        return any(e["powered"] for e in events)

    def getButtonPresser(self, x: int, y: int, z: int) -> Optional[str]:
        """Return the name of the player who last pressed this button/lever, or None."""
        events = self.getBlockEvents(x=x, y=y, z=z, consume=True)
        powered = [e for e in events if e["powered"]]
        return powered[0]["player"] if powered else None

    def waitForButton(self, x: int, y: int, z: int, *,
                      timeout: float = 30.0,
                      poll_interval: float = 0.5) -> Optional[dict]:
        """
        Block until the button/lever at (x,y,z) is pressed, or timeout expires.
        Returns the event dict or None on timeout.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getBlockEvents(x=x, y=y, z=z, consume=True)
            powered = [e for e in events if e["powered"]]
            if powered:
                return powered[0]
            time.sleep(poll_interval)
        return None

    def waitForAnyButton(self, coords: list, *,
                         timeout: float = 30.0,
                         poll_interval: float = 0.5) -> Optional[dict]:
        """
        Block until any button/lever from the given coordinate list is pressed.

        Parameters
        ----------
        coords : list of (x, y, z) tuples.
        """
        deadline  = time.time() + timeout
        coord_set = {(int(cx), int(cy), int(cz)) for cx, cy, cz in coords}
        while time.time() < deadline:
            all_events = self.getBlockEvents(consume=False)
            for e in all_events:
                if (e["x"], e["y"], e["z"]) in coord_set and e["powered"]:
                    self.getBlockEvents(x=e["x"], y=e["y"], z=e["z"], consume=True)
                    return e
            time.sleep(poll_interval)
        return None

    def waitForPlayerButton(self, player: str, x: int, y: int, z: int, *,
                            timeout: float = 30.0,
                            poll_interval: float = 0.5) -> Optional[dict]:
        """Block until this specific player presses the button/lever at (x,y,z)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getBlockEvents(player=player, x=x, y=y, z=z, consume=True)
            powered = [e for e in events if e["powered"]]
            if powered:
                return powered[0]
            time.sleep(poll_interval)
        return None

    def onButtonPressed(self, x: int, y: int, z: int,
                        callback: Callable[[dict], None], *,
                        duration: float = 60.0,
                        poll_interval: float = 0.5):
        """Poll loop: call callback(event) every time the button/lever is activated."""
        deadline = time.time() + duration
        while time.time() < deadline:
            for e in self.getBlockEvents(x=x, y=y, z=z, consume=True):
                if e["powered"]:
                    callback(e)
            time.sleep(poll_interval)

    # ── Нажимные плиты ────────────────────────────────────────────────────────

    def watchPressurePlate(self, x: int, y: int, z: int):
        """
        Register a pressure plate for continuous tick-based monitoring.

        Call this once for plates that are far from players.  Plates within
        ~4 blocks of any online player are auto-discovered by the mod.

        Has no effect if the block is not a pressure plate, or if it is
        already being watched.

        Examples
        --------
        mc.watchPressurePlate(5, 64, 0)
        """
        self._request("watchPressurePlate", x=int(x), y=int(y), z=int(z))

    def isPlatePowered(self, x: int, y: int, z: int) -> bool:
        """
        Return the CURRENT powered state of a pressure plate.

        Reads directly from the Minecraft block state — does NOT consume
        from the event queue.  Automatically registers the plate for
        monitoring if it isn't already.

        Returns False if the block at these coordinates is not a pressure plate.

        The powered state is authoritative: if isPlatePowered() returns True,
        at least one entity type that this plate responds to is on it
        (Minecraft has already applied its own per-plate rules).

        Examples
        --------
        if mc.isPlatePowered(5, 64, 0):
            mc.sendChat("Someone is on the plate!")
        """
        r = self._request("isPlatePowered", x=int(x), y=int(y), z=int(z))
        return bool(r.get("powered", False))

    def getPlateSignal(self, x: int, y: int, z: int) -> int:
        """
        Return the current redstone signal level (0-15) of a pressure plate.

        For standard plates (wooden, stone, polished blackstone) this is
        always 0 (off) or 15 (on).

        For weighted plates (gold = light, iron = heavy) this is a value
        from 0 to 15 proportional to the number of entities on the plate,
        as calculated by Minecraft — not approximated by the mod.

        Returns 0 if the block at these coordinates is not a pressure plate.

        Examples
        --------
        signal = mc.getPlateSignal(5, 64, 0)
        if signal >= 10:
            mc.sendChat("Много сущностей на плите!")
        """
        r = self._request("getPlateSignal", x=int(x), y=int(y), z=int(z))
        return int(r.get("signal", 0))

    def waitForPlate(self, x: int, y: int, z: int, *,
                     powered: bool = True,
                     min_signal: int = 0,
                     timeout: float = 30.0,
                     poll_interval: float = 0.5) -> Optional[dict]:
        """
        Block until a pressure plate at (x,y,z) changes to the desired state.

        Parameters
        ----------
        x, y, z    : Coordinates of the pressure plate.
        powered    : True (default) — wait for activation (entity steps on).
                     False — wait for deactivation (entity steps off).
        min_signal : If > 0, also require event['signal'] >= min_signal.
                     Useful for weighted plates: wait until N entities are on it.
        timeout    : Maximum wait time in seconds.

        Returns
        -------
        The event dict when the state matches, or None on timeout.

        Event dict keys:
            timestamp, player (or "mob"/"item"/""), x, y, z,
            block (e.g. "minecraft:oak_pressure_plate"),
            type = "pressure_plate", powered (bool), signal (int 0-15)

        Examples
        --------
        # Wait for anyone to step on the plate:
        event = mc.waitForPlate(5, 64, 0)
        if event:
            mc.sendChat(f"Plate activated by: {event['player']}")

        # Wait for the plate to release (nobody on it):
        mc.waitForPlate(5, 64, 0, powered=False)

        # Wait for a weighted plate to reach signal >= 5:
        event = mc.waitForPlate(5, 64, 0, min_signal=5)
        """
        self.watchPressurePlate(x, y, z)
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getBlockEvents(
                x=x, y=y, z=z,
                block_type="pressure_plate",
                consume=True,
            )
            for e in events:
                if e["powered"] == powered:
                    if min_signal > 0 and e.get("signal", 0) < min_signal:
                        continue
                    return e
            time.sleep(poll_interval)
        return None

    def waitForPlayerPlate(self, player: str, x: int, y: int, z: int, *,
                           timeout: float = 30.0,
                           poll_interval: float = 0.5) -> Optional[dict]:
        """
        Block until the named player steps on the pressure plate at (x,y,z).
        Returns the event dict or None on timeout.

        Examples
        --------
        event = mc.waitForPlayerPlate("Steve", 5, 64, 0)
        if event:
            mc.sendChat("Steve stepped on the plate!")
        """
        self.watchPressurePlate(x, y, z)
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getBlockEvents(
                player=player, x=x, y=y, z=z,
                block_type="pressure_plate",
                consume=True,
            )
            powered = [e for e in events if e["powered"]]
            if powered:
                return powered[0]
            time.sleep(poll_interval)
        return None

    def waitForAnyPlate(self, coords: list, *,
                        timeout: float = 30.0,
                        poll_interval: float = 0.5) -> Optional[dict]:
        """
        Block until any pressure plate from the given list is activated.

        Parameters
        ----------
        coords : list of (x, y, z) tuples.

        Returns
        -------
        The event dict for the first plate that fires, or None on timeout.

        Examples
        --------
        plates = [(5,64,0), (10,64,5), (15,64,10)]
        for x, y, z in plates:
            mc.watchPressurePlate(x, y, z)
        event = mc.waitForAnyPlate(plates, timeout=60)
        if event:
            mc.sendChat(
                f"Plate at ({event['x']},{event['y']},{event['z']}) "
                f"activated! signal={event['signal']}"
            )
        """
        coord_set = {(int(cx), int(cy), int(cz)) for cx, cy, cz in coords}
        for cx, cy, cz in coord_set:
            self.watchPressurePlate(cx, cy, cz)
        deadline = time.time() + timeout
        while time.time() < deadline:
            all_events = self.getBlockEvents(
                block_type="pressure_plate", consume=False
            )
            for e in all_events:
                if (e["x"], e["y"], e["z"]) in coord_set and e["powered"]:
                    self.getBlockEvents(x=e["x"], y=e["y"], z=e["z"], consume=True)
                    return e
            time.sleep(poll_interval)
        return None

    def onPlatePowered(self, x: int, y: int, z: int,
                       callback: Callable[[dict], None], *,
                       on_release: Optional[Callable[[dict], None]] = None,
                       duration: float = 60.0,
                       poll_interval: float = 0.5):
        """
        Poll loop: call callback(event) when the plate activates.
        Optionally call on_release(event) when the plate deactivates.

        Parameters
        ----------
        x, y, z    : Coordinates of the pressure plate.
        callback   : Called when the plate is activated (powered=True).
        on_release : Called when the plate is deactivated (powered=False).
                     Pass None (default) to ignore deactivation events.
        duration   : How long to run the loop (seconds).

        Examples
        --------
        def on_step(e):
            mc.sendChat(
                f"{e['player']} на плите! сигнал={e['signal']}",
                color="green"
            )

        def on_off(e):
            mc.sendChat("Плита отпущена.", color="gray")

        mc.onPlatePowered(5, 64, 0, on_step, on_release=on_off, duration=120)
        """
        self.watchPressurePlate(x, y, z)
        deadline = time.time() + duration
        while time.time() < deadline:
            for e in self.getBlockEvents(
                x=x, y=y, z=z, block_type="pressure_plate", consume=True
            ):
                if e["powered"]:
                    callback(e)
                elif on_release is not None:
                    on_release(e)
            time.sleep(poll_interval)

    def watchPlates(self, callback: Callable[[dict], None], *,
                    coords: Optional[list] = None,
                    player: Optional[str] = None,
                    duration: float = 60.0,
                    poll_interval: float = 0.5):
        """
        Poll loop watching multiple pressure plates simultaneously.

        Parameters
        ----------
        callback   : Called with the event dict for every plate activation.
        coords     : List of (x,y,z) to watch. None = all known plates.
        player     : If set, only fire for this player.
        duration   : How long to run the loop.
        """
        if coords:
            for cx, cy, cz in coords:
                self.watchPressurePlate(cx, cy, cz)
            coord_set: Optional[set] = {(int(cx), int(cy), int(cz)) for cx, cy, cz in coords}
        else:
            coord_set = None

        deadline = time.time() + duration
        while time.time() < deadline:
            kwargs: dict = {"block_type": "pressure_plate", "consume": True}
            if player is not None:
                kwargs["player"] = player
            for e in self.getBlockEvents(**kwargs):
                if not e["powered"]:
                    continue
                if coord_set and (e["x"], e["y"], e["z"]) not in coord_set:
                    continue
                callback(e)
            time.sleep(poll_interval)

    # ══════════════════════════════════════════════════════════════════════════
    #  BLOCK BREAKS
    # ══════════════════════════════════════════════════════════════════════════

    def getBlockBreaks(self, *, player=None, x=None, y=None, z=None,
                       block=None, since=None, consume=True) -> list:
        kwargs: dict = {"consume": consume}
        if player is not None: kwargs["player"] = str(player)
        if x      is not None: kwargs["x"]      = int(x)
        if y      is not None: kwargs["y"]      = int(y)
        if z      is not None: kwargs["z"]      = int(z)
        if block  is not None: kwargs["block"]  = str(block)
        if since  is not None: kwargs["since"]  = int(since)
        return self._request("blockBreaks", **kwargs).get("events", [])

    def clearBlockBreaks(self):
        self._request("blockBreaksClear")

    def wasBlockBroken(self, x: int, y: int, z: int) -> bool:
        return len(self.getBlockBreaks(x=x, y=y, z=z, consume=True)) > 0

    def getBlockBreaker(self, x: int, y: int, z: int) -> Optional[str]:
        events = self.getBlockBreaks(x=x, y=y, z=z, consume=True)
        return events[0]["player"] if events else None

    def waitForBlockBreak(self, x: int, y: int, z: int, *,
                          block=None,
                          timeout: float = 60.0,
                          poll_interval: float = 0.5) -> Optional[dict]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            events = self.getBlockBreaks(x=x, y=y, z=z, block=block, consume=True)
            if events:
                return events[0]
            time.sleep(poll_interval)
        return None

    def waitForAnyBlockBreak(self, coords: list, *,
                             block=None,
                             timeout: float = 60.0,
                             poll_interval: float = 0.5) -> Optional[dict]:
        deadline  = time.time() + timeout
        coord_set = {(int(cx), int(cy), int(cz)) for cx, cy, cz in coords}
        while time.time() < deadline:
            all_events = self.getBlockBreaks(block=block, consume=False)
            for e in all_events:
                if (e["x"], e["y"], e["z"]) in coord_set:
                    self.getBlockBreaks(x=e["x"], y=e["y"], z=e["z"], consume=True)
                    return e
            time.sleep(poll_interval)
        return None

    def waitForAllBlocksBreak(self, coords: list, *,
                              block=None,
                              timeout: float = 300.0,
                              poll_interval: float = 0.5,
                              on_progress=None) -> bool:
        deadline     = time.time() + timeout
        total        = len(coords)
        remaining    = {(int(cx), int(cy), int(cz)) for cx, cy, cz in coords}
        broken_count = 0
        while time.time() < deadline and remaining:
            all_events = self.getBlockBreaks(block=block, consume=False)
            for e in all_events:
                key = (e["x"], e["y"], e["z"])
                if key in remaining:
                    remaining.discard(key)
                    self.getBlockBreaks(x=e["x"], y=e["y"], z=e["z"], consume=True)
                    broken_count += 1
                    if on_progress:
                        on_progress(broken_count, total, e)
            time.sleep(poll_interval)
        return len(remaining) == 0

    def watchBlockBreaks(self, callback: Callable[[dict], None], *,
                         player=None,
                         block=None,
                         duration: float = 60.0,
                         poll_interval: float = 0.5):
        deadline = time.time() + duration
        while time.time() < deadline:
            for e in self.getBlockBreaks(player=player, block=block, consume=True):
                callback(e)
            time.sleep(poll_interval)

    # ══════════════════════════════════════════════════════════════════════════
    #  GUIDES  (teacher API)
    # ══════════════════════════════════════════════════════════════════════════

    def listGuides(self) -> List[GuideMeta]:
        r = self._guide_request("list", method="GET")
        return [
            GuideMeta(
                id          = g["id"],
                title       = g.get("title", ""),
                author_name = g.get("authorName", ""),
                description = g.get("description", ""),
                updated_at  = g.get("updatedAt", 0),
            )
            for g in r.get("guides", [])
        ]

    def openGuide(self, player: str, guide_id: str):
        r = self._guide_request("open", method="POST",
                                body={"player": player, "guideId": guide_id})
        if r.get("status") == "error":
            raise GuideError(r.get("message", "Failed to open guide"))

    def shareGuide(self, guide_id: str, target_player: str, from_player: str = ""):
        r = self._guide_request("share", method="POST", body={
            "guideId":      guide_id,
            "targetPlayer": target_player,
            "fromPlayer":   from_player,
        })
        if r.get("status") == "error":
            raise GuideError(r.get("message", "Share failed"))

    def getStudentGuides(self, player: str) -> List[str]:
        r = self._guide_request("portfolio/get", method="GET", params={"player": player})
        return r.get("guideIds", [])

    def addGuideToPortfolio(self, player: str, guide_id: str):
        r = self._guide_request("portfolio/add", method="POST",
                                body={"player": player, "guideId": guide_id})
        if r.get("status") == "error":
            raise GuideError(r.get("message", "Could not add guide to portfolio"))

    def openGuideForAll(self, guide_id: str):
        for player in self.getPlayers():
            try:
                self.openGuide(player, guide_id)
            except GuideError as e:
                print(f"  [skip] {player}: {e}")

    def __repr__(self):
        return f"MinecraftAPI(url={self.base_url!r})"