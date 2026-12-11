#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${GHTRIAGE_GITHUB_TOKEN:-}" || -z "${GHTRIAGE_ALLOWED_REPOS:-}" ]]; then
  echo "Reminder: set GHTRIAGE_GITHUB_TOKEN and GHTRIAGE_ALLOWED_REPOS (see .env.example)." >&2
fi

exec npx @modelcontextprotocol/inspector uv run patchfort
