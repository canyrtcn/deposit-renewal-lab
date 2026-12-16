[Türkçe](README.tr.md) · English

# Deposit Renewal Lab

![Version 1.3.3](docs/assets/badge-version.svg) ![Python 3.12+](docs/assets/badge-python.svg) ![Apache-2.0 license](docs/assets/badge-license.svg) ![Windows portable x64](docs/assets/badge-windows.svg)

> [!WARNING]
> **Experimental software under active development.** Results can be incomplete or wrong. Independently verify the data, publication times, assumptions, limits and calculations before any real treasury or financial decision. Never rely on a recommendation or AI response alone.

**What does it cost to avoid a funding shortfall?** Compare TRY deposit renewal offers for one term. Find the cheapest offer the desk can fund today, see which offers survive a withdrawal shock and put a price on the difference. Core calculations run locally without an AI account.

[Release notes](CHANGELOG.md) · [Desktop setup](docs/desktop.md) · [Method](docs/method.md) · [Architecture](docs/architecture.md) · [Türkçe](README.tr.md)

![English workspace with the 38% base offer, 40% protected offer and 56% break-even replacement rate](docs/assets/workspace.png)

## Release and downloads

**[Download version 1.3.3](https://github.com/canyrtcn/deposit-renewal-lab/releases/tag/v1.3.3)** · [Verification guide](CHANGELOG.md) · [SHA-256 checksums](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/SHA256SUMS)

Choose your operating system and processor. The launchers use your installed Python interpreter. Archives exclude Python and its dependencies.

| System | Archive | Start after extracting the entire ZIP |
|---|---|---|
| Windows x64 | [lab-windows-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-windows-x86_64.zip) | Double-click `DepositRenewalLab.exe` |
| macOS Apple silicon / Intel | [lab-macos-arm64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-macos-arm64.zip) / [lab-macos-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-macos-x86_64.zip) | Open `Deposit Renewal Lab.app` |
| Linux x64 / ARM64 | [lab-linux-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-linux-x86_64.zip) / [lab-linux-arm64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-linux-arm64.zip) | Run `./run.sh` or install the menu entry with `./install-menu.sh` |

Compare the ZIP hash to `SHA256SUMS` from a trusted source **before** opening it. Each archive has a matching Ed25519-signed JSON manifest. The Windows launcher opens a local Control Center. macOS and Linux require executable permissions on the launcher scripts.

## Quick start

Keep the extracted folder intact. Use a browser and a desktop session, with Tk for the classic window. Choose one setup below.

### Windows

**Portable EXE.** With registered CPython 3.12 x64 and the dependencies already installed, just open the EXE. For first-time setup on a writable Python installation, run these commands in PowerShell from the extracted folder. The EXE uses registered Python and ignores packages installed only in the user site. Use the isolated source setup below if needed.

```powershell
py -3.12 -m pip install ".[web,desktop,research,ai]"
.\DepositRenewalLab.exe --self-test
.\DepositRenewalLab.exe
```

**From source.** Open PowerShell in the project folder. No activation or change to script execution policy is needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[web,desktop,research,ai]"
.\.venv\Scripts\python.exe -I -B -X utf8 start.py
```

### macOS and Linux

**From source on either system.** In the directory containing `start.py`, run the following with Python 3.12 or later. On Linux, install your distribution's `venv` support if missing. If you use a newer supported Python version, replace `python3.12` with its executable name.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install ".[web,desktop,research,ai]"
.venv/bin/python -I -B -X utf8 start.py
```

**Packaged launchers** need a compatible Python with those extras on the launcher's search path. On macOS the source files are inside the app's `Contents/Resources` directory. On Linux retain executable permissions on the scripts. See [desktop requirements](docs/desktop.md).

### With uv on any platform

If you have `uv`, this one command from the source root manages a project environment and launches the app.

```sh
uv run --python 3.12 --extra web --extra desktop --extra research --extra ai python -I -B -X utf8 start.py
```

Choose **Open workspace** and keep the Control Center open. Start with the sample and switch languages or themes in **Settings**. For a check without opening a window, add `--self-test` after `start.py`.

## A 32-day decision

A synthetic treasury book has **TRY 100 million** maturing on 14 December 2026. The desk can borrow up to TRY 25 million at 45% per year. Policy requires at least 75% renewal. The joint stress reduces each renewal assumption by ten percentage points and cuts capacity to TRY 20 million.

![Renewal, replacement, remaining liquidity and shortfalls in the three-offer example](docs/assets/decision-en.svg)

| Offer | Base renewal | Replacement needed | Base term interest | Joint stress |
|---|---:|---:|---:|---|
| 35% | 60% | TRY 40m | Unfunded | TRY 30m short |
| 38% | 80% | TRY 20m | TRY 3,454,246.58 | TRY 10m short |
| 40% | 90% | TRY 10m | TRY 3,550,684.93 | Fully funded |

**38%** wins in the base case. **40%** is the only offer that also passes the joint stress. Its additional interest cost, the protection premium, is **TRY 96,438.36**. The engine prorates the exact annual cost difference, (40,500,000 − 39,400,000) × 32 / 365. Subtracting the two displayed amounts would give one kuruş less.

The protection premium measures additional base-case interest, not the size of a possible liquidity shortfall.

### How the engine decides

1. **Renewal.** Multiply each group's principal by its assumed renewal share. Sum the amounts to get retained principal `R`. For total principal `P`, replacement need is `N = P − R`.
2. **Liquidity.** Usable capacity `K` is the lower of policy capacity and available funding. The unfunded gap is `max(0, N − K)`. Unused capacity, the liquidity buffer in this view, is `max(0, K − N)`. At 38% the base buffer is TRY 5m.
3. **Eligibility.** Check the permitted rate grid, minimum renewal and funding availability in the base case and every required stress. Missing required assumptions stop the comparison. An unfunded offer has no full-funding price.
4. **Cost.** With annual simple offer rate `r`, replacement rate `f` and actual days `d`, interest is `(R × r + N × f) × d / 365`. Rank eligible offers by unrounded base cost using Decimal. Report no selection when none qualify.
5. **Break-even.** Holding retention fixed, the two funded offers cost the same at a 56% replacement rate. This threshold is conditional on the assumed shares. See the [equations and tie-break rules](docs/method.md).

![Stress map for all nine outcomes. The 40% offer uses the full joint funding line](docs/assets/stress.png)

A cross marks a failed constraint. An informational stress shows risk without excluding the offer. Making the severe stress mandatory leaves no qualifying offer here.

## From data to a saved decision

![Control Center, local API, three data paths and their different outputs](docs/assets/architecture-en.svg)

The Control Center starts a local HTTP service. The workspace runs in a browser and the Windows launcher can use a separate app window. Its decision assistant shares the same portfolio. The Python engine, time checks and SQLite ledger run on the computer.

| Input | What to try |
|---|---|
| Balances | Enter one amount in **Quick calculator** or load the [Turkish sample CSV](examples/portfolio.tr.csv) with a semicolon delimiter in **Connect data**. Verify column mappings and units. JSON, read-only SQLite and configured REST sources also work. Add the `excel` or `parquet` extra for those formats. [Data contracts](docs/data.md) |
| Market | Request the public TCMB one-week repo history, connect EVDS with an environment key, or import a dated series. The latest table alone cannot prove what was known on a past date. Unknown publication time, a stale observation or an unavailable revision disables the relevant comparison. Prices still calculate locally. [Series provenance](examples/study/sources.json) |
| Outcomes | **Model Studio → Calibration → Try synthetic history → Test & propose** compares fixed assumptions, an amount-weighted estimate and a logistic model on later dates. Review the [history schema](examples/renewals.synthetic.csv) and [model limits](docs/model-studio.md). |

Market comparisons use consistent interest conventions and basis points. The separate [weekly pass-through study](docs/research.md) never sets a deposit rate. **Reports & Power BI** prepares printable HTML, aggregate JSON and CSV for import. Saved decisions link inputs, rules and source versions. [Export guide](docs/desk.md)

<details>
<summary>Model Studio · why a lower forecast error can still leave no eligible offer</summary>

![Walk-forward forecasts, actual renewals, matched error and human approval](docs/assets/calibration.png)

The synthetic example has a lower error for the logistic fit. Its assumed renewals still fail a required constraint. Approval requires human review. The version history supports comparison and rollback.

</details>

## The assistant and its safeguards

![A question goes through routing, validation and local computation before the user sees the evidence](docs/assets/harness-en.svg)

Ask **“What if joint stress capacity is 18 million TRY?”** Even the 40% offer leaves TRY 2 million uncovered. The question preserves the dashboard. **“Set joint stress capacity to 18 million”** changes the working preview. **Undo** restores it.

<details>
<summary>See the answer for all three offers</summary>

![The assistant compares needs of 50, 30 and 20 million against 18 million of available funding](docs/assets/assistant.png)

</details>

Ten tools cover offers, constraints, stress, break-even, portfolios, markets, calibration, backtesting, equations and reports. For supported calculations, the assistant identifies the request locally. A connected model can call the permitted tool. The harness checks its name, arguments and scenario before execution. Python computes the amounts and checks eligibility. A rejected response is identified in chat. A safe local route can still produce an answer. Model changes require explicit approval.

**Privacy.** Imported portfolio calculations stay local. A connected provider may receive an educational question and limited prior context on sample data. Keep personal information and secrets out of chat. Windows can protect supported provider keys using user-scoped DPAPI. Protect the database, exports and backups separately. Read [AI connections](docs/workspace-ai.md) and [optional CLI bridges](docs/bridges.md).

## Verify a checkout

From a source environment with Python 3.12+, run the following. Use the environment's Python throughout. Node.js is needed for syntax checks and Chrome for the optional visual suite.

```sh
python -m pip install ".[web,desktop,research,ai,benchmark,excel,parquet,ui-test]"
python -B -X utf8 -m unittest discover -s tests -v
python -B -m tests.stress_matrix
python -B -m tests.review_matrix
python -B -m release_tools.verify
```

The stress harness recomputes feasibility and ranking independently with integer lira and basis points. The review matrix tests valid and misleading AI outputs with fixtures. Browser tests use the Chrome DevTools Protocol to inspect charts, themes and layout in temporary profiles. See the [CI workflow](.github/workflows/verify.yml) and [verification guide](docs/architecture.md).

## Scope and licensing

This single-term tool excludes fees, taxes, accounting recognition and bank-wide liquidity optimization. It does not trade or send customer offers. Retention assumptions and rate correlations do not establish causality.

[Apache 2.0](LICENSE) · [Attribution](NOTICE) · [TCMB, EVDS, Borsa İstanbul and external data rights](DATA_RIGHTS.md)

**Topics** · `treasury` `deposit-pricing` `liquidity-risk` `stress-testing` `asset-liability-management` `decision-support` `ai-harness` `python` `sqlite`
