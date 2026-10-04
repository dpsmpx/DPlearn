#!/bin/bash
# Проверки репозитория: tools/check/run.sh [static|full] [--verbose]
#   static — текст, секреты, ссылки, решения, TODO, трассировка, промпты, данные (секунды);
#   full   — то же и тесты ядра со сценариями (перед коммитом в ядро, перед вливанием).
# Подробности — tools/check/check.py и docs/PROCESS.md, «Проверки».
set -euo pipefail
exec python3 -X utf8 "$(dirname "$0")/check.py" "$@"
