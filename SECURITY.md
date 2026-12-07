# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.2.x   | ✅ |
| < 0.2   | ❌ (contains known token-leak and duplicate-send bugs; upgrade) |

## Reporting a vulnerability

**Do not report vulnerabilities in public issues, discussions or pull requests.**
Use GitHub's
[Private Vulnerability Reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability):
open the **Security** tab of this repository and choose **Report a vulnerability**.

Please include the affected version, the impact, the steps to reproduce (a
minimal proof of concept helps) and, if you have one, a suggested fix. This is a
personal open-source project maintained on a best-effort basis: there is no
guaranteed response time. Confirmed issues are fixed in a new release and the
reporter is credited unless they ask not to be.

## Threat model

| Asset or risk | What the software does | What remains your responsibility |
|---|---|---|
| Bot token | Read from the environment or `.env` only. Redacted in `repr`, logs, tracebacks, error messages, the MCP `config` resource and the GUI. | Keep `.env` private; revoke a leaked token in @BotFather (**Revoke current token**). |
| Who can steer your program | Only messages from the configured chat are accepted. | In a group, every member of that chat can reply. Use a private chat for sensitive decisions. |
| An AI agent sending local files | `send_image` / `send_file` read any readable path unless `DEAR_AI_ALLOWED_ATTACHMENT_DIRS` is set. | Set the allow-list when an agent drives the MCP server. |
| Message content | Sent over HTTPS to the Telegram Bot API. Bot chats are **not** end-to-end encrypted. | Do not send secrets, personal data or regulated data through the chat. |
| Prompt injection | Replies are returned as plain text. The library never executes them. | Treat replies (and anything a chat member writes) as untrusted input to your agent. |
| Web GUI | Binds to `127.0.0.1`, rejects unknown `Host` headers (DNS rebinding), requires a custom header on state-changing requests (CSRF), and inserts all text as text, never as HTML. | The GUI has **no login**: do not expose it on a network. |
| MCP over HTTP | Binds to `127.0.0.1` by default. | The MCP HTTP transports have no authentication here: keep them on localhost or put them behind your own authenticated proxy. |

## Scope

This policy covers the code in this repository. Report vulnerabilities in
dependencies (see [`NOTICE`](NOTICE)) to their maintainers, and issues in
Telegram itself to Telegram.
