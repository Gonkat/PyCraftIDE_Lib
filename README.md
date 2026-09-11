# PyCraftIDE_Lib

Core library for **PyCraftIDE**.

## Установка

```bash
pip install pycraftide-lib
```

Для разработки (из клона репозитория):

```bash
git clone https://github.com/<your-github-username>/PyCraftIDE_Lib.git
cd PyCraftIDE_Lib
pip install -e .[test]
```

## Использование

```python
import pycraftide_lib

pycraftide_lib.main()
```

## Разработка

Запуск тестов и линтера через [nox](https://nox.thea.codes/):

```bash
pip install nox
python -m nox -s tests   # тесты на всех поддерживаемых версиях Python
python -m nox -s lint    # линт
```

## Лицензия

Проект распространяется под лицензией MIT — см. [LICENSE.txt](LICENSE.txt).
