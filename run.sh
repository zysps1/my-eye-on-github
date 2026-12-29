#!/bin/bash
# 采集一次并打开网页
set -euo pipefail
cd "$(dirname "$0")"
python3 collect.py "$@"
echo "打开网页：$(pwd)/web/index.html"
if [ "${NO_OPEN:-0}" != "1" ] && command -v open >/dev/null 2>&1; then
  open web/index.html
fi
