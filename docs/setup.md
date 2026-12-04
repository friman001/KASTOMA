# Configuration of the sanitized copy

Source code is included; this is not yet a verified distribution. Application modules were neither executed nor imported during preparation; only standalone static checks in `tests/` were run. Python 3.11.9 was observed on the source host. `requirements-observed.txt` records versions of the installed dependency closure, but is not a verified lockfile with artifact hashes. Installation in a clean environment has not been tested.

## Actual environment variables

Values are read from the process environment; there is no `.env` loader. `.env.example` is an empty template listing the names actually read by the code. `os.environ[...]` raises KeyError when a variable is missing; comprehensive validation of empty values, permissions, and paths is not yet implemented.

| Name | Purpose |
| --- | --- |
| TELEGRAM_BOT_TOKEN | Token for a separate test bot; do not copy the production token |
| KASTOMA_ADMIN_IDS | Comma-separated numeric Telegram administrator IDs; an empty value produces an empty set |
| KASTOMA_CHANNEL_USERNAME | Channel used for subscription checks, for example @your_test_channel |
| KASTOMA_BTC_ENGINE_PATH | Absolute path to a separately verified BTC engine |
| KASTOMA_TRX_ENGINE_PATH | Absolute path to a separately verified TRX engine, read by the runner |
| KASTOMA_TRX_ROOT | Shared external data directory for the runner and wrapper: jobs, done, tmp, history.jsonl, trx_found_keys.txt |
| KASTOMA_TRX_CONSOLE_PATH | Absolute path to this copy of TRX/trx_vanity_console.py; separate from the data directory |
| KASTOMA_DATA_DIR | Existing external wrapper directory: generated_keys.txt, state_snapshot.json, quota.json; configure access permissions separately |
| KASTOMA_LOGO_PATH | Path to a local image; the file is not supplied |
| KASTOMA_WELCOME_TG_FILE_ID | Optional, empty by default; the welcome video is currently disabled |
| KASTOMA_DONATE_BTC | Optional, empty by default; no donation address is supplied |

`KASTOMA_VAST_SSH_KEY_PATH`, `KASTOMA_VAST_CLI`, `KASTOMA_VAST_BINS_DIR`, and `KASTOMA_VAST_INSTANCE_FILE` are retained as optional interfaces of the existing module; they default to empty. The cloud BTC entry point in staging rejects execution before reading the instance file or using SSH. **Do not populate these variables at this stage.** This module's TRX path uses the shared TRX root and console path.

## Before an isolated run

Verify engine provenance and licenses (EXE files are not included), dependencies in a clean environment, directory permissions, a separate test bot/channel, and isolation from production data. The runner creates directories at import time, and the wrapper reads state; even importing them was therefore not used as a test here. Rotation of previously exposed credentials remains an unresolved external action.

Pyminizip is imported inside a try block during ZIP creation and is absent from the observed environment; the code falls back to pyzipper AES-256. Installing pyminizip is not required for that fallback path and was not done. No ZIP path was executed during this preparation.

The complete Telegram → queue → generation → independent key/address verification → delivery cycle requires a separately agreed test without funds. Production startup commands and assurances of functionality are not provided at this stage.
