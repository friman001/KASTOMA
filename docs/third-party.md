# Версии и лицензии фактически установленного окружения

2026-12-04 прочитаны importlib.metadata и **license-файлы установленных dist-info**, не upstream master. Интерпретатор Python 3.11.9. Проверялись непосредственные зависимости кода и активное базовое транзитивное замыкание для этого Python; runtime-import tracing не выполнялся. Хеши license-файлов, точные metadata requirements и версии: [dependency-evidence.json](dependency-evidence.json). Это не доказательство происхождения wheel или отсутствия локальных модификаций.

| Пакет | Версия | Лицензионное свидетельство установленной версии |
| --- | --- | --- |
| python-telegram-bot | 22.8 | Metadata LGPL-3.0-only; LICENSE.lesser — LGPL v3; LICENSE — GPL v3, включённый LGPL; LICENSE.dual прямо допускает выбор GPLv3/LGPLv3. Наличие GPL-текста не отменяет LGPL metadata |
| pyzipper | 0.4.0 | MIT, плюс LICENSE.python для заимствованного Python zipfile (содержит исторические Python notices) |
| pycryptodomex | 3.24.1 | LICENSE.rst: public-domain PyCrypto code и BSD-2-Clause contributions |
| httpx | 0.28.1 | BSD-3-Clause |
| httpcore | 1.0.9 | BSD-3-Clause |
| anyio | 4.13.0 | MIT |
| certifi | 2026.4.22 | MPL-2.0, notice модифицированного Mozilla CA bundle |
| idna | 3.13 | BSD-3-Clause |
| typing_extensions | 4.15.0 | PSF-2.0, приложенные Python notices |
| h11 | 0.16.0 | MIT |

`pyminizip` **не установлен** в проверенном окружении: точной установленной версии не существует. Импорт в функции ZIP защищён try/except с fallback на pyzipper. Поэтому пакет не включён в observed requirements; classifier PyPI не используется как лицензия выдуманной установленной версии.

## Не поставляемые компоненты

- VanitySearch.exe: точный релиз, сборка, модификации и происхождение не установлены. Возможный upstream JeanLucPons/VanitySearch использует GPL v3; это **не аттестация имеющегося EXE**.
- oclvanitygen++.exe: те же ограничения; возможный upstream 10gic/vanitygen-plusplus использует AGPL v3.
- Облачный бинарник, медиа, credentials, данные и бинарные пакеты не копировались.
- Python runtime не распространяется этой папкой; наблюдаемая версия не означает воспроизводимую среду.

Лицензия собственных трёх модулей не назначена: подтвердить авторство, сторонние фрагменты и право публикации у владельца. Для выпуска нужны проверенные wheel/sdist hashes и provenance, clean-install, оценка GPL/AGPL/LGPL обязательств, соответствующие исходники и notices при распространении. Наличие отдельных процессов не является юридическим заключением о совместимости лицензий.

## Граница публикации

Сторонние библиотеки, их исходники и бинарники здесь не vendored; таблица и manifest сохраняют имеющиеся лицензионные сведения и хеши notices, но не заменяют сами лицензии поставляемых отдельно пакетов. Ни один имеющийся license-файл в staging не удалялся. Разрешение владельца на публикацию получено; отдельная проверка авторства фрагментов остаётся незавершённой. Исходный wrapper также ссылается на venomous0x/vanitygen-plusplus; расхождение с возможным upstream выше подчёркивает, что точное происхождение EXE не установлено.
