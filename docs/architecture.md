# Architecture and verification

The local HTTP service owns economic state. The browser can submit inputs, request a preview and ask to save a specific result. A model, a market observation or a UI selection cannot write a funding decision on its own.

```text
Control Center ── starts and stops ──► loopback workspace
                                            │
Browser views ◄──── JSON / event stream ──► HTTP API
                                            │
               file / SQL / REST ──► mapping and validation
                                            │
                         scenarios ──► Decimal engine ──► decision preview
                                            │                   │
                   optional AI tools ◄──────┘                approval
                                                                │
                   market evidence ───────────────────────► SQLite and exports
```

## Trace a request

1. [runtime.py](../deposit_renewal/runtime.py) binds a loopback socket. [host.js](../deposit_renewal/static/host.js) encapsulates transport, delivery and browser storage. A trusted launcher may open the root document across ports. That exception does not grant cross-origin API access.
2. [server.py](../deposit_renewal/server.py) validates requests. `GET /api/config` includes an initial request. `POST /api/evaluate` prices a preview. A successful request can legitimately return no eligible offer. [Source contracts](data.md) describe import rules.
3. [engine.py](../deposit_renewal/engine.py) evaluates every offer under each scenario. Required scenarios narrow eligibility. Only the base interest cost determines ranking. [Method and assumptions](method.md)
4. [commands.py](../deposit_renewal/commands.py) binds explicit literals locally. Preview proof covers the source, mapping and worksheet for one service session. Importing another portfolio discards the old worksheet. An expired or modified preview must be recomputed.
5. [copilot.py](../deposit_renewal/copilot.py) checks the requested operation, scenario and response schema. A rejected reply cannot supply financial numbers. Progress can stream before final text passes validation. Retry of a failed local preview reuses its verified request.
6. [studio.py](../deposit_renewal/studio.py) binds a proposal to a decision, history and model revision. Compare, edit, reject, approve and rollback events preserve provenance. [Calibration](model-studio.md)
7. `POST /api/decisions` saves the requested preview after checking its identity. Decision history and exports use SQLite. Canonical content hashes detect changes. A local administrator can replace a database, so a hash alone is insufficient for independent attestation.

## Trust boundaries

Keep the service on loopback. There is no multi-user authorization layer. Control file and backup access with operating-system permissions. A locally installed CLI and the optional network providers have different trust boundaries. Read the [connection guide](workspace-ai.md) before enabling either.

The [desktop guide](desktop.md) describes backups, signature verification and staged updates. [Data rights](../DATA_RIGHTS.md) apply to external market data independently of the code license.

## Reproduce the checks

Use the source checkout and test extras listed in the [README](../README.md). Run the following checks from its root.

```sh
python -B -X utf8 -m unittest discover -s tests -v
python -B -m release_tools.verify
python -B -m tests.stress_matrix
python -B -m tests.review_matrix
python -B -m tests.scale
python -B -m tests.product_views --keep artifacts/screens
python -B -m tests.readme_headless --keep artifacts/readme
```

The last three commands exercise synthetic large portfolios, capture the English workspace and check both Markdown guides. The offline renderer uses CommonMark with tables, alert styling and responsive light and dark layouts. GitHub may use different fonts or spacing. Browser checks require Chrome and a temporary profile. The [CI matrix](../.github/workflows/verify.yml) lists the remaining browser suites. Provider tests use controlled fixtures. Public TCMB cross-checks require a separate explicit `python -B -m tests.check_repo_rates`.

To reproduce screenshots, inspect the files under `artifacts/screens` before replacing images under `docs/assets`. Keep credentials, user profiles, device-specific paths and private data outside the source tree. The [package inventory](../release_tools/runtime-files.txt) is an explicit allowlist. Changes to runtime modules and user-facing documentation require inventory review.

For the signed Windows-built set of five targets, run `python -B -m release_tools.privacy dist` on a clean checkout with just the current version under `dist/`. This checks Git's index against the source tree, verifies each signed archive and the Windows portable copy, then scans the files for disclosure patterns. An existing HEAD must match the index. A first, uncommitted checkout can be checked as a staged candidate. Review screenshots and any history separately. The scanner deliberately skips Git internals and the ignored local workspace.
