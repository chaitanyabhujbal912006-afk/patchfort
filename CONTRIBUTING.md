# Contributing to patchfort

Thank you for your interest in contributing to patchfort!

## Code of Conduct

Be respectful, constructive, and professional. We're building security-critical software.

## How to Contribute

### Reporting Bugs

**Security vulnerabilities**: See [SECURITY.md](SECURITY.md) for responsible disclosure.

**Other bugs**: Open a GitHub issue with:
- Clear description
- Steps to reproduce
- Expected vs actual behavior
- Environment (Python version, OS, MCP SDK version)
- Relevant logs (redacted!)

### Suggesting Features

Open a GitHub issue with:
- Use case description
- Proposed behavior
- Security implications
- Why existing features don't cover it

Consider adding to `docs/ROADMAP.md` if speculative.

## Development Setup

```bash
# Clone repository
git clone https://github.com/chaitanyabhujbal912006-afk/patchfort.git
cd patchfort

# Create virtual environment
uv venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install in development mode
uv pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your GitHub token and test repo
```

## Development Workflow

### Before Making Changes

1. Create a branch: `git checkout -b feature/your-feature`
2. Read [BUILD_SPEC.md](BUILD_SPEC.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
3. Check [docs/DECISIONS.md](docs/DECISIONS.md) for context

### Making Changes

1. **Follow the spec**: Changes must align with BUILD_SPEC.md security model
2. **Keep scope tight**: Focus on the specific issue or feature
3. **Write tests**: All new code must have tests (see Testing section)
4. **Run checks**: `make check` must pass before committing

### Code Style

- Follow PEP 8
- Use type hints (mypy --strict)
- Format with ruff
- Keep functions focused and testable
- Document security-relevant behavior

```bash
# Format code
make format

# Lint
make lint

# Type check
make typecheck
```

### Testing

**All tests must be offline** - no real GitHub API calls.

```bash
# Run tests
make test

# With coverage
make coverage
```

#### Test Guidelines

1. **Unit tests** for SDK-independent modules:
   - `tests/unit/test_*.py`
   - Mock external dependencies
   - Fast (<1s per test)

2. **Tool tests** for tool functions:
   - `tests/tools/test_*.py`
   - Use `respx` to mock GitHub API
   - Verify Guard integration
   - Check error handling

3. **Protocol tests** for end-to-end:
   - `tests/protocol/test_*.py`
   - Test through MCPServer interface
   - Verify stateless behavior

4. **Security tests**:
   - Injection signal detection
   - Handle tampering
   - Rate limit enforcement
   - Secret redaction
   - Delimiter breakout

#### Test Fixtures

- Use `tests/fixtures/` for static data
- `injection_corpus.json` for prompt injection tests
- `github/*.json` for recorded API response shapes
- Never include real tokens or sensitive data

### Commit Messages

Use conventional commits:

```
feat: Add HTTP transport support
fix: Prevent rate limit bypass via concurrent requests
docs: Update startup token validation steps
test: Add handle replay attack tests
refactor: Extract query builder to separate function
```

### Pull Requests

1. **One concern per PR**: Don't mix features, fixes, and refactoring
2. **Description**: Explain what, why, and any security implications
3. **Checklist**:
   - [ ] Tests added/updated
   - [ ] `make check` passes
   - [ ] Security controls still enforced
   - [ ] Documentation updated
   - [ ] CHANGELOG.md updated (for user-visible changes)

4. **Review**: Expect questions about security implications

## Security Considerations

### Design Principles

1. **Fail closed**: Reject on ambiguity
2. **Defense in depth**: Multiple layers (tiers, allowlist, handles, audit)
3. **Least privilege**: Minimal permissions needed
4. **Explicit is better**: No silent side effects
5. **Accountability**: Log everything (except secrets and content)

### Security-Sensitive Areas

Extra scrutiny for changes to:
- `guard.py` - The choke point
- `handles.py` - Cryptographic signatures
- `sanitize.py` - Injection defenses
- `allowlist.py` - Authorization boundary
- `comment_policy.py` - Spam/abuse prevention
- `audit.py` - Accountability trail

### Adding Tools

New tools must:
1. Go through `Guard.run`
2. Have a defined tier
3. Be documented in `docs/ARCHITECTURE.md`
4. Follow propose→commit for mutations
5. Sanitize all untrusted input
6. Never bypass the allowlist
7. Have comprehensive tests

### Adding Configuration

New config must:
1. Have a sensible secure default
2. Validate at startup (fail fast)
3. Never echo values in errors
4. Be documented in `.env.example` and README

## Documentation

Update documentation for:
- New features: README.md, relevant docs/
- Configuration changes: .env.example, README.md
- Architecture changes: docs/ARCHITECTURE.md
- Security changes: SECURITY.md, docs/THREAT_MODEL.md
- Design decisions: docs/DECISIONS.md

## Release Process

(For maintainers)

1. Update `__version__` in `src/patchfort/__init__.py`
2. Update CHANGELOG.md
3. Create release branch: `git checkout -b release/v0.2.0`
4. Commit version bump: `git commit -m "chore: Bump version to 0.2.0"`
5. Tag: `git tag -a v0.2.0 -m "Release v0.2.0"`
6. Push: `git push origin release/v0.2.0 --tags`
7. GitHub Actions builds and publishes to PyPI (via trusted publishing)
8. Create GitHub release with notes from CHANGELOG.md
9. Merge back to main

## Getting Help

- **Questions**: Open a discussion on GitHub
- **Bugs**: Open an issue
- **Security**: See SECURITY.md
- **Chat**: (TODO: Discord/Slack if community grows)

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

Thank you for helping make patchfort more secure and useful!
