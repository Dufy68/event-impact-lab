#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -f deepseek.local.json ] || [ -n "${DEEPSEEK_API_KEY:-}" ]; then
  exec python3 deepseek.py serve
fi
exec python3 server.py
