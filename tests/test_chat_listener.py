"""Tests for the background chat listener (no Minecraft needed)."""

import threading
import time

import pytest

from pycraftide_lib.craftcode_api import ChatEvent, ChatListener


class FakeAPI:
    """Minimal stand-in for MinecraftAPI."""

    def __init__(self):
        self.lock = threading.Lock()
        self.events = []
        self.sent = []

    def push(self, player, message, category="player"):
        with self.lock:
            self.events.append(ChatEvent(
                timestamp=int(time.time() * 1000),
                category=category,
                player=player,
                message=message,
                raw_message=message,
                command="",
                source=player or "Server",
            ))

    def getChatEvents(self, **kwargs):
        with self.lock:
            events, self.events = self.events, []
        return events

    def sendChat(self, message, **kwargs):
        self.sent.append(message)


def wait_until(predicate, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def chat(api):
    listener = ChatListener(api, poll_interval=0.02)
    yield listener
    listener.stop()


def test_read_works_like_input(api, chat):
    api.push("Steve", "привет")
    assert chat.read("Напишите сообщение", timeout=2) == "привет"
    assert api.sent == ["Напишите сообщение"]


def test_two_waiters_get_different_messages(api, chat):
    steve = chat.wait(player="Steve")
    alex = chat.wait(player="Alex", contains="да")

    api.push("Alex", "ну да, согласен")
    api.push("Steve", "я тут")

    assert steve.get(timeout=2).message == "я тут"
    assert alex.get(timeout=2).message == "ну да, согласен"


def test_waiters_do_not_block_other_work(api, chat):
    future = chat.wait(player="Steve")
    start = time.time()
    api.push("Steve", "готово")
    assert future.get(timeout=2).message == "готово"
    assert time.time() - start < 2


def test_read_timeout_returns_none(api, chat):
    start = time.time()
    assert chat.read(timeout=0.2) is None
    assert time.time() - start < 1.5


def test_read_filters_by_player(api, chat):
    api.push("Alex", "чужое")
    api.push("Steve", "моё")
    assert chat.read(player="Steve", timeout=2) == "моё"


def test_unmatched_message_is_kept_for_later_read(api, chat):
    chat.wait(contains="никогда")
    api.push("Steve", "обычное сообщение")
    assert wait_until(lambda: len(chat._inbox) == 1)
    assert chat.read(player="Steve", timeout=2) == "обычное сообщение"


def test_on_message_callback(api, chat):
    seen = []
    chat.on_message(seen.append, contains="дом")
    api.push("Steve", "хочу дом")
    api.push("Steve", "просто текст")
    assert wait_until(lambda: len(seen) == 1)
    assert seen[0].message == "хочу дом"


def test_pattern_filter(api, chat):
    future = chat.wait(pattern=r"\d+ алмаз")
    api.push("Steve", "у меня 12 алмазов")
    event = future.get(timeout=2)
    assert event is not None and event.message == "у меня 12 алмазов"


def test_stop_cancels_waits_and_stops_thread(api):
    listener = ChatListener(api, poll_interval=0.02)
    future = listener.wait(player="Steve")
    listener.stop()
    assert not listener.running
    assert future.get(timeout=0.5) is None
    assert future.cancelled


def test_context_manager(api):
    with ChatListener(api, poll_interval=0.02) as listener:
        assert listener.running
    assert not listener.running
