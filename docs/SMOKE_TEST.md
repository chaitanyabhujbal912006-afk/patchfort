# Smoke Test (manual, human)

1. Set env vars from `.env.example` with a real fine-grained token and a throwaway repo.
2. Run `make run-stdio`, connect via MCP Inspector.
3. List tools — only read tools with default config.
4. Run `get_issue` on a test issue; verify wrapping and signals.
5. Enable triage tier; propose_labels → apply_labels with confirmation.
6. Verify handle replay returns HANDLE_REPLAYED.