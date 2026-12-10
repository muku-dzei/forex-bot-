# Security and deployment boundaries

- The EA is deliberately demo-only and stops if MT5 reports a non-demo account. There is no live-mode toggle or credential field. Do not patch around this gate.
- Never place account passwords, investor passwords, API keys, monitor tokens, or personal account data in source, issue logs, sample files, or commits. The EA uses the signed-in terminal session and never reads credentials.
- The monitor binds to loopback, requires a random token of at least 32 characters, uses constant-time token comparison, limits JSON request size, and has no trade-submission route. Its configuration endpoint writes only a local snapshot. The browser token is held in page memory for the current tab.
- The local monitor uses plain HTTP on loopback. Never expose that listener directly. Remote use requires a TLS reverse proxy, VPN/firewall allowlist, strong authentication, least privilege, audit logging, and review of proxy headers and request limits.
- Protect MT5 Common/Files, logs, backups, and the user's calendar exports with OS permissions and disk encryption where available. The pause file is an operational control, not a security boundary against a local user who can edit files.
- Treat imported calendar rows and all broker responses as untrusted. The EA validates schema, event age, mapping and prices; missing data causes a skip. Avoid copying provider data beyond its license.
- The MQL5 EA is client-side code and can be inspected or reverse engineered. This project does not claim otherwise. No proprietary server-side strategy service is implemented.
- Keep OS, MT5, Python and network controls updated. Review third-party VPS access and backups; no Docker or server deployment is required for the local monitor.
