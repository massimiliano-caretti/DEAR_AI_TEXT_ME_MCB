# Security Policy

## Supported versions

This project is in early development. Security fixes are applied to the latest
released version only.

| Version | Supported          |
| ------- | ------------------ |
| 0.1.x   | :white_check_mark: |
| < 0.1   | :x:                |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues,
discussions, or pull requests.**

Instead, report them privately using GitHub's built-in
**[Private Vulnerability Reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)**:

1. Go to the **Security** tab of this repository.
2. Click **Report a vulnerability**.
3. Fill in the form with as much detail as possible.

Please include, where applicable:

- a description of the issue and its potential impact,
- the steps to reproduce it (a minimal proof of concept helps a lot),
- the affected version(s),
- any suggested remediation.

You can expect an initial acknowledgement within a reasonable time frame. Once
the issue is confirmed and fixed, a new release will be published and the
reporter credited, unless anonymity is requested.

## Handling your own credentials

This library never stores or transmits your credentials anywhere other than to
the messaging backend you configure (e.g. the official Telegram Bot API).
Nevertheless, protecting your bot token is **your** responsibility:

- Keep the token in a local, git-ignored `.env` file — never in source code.
- If a token is ever exposed, revoke it immediately via `@BotFather`
  (**Revoke current token**) and generate a new one.
- Restrict inbound handling to your own chat id (this library does so by
  default).

## Scope

This policy covers the source code in this repository. Vulnerabilities in
third-party dependencies (see [`NOTICE`](NOTICE)) should be reported to their
respective maintainers.
