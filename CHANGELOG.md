# Changelog

Все значимые изменения в проекте документируются в этом файле.

Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
версионирование — [Semantic Versioning](https://semver.org/lang/ru/).

## [0.1.3] - 2026-12-10

### Added

- `mc.chat()` — фоновый слушатель чата (`ChatListener`).
- `chat.read(prompt, timeout=30)` — блокирующее чтение как `input()`.
- `chat.wait(player=..., contains=..., pattern=...)` — параллельные ожидания
  разных сообщений через `ChatFuture.get(timeout)`.
- `chat.on_message(callback, ...)` — обработчик в фоновом потоке.
- `chat.stop()`, контекстный менеджер `with mc.chat() as chat`.
- Тесты `tests/test_chat_listener.py` (без запуска Minecraft).

## [0.1.0] - 2026-09-11

### Added

- Первый релиз: базовая структура пакета `pycraftide_lib`.
- Точка входа CLI `pycraftide`.
- CI (GitHub Actions): тесты на Python 3.9–3.13 и автопубликация в PyPI.
