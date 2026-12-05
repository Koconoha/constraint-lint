# Security Policy

## Supported Versions

Security fixes are provided for the latest minor release on the `main` branch.

| Version | Supported |
| --- | --- |
| `0.1.x` | Yes |

## Reporting a Vulnerability

`constraint-lint` is an offline static text linter with zero third-party runtime dependencies and makes no network requests.

If you discover a security issue (for example, a ReDoS pattern, path handling bug, or GitHub Action workflow injection risk):

1. Please do **not** open a public issue with exploit details.
2. Use GitHub's **Private Vulnerability Reporting** ("Security" tab -> "Report a vulnerability") on this repository.
3. Include a minimal reproduction input and the output of `constraint-lint --version`.

We aim to acknowledge reports within 72 hours and publish a fix promptly once verified.
