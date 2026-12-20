# Human-Required Tasks for patchfort

This document lists tasks that require human intervention and cannot be automated by the implementing agent.

## PyPI Publishing Setup

### 1. Create PyPI Project
- [ ] Create account on https://pypi.org if you don't have one
- [ ] Register the `patchfort` package name on PyPI
- [ ] Note: Package name should match the distribution name in `pyproject.toml`

### 2. Configure Trusted Publishing (Recommended)
- [ ] Go to PyPI project settings for `patchfort`
- [ ] Add GitHub Actions as a trusted publisher:
  - **Owner**: Your GitHub username/organization
  - **Repository**: `patchfort`
  - **Workflow**: `.github/workflows/release.yml`
  - **Environment**: `release` (optional but recommended)
- [ ] This enables keyless publishing from GitHub Actions without API tokens

### 3. Alternative: Create API Token (If Not Using Trusted Publishing)
- [ ] Generate a PyPI API token at https://pypi.org/manage/account/token/
- [ ] Scope: Limit to the `patchfort` project only
- [ ] Add as GitHub repository secret:
  - Secret name: `PYPI_API_TOKEN`
  - Value: Your PyPI token (starts with `pypi-`)

## GitHub App Creation (Optional - For Enhanced Authentication)

### 1. Create GitHub App
- [ ] Go to GitHub Settings → Developer settings → GitHub Apps → New GitHub App
- [ ] Configure:
  - **Name**: `patchfort` (or your preferred name)
  - **Homepage URL**: Repository URL
  - **Webhook**: Uncheck "Active" (not needed for this use case)
  
### 2. Set Permissions
- [ ] Repository permissions:
  - **Issues**: Read & write (for `triage` and `write` tiers)
  - **Pull requests**: Read & write
  - **Metadata**: Read-only (automatically selected)

### 3. Installation
- [ ] After creation, install the app on your account/organization
- [ ] Generate a private key and store securely
- [ ] Note: Implementation may require SDK for GitHub App authentication

## Demo and Documentation

### 1. Record Demo GIF
- [ ] Install and configure the MCP server locally
- [ ] Use an MCP client (Claude Desktop, etc.) to demonstrate:
  - Listing issues in an allowed repository
  - Searching for issues with filters
  - Proposing label changes (if `triage` tier enabled)
  - Applying the proposed changes
  - Posting a comment (if `write` tier enabled)
- [ ] Record using a tool like:
  - **asciinema** for terminal recordings
  - **LICEcap** or **ScreenToGif** for animated GIFs
  - **OBS Studio** for video
- [ ] Save as `docs/demo.gif` or link in README.md

### 2. Create Demo Transcript
- [ ] Run through the smoke test scenarios (see `docs/SMOKE_TEST.md`)
- [ ] Copy the actual conversation with the MCP client
- [ ] Save sanitized version (remove real tokens) to `docs/demo-transcript.md`

## Live Testing

### 1. Generate Test Token
- [ ] Go to GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens
- [ ] Create a new fine-grained token with:
  - **Repository access**: Select specific test repositories
  - **Permissions**:
    - Issues: Read-only (for `read` tier test)
    - Issues: Read & write (for `triage` tier test)
    - Pull requests: Read-only or Read & write
  - **Expiration**: Set appropriate expiration
- [ ] **NEVER commit this token to the repository**

### 2. Run Smoke Tests
- [ ] Follow instructions in `docs/SMOKE_TEST.md`
- [ ] Test with `read` tier only configuration
- [ ] Test with `triage` tier enabled
- [ ] Test with `write` tier enabled
- [ ] Verify all security controls (allowlist, rate limiting, handle expiry)
- [ ] Test error handling (bad token, disallowed repo, expired handle)

### 3. Test in Real MCP Client
- [ ] Configure server in Claude Desktop or another MCP client
- [ ] Add server configuration (stdio mode):
  ```json
  {
    "mcpServers": {
      "patchfort": {
        "command": "uv",
        "args": ["run", "patchfort"],
        "env": {
          "GHTRIAGE_GITHUB_TOKEN": "your-token-here",
          "GHTRIAGE_TIERS": "read,triage",
          "GHTRIAGE_ALLOWED_REPOS": "owner/repo"
        }
      }
    }
  }
  ```
- [ ] Verify tools appear in client
- [ ] Test actual triage workflows

## Security Review

### 1. Third-Party Security Audit (Optional but Recommended)
- [ ] Consider hiring a security firm to audit the codebase
- [ ] Focus areas:
  - Prompt injection defenses
  - Handle cryptography
  - Input validation
  - Secret handling

### 2. Bug Bounty Program (Optional)
- [ ] Set up responsible disclosure policy in `SECURITY.md`
- [ ] Consider bug bounty platform (HackerOne, Bugcrowd, etc.)
- [ ] Define scope and rewards

## Production Deployment (HTTP Mode)

### 1. Set Up Reverse Proxy with TLS
- [ ] Configure nginx/Caddy/Traefik with:
  - Valid TLS certificate (Let's Encrypt recommended)
  - Proxy to `http://127.0.0.1:8080`
  - Request size limits
  - Rate limiting (defense in depth)
  
### 2. Generate Bearer Tokens
```bash
# Generate secure bearer token (64 chars):
openssl rand -hex 32
```
- [ ] Store in secure secret management system
- [ ] Add to server environment as `GHTRIAGE_HTTP_BEARER_TOKENS`
- [ ] Distribute to authorized clients securely

### 3. Generate Handle Secret
```bash
# Generate handle secret (64 chars):
openssl rand -hex 32
```
- [ ] Store in secure secret management system
- [ ] Add to server environment as `GHTRIAGE_HANDLE_SECRET`
- [ ] **Never commit to repository or logs**

### 4. Set Up Persistent Handle Store (Multi-Instance)
- [ ] Choose shared storage location for SQLite database
- [ ] Set `GHTRIAGE_HANDLE_STORE_PATH` to shared volume path
- [ ] Ensure all instances can access the same file
- [ ] Set up backups for the SQLite file

### 5. Monitoring and Alerting
- [ ] Set up log aggregation (read from audit log)
- [ ] Configure alerts for:
  - High rate of denied requests
  - Injection signal detections
  - Error rate spikes
  - Rate limit hits
- [ ] Monitor GitHub API rate limit consumption

## Repository & CI Hardening

- [x] Pin GitHub Actions in `.github/workflows/ci.yml` and `.github/workflows/release.yml` to full commit SHAs
- [x] Pin `python:3.11-slim` base image in `Dockerfile` by digest
- [ ] Configure GitHub repository settings: branch protection on `main`, secret scanning, push protection, and Dependabot alerts
- [ ] Verify GHCR package visibility and set a real security disclosure email in `SECURITY.md`
- [ ] Enable GitHub private vulnerability reporting for the repository and verify the link in `SECURITY.md`
- [ ] Build and smoke-test the container on a machine with Docker installed

## Post-Release

### 1. Announce Release
- [ ] Post on relevant communities (if appropriate)
- [ ] Update project website/documentation
- [ ] Create GitHub release with changelog

### 2. Monitor Issues
- [ ] Watch repository for bug reports
- [ ] Respond to security disclosures promptly
- [ ] Triage and prioritize issues

### 3. Maintenance
- [ ] Keep dependencies updated (Dependabot PRs)
- [ ] Review and merge security patches promptly
- [ ] Update for new MCP spec revisions as needed
- [ ] Update for GitHub API changes

---

**Note**: This checklist should be reviewed and updated as the project evolves. Mark items complete with `[x]` as you finish them.
