# Security Policy

## Reporting a vulnerability

Please report security issues privately, not in a public issue:

- Use GitHub's private vulnerability reporting on this repository
  (Security tab → "Report a vulnerability"), or
- Email the maintainer at heyitsnitish001@gmail.com with subject
  `oss-pulse security`.

You should receive an acknowledgement within 7 days. Please include steps to
reproduce and the impact you believe the issue has. We will credit reporters
in the changelog unless you prefer to stay anonymous.

## Scope and design notes

- OSS Pulse is read-only: it never writes to GitHub.
- A `GITHUB_TOKEN` is optional, read from the environment, sent only to
  `api.github.com`, and never logged, cached, or included in reports.
- Reports escape repository-controlled text (descriptions, names) before
  embedding it in HTML.
- The on-disk cache stores public API responses only.

## Supported versions

The latest release on `main` is supported with security fixes.
