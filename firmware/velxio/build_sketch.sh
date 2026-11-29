#!/usr/bin/env bash
set -eu

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

printf '#include <Arduino.h>\n#include <esp_timer.h>\n\n'
cat "$here/../common/ghost_detector.h"
printf '\n'
sed '/^#include "ghost_detector\.h"$/d' "$here/../common/ghost_detector.c"
printf '\n'
cat "$here/adapter.inc"
