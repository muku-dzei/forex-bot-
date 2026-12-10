# Setup and operations

## Requirements

- Windows 10/11 PC or Windows VPS with a supported Deriv MT5 terminal and a **demo account**.
- Python 3.11 or newer for CSV validation, monitor, and replay. No third-party Python package is required.
- MetaEditor installed with MT5 to compile the EA. This workspace did not include MetaEditor, so compilation must be completed on the target MT5 installation.

## Install the EA on Windows

1. Install MT5 from Deriv's official account/platform flow, open a demo account, and sign in inside MT5. Never provide broker credentials to this program.
2. In MT5 choose **File → Open Data Folder → MQL5 → Experts**. Copy `mt5/DerivNewsBot.mq5` there.
3. Open MetaEditor from MT5, compile `DerivNewsBot.mq5`, and resolve any errors against the MetaEditor build shipped with your terminal. The code is not broker-compiled in this repo.
4. In MT5 Market Watch, enable the desired symbols and open each **Specification**. Replace the example symbols with exact broker spellings. Check digits, point, tick size/value, contract size, lot minimum/step/maximum, trading sessions, stops/freeze levels, and execution/fill mode.
5. Attach the EA to one chart. Set `InpSymbols` to one to five exact names and supply complete per-symbol `InpDeviationBySymbol` and `InpMaxSpreadBySymbol` maps. Confirm the EA prints that it is in DEMO mode and is not halted.
6. Keep `InpRiskPercent=0.25`, `InpDailyLossLimitPercent=1.0`, `InpMaxConsecutiveLosses=3`, `InpMaxOpenPositions=1`, and `InpMinDelaySeconds>=30` for initial demo verification. Set `InpEstimatedCommissionPerLot` to the verified round-trip commission in account currency; use zero only if the demo account is confirmed commission-free. The EA refuses to initialize while this value is negative. These are caps/defaults, not safe-profit settings.
7. Review and prepare a licensed, manually mapped calendar CSV with a current `source_updated_utc` using [the research data schema](RESEARCH.md). Import it through the monitor, which validates and normalizes both timestamps. Never use the illustrative sample row as a real trade signal.

## Run the optional local monitor

Open PowerShell in the repository root. Find MT5's common files folder from its data folder location (typically the terminal's shared `Terminal\Common\Files` directory). Keep the config and calendar export in a user data folder outside Git.

```powershell
$env:NEWSBOT_MT5_COMMON_FILES = 'C:\Users\<you>\AppData\Roaming\MetaQuotes\Terminal\Common\Files'
$env:NEWSBOT_DATA_DIR = 'C:\Users\<you>\.deriv-newsbot'
$env:NEWSBOT_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
python -m newsbot.dashboard
```

Open `http://127.0.0.1:8765`. Enter the token in the page. The monitor binds only to loopback, authenticates API calls, and supports status, persistent pause/resume, CSV validation/import, and demo configuration publishing. Saving configuration writes to Common/Files; restart the EA and verify the loaded instruments and limits in MT5. Pause works only when the service and terminal point at the same Common/Files folder. The page polls for status and can show browser notifications for paused/halted states if the browser grants notification permission; MT5 journal and terminal logs remain the primary evidence.

Do not expose the monitor directly to the public internet. For remote use, put it behind an operator-managed TLS reverse proxy with strong authentication, firewall/VPN restrictions, request logging, and limited access. See [SECURITY.md](SECURITY.md).

## VPS and availability

Install the official MT5 Windows terminal on a Windows VPS, sign in to a demo account, copy/compile/attach the EA as above, and confirm the terminal stays logged in after reconnect/reboot. Use the same Common/Files path for EA, calendar, pause flag, heartbeat, and journal. Configure OS updates, restart policy, disk capacity, backups, and an alert path. The EA halts on several execution/data faults but is not a managed service and does not guarantee uptime. Verify behavior after sleep, disconnect, terminal restart, and VPS reboot before relying on it.

## macOS and mobile

Deriv/MetaTrader Mac availability and feature behavior can change. Native/compatibility packages may differ from Windows and EA compilation or execution may fail; this project has not been tested on macOS. A Windows VM or Windows VPS accessed from Mac is a separate deployment to maintain. Android and iPhone MT5 clients can monitor and manage an account, but Deriv documents that EAs run only in desktop MT5 and do not work in mobile or web terminals ([Deriv EA terms](https://docs.deriv.com/tnc/trading-terms.pdf#page=12), [MetaTrader mobile help](https://www.metatrader5.com/en/terminal/help/mobile_trading)). The monitor page is responsive, but remote access must use TLS and the security controls above.

## Pause, halt, update, backup, uninstall

- **Pause:** use the monitor or create `newsbot.pause` in MT5 Common/Files. It persists until removed. The EA stops opening trades; it does not automatically close existing positions.
- **Risk halt:** `newsbot.halt` persists after a critical event. Inspect the position/account and logs, fix the cause, then deliberately remove the file and clear the stored loss/reject counters through `InpResetPersistentHalt=true` at startup. Set it back to `false` immediately afterward. That reset clears the halt, loss streak, and reject count. Do not reset blindly. The daily equity baseline is captured on the EA's first initialization for each broker-server day and then persisted; attaching after losses earlier that day cannot recover those prior losses.
- **Update:** pause first, check for open positions, back up the `.mq5`, inputs, event mappings and data, replace/compile the EA, inspect diffs, and repeat demo checks.
- **Back up:** preserve the EA source, exact inputs, licensed calendar exports (where the license permits), journal, terminal logs, and config outside the repository. Do not back up/share authentication tokens in source control.
- **Uninstall:** remove the EA from the chart and Experts folder; stop the monitor; archive needed logs/config; remove its pause/halt/heartbeat/event files and the account/magic Global Variables only after reviewing state.

## Automated checks

From the repository root:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q newsbot tests
```

To report metrics from a frozen closed-trade ledger:

```powershell
python -m newsbot.replay .\data\untouched_oos.csv --starting-equity 10000 --pessimistic-slippage-per-lot 8 --dataset-label untouched-oos-2026
```

For the event/price M1 replay, use the documented event, bid/ask bar, and exact contract-spec inputs in [RESEARCH.md](RESEARCH.md). Do not use the placeholder contract values in `config/research_specs.example.json` as Deriv specifications.

These verify Python logic only. They do not compile MQL5, connect to Deriv, validate calendar data rights, or establish strategy performance.
