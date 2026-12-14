# Desktop operation and release procedure · 1.3.3

## Start and stop

Use a prepared interpreter with Tk, the web dependencies and cryptography
(`desktop` extra). Research additionally requires NumPy. The project ZIP
includes application code, static files, attributed examples and documentation.
It does not contain Python, a virtual environment, drivers or a package installer.

| Target | Entry point | Status |
|---|---|---|
| Windows x86-64 | Extract all files and double-click DepositRenewalLab.exe | Windows GUI subsystem, registered CPython 3.12 x64 |
| macOS arm64 or x86-64 | Extract the matching .app with executable permissions and open in Finder | Target, requires python3.12 or compatible python3 and Tk |
| Linux x86-64 or arm64 | Extract with execute permissions, launch run.sh or run install-menu.sh once for an application menu entry | Target, requires python3.12 or compatible python3 and Tk |

The Linux installer expands the absolute executable path in the bundled
`menu.desktop` template and sets `Terminal=false`. The Windows shim uses
.NET Framework and starts Python without a console. The control center supports
Turkish and English. OS publisher signing, Apple notarization and sandbox approval are
separate distribution tasks. Never bypass OS trust controls to run a package.

The native entry point opens a loopback Control Center. Only the owning process
can start or stop a second listener for the workspace. The center receives a
random capability through a URL fragment and immediately removes the fragment.
On Windows the default control surface runs in its own Chrome or Edge
application window. The launcher requests 932 × 696 pixels. Display scaling and
the desktop work area can affect final window bounds. Both the center and its
workspace tab use a dedicated Chromium profile in `app-browser` under the
application data directory with extensions and sync disabled. This profile is
separate from personal browsing data. Leave personal cookies and settings intact.
To change the theme use **Settings** or the workspace theme switch. When upgrading,
quit the earlier Control Center before starting the new executable. If a new tab is blocked,
choose **Open active workspace**. Keep the launcher open. Use **Stop service**
before switching configurations or backing up, then **Quit** to exit. After
three minutes without the heartbeat an idle controller closes. To use the
classic Tk controller directly, pass `--native` to the executable or select
the native launcher from Maintenance while the service is stopped.

**Workspace** contains a decision assistant, local finance tools and model settings.
**How to use** explains the workflow. English is the initial language. Select
TR in the launcher or switch under Settings. **Institution** offers a local API option and
profile, mapping and source imports. Port 0 selects a free port.
**Research** runs the bundled TCMB experiment or a pair of CSVs of at most
1 MiB each. Specify the series, last Friday and offset-aware cutoff.
**Cancel** stops the worker.
Save results as a new file. Latest-only results are retrospective.

## User files and backups

* Windows uses `%LOCALAPPDATA%\DepositRenewalLab`.
* macOS uses `~/Library/Application Support/DepositRenewalLab`.
* Linux uses `$XDG_DATA_HOME/deposit-renewal-lab` or
  the user's default XDG data directory if the variable is unset.

The launcher keeps decisions.sqlite3, profiles.json, mappings.json,
selection.json and sources.toml here. Use **İçe aktar** with the matching type
and the [examples](../examples). Profile and mapping imports append unique names.
Connection imports replace the allowlist after confirmation. Only load trusted
operator TOML with environment variable names. Never enter literal credentials.
Choose the registered source before starting. The dashboard will wait for
explicit read consent. The service remains local to a trusted single-user machine.
Do not expose it to untrusted users, proxies or port forwarding.

Stop any old CLI writer first. A legacy decision database in the hidden data folder of
the original source installation is copied on first persistent use if no new
store exists. For a moved installation start the upgraded source in the original
directory first or transfer the closed store using a consistent SQLite backup.
The standalone server still accepts `--db` and `--sources`.
For browser mappings, serve the upgraded UI at the original host **and port**
and use **Veri bağla → Eşlemeleri dışa aktar** in the original browser profile.
In the panel import that file as **Eşlemeler**. The launcher stores new mappings
outside browser storage. Keep both the old files and a private backup.

Stop the service and choose **Back up**. Backups live under `backups/<UTC>`.
They contain sensitive data in plaintext. Restrict OS access and manage retention.
For manual recovery close all writers, preserve the existing database and its
WAL/SHM sidecars together in a separate directory, and restore a verified backup
and its settings into a clean user directory. Never mix SQLite sidecars across
snapshots. Keep the previous working application available.

## Opt-in update

Only **Check updates** contacts
[GitHub latest release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)
for `canyrtcn/deposit-renewal-lab`. No token is used. Stable tags must be
`vMAJOR.MINOR.PATCH`. The [asset endpoint](https://docs.github.com/en/rest/releases/assets#get-a-release-asset)
supplies `lab-<os>-<arch>.json` and, only after confirmation, the matching ZIP.
Only approved HTTPS asset redirects are permitted. Missing GitHub SHA-256 digests,
incompatible targets and downgrade attempts fail closed.

The envelope contains a release object and an [Ed25519](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/)
signature over UTF-8 sorted compact JSON. The object binds repository, version,
platform, notes, ZIP size and digest, expanded bytes and each file hash.
The initial trusted installation supplies the public key in `deposit_renewal/release.pub`.
Verify that initial package through an independent trusted channel.
A local attacker able to replace that launcher or key is outside this trust boundary.

Staging, backup, rehearsal and installed versions share the user volume.
Space is checked twice for compressed and expanded bytes, file overhead,
three times the backup estimate and 8 MiB headroom. The original installation
volume is read-only during an update. If the estimate rises, check again before
approving. Only an additive, compatible schema is
supported. A verified SQLite backup and settings are copied for rehearsal.
The new interpreter opens only that copy. Counts, sampled decision hashes and
settings must match. The installed path passes a second health probe on a fresh backup copy
before the active marker changes atomically. Failure leaves the prior marker in place.
Live user files remain in place. An interrupted or corrupted installation
may require operator recovery. No automatic deletion of older versions or backups.
The initial native wrapper stays in place across compatible payload updates.

## Build locally

Use `python -B -m release_tools.build --local-sign --all --output dist/1.3.3`
on the signing Windows account with the .NET Framework C# compiler and the
prepared Python 3.12 environment. Choose a fresh output directory for every build.
The signing account retains a generated Ed25519 key with Windows user DPAPI
in the ignored local signing directory as `release.dpapi`. Keep it private and maintain secure recovery
for the signing account. A lost key requires a fresh trusted installation.
The build emits SHA256SUMS for the ZIPs and JSON manifests. Verify the full local set with `python -B -m release_tools.verify --artifacts dist/1.3.3`. For a source checkout without the private identity, build for the host with `python -B -m release_tools.build --output dist/runner-ci` in a separate disposable checkout. That command uses a temporary key. No private key goes in a ZIP. The CI mode uses disposable keys, never production trust.
Use a managed release identity and verify the public pin before external publication.
For each future release review the notes, bump both version fields, test and
approve the exact assets. Publishing and GitHub credentials are outside the tool.
