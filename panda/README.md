# Panda Engine

Panda Engine is now a single local AI engine with **one public API on port 8081**. It owns
its runtimes and its model data; clients always talk to `http://127.0.0.1:8081/v1` and
Panda Engine routes each request to the active backend. It is no longer a shortcut that opens
another product's launcher.

## Layout - everything in one folder

```
panda engine\
  panda\gui.ps1            default Windows desktop UI: Model Library
  panda\panda.ps1          console menu, model manager, process orchestration
  panda\core\router.py     the unified API (stdlib Python, no dependencies)
  panda\state\route.json   which backend the API currently targets
  panda\catalog.json       models, paths, ports
  runtime\ninfer\          NInfer engine (real folder, used through the ninfer\ junction)
  runtime\panda\      Panda Engine runtime: .venv, engine-poly, serve, configs
  models\                  ALL model data: Inkling .ninfer files + panda-data\
  config.json              NInfer launch configuration
  panda.exe                the desktop launcher (icon: panda.ico); START.bat forwards to it
```

Junctions are left at the old locations (`inkling 2 mini\ninfer`, `Panda Engine`,
`Panda Engine-data`) so older launchers keep working - Panda Engine itself no longer depends on
them. **Gyro-S is not a separate program**: the engine, the pack and the MTP head are
components of this release and model data is downloaded through Install; `models\gyro-s*`,
`models\gyro-s-pack`, `models\gyro-s-mtp` and `runtime\gyro-engine` are populated by it.
Panda Engine starts that engine itself with `panda-gyro-s.json`; there is no
`panda-desktop.exe`, no separate loader, and no extra program to install.

## One API, internal backends

The API process owns `127.0.0.1:8081` and forwards requests (including streaming token
responses) to the active backend on an internal port:

| Backend | Internal port | Models |
|---|---|---|
| NInfer | 8181 | all Inkling 2 Mini variants |
| Panda Engine (MiniCPM runtime) | 8182 | MiniCPM-V 4.7 35B A3B |
| Gyro engine (bundled) | 8183 | Gyro Gyro S - model + pack + engine in Panda Engine |
| Strata Q4-Lite engine (bundled in `runtime\qwen4-engine`) | 8184 | Qwen4 35B A3B Compact - MTP or Loop 2 steps |

The catalog currently contains two Inkling variants, MiniCPM, Gyro-S and two Qwen4 entries
(Compact with MTP, and Compact with the Loop 2-step adapter). Qwen4 is served by the Strata
Q4-Lite engine: its model files live in `models\qwen4-35b-a3b\` and are copied there manually,
not downloaded by Install. The two Qwen4 entries share those files; only one can run at a time.
In the Settings panel Qwen4 offers 32K, 64K, 128K, 256K and 512K context (the other models keep
their own limits); each model keeps its own saved context. Changing a model's context updates
its server config (`runtime\panda\panda-*.json`) on the next start. Its sampling defaults come
from the Qwen4-35B-A3B model card (https://huggingface.co/Qwen/Qwen4-35B-A3B; thinking mode:
temperature 1.0, top_p 0.95, top_k 20, min_p 0, presence_penalty 0, repetition_penalty 1.0).
The OpenCode config exposes the MTP variant as `panda-qwen4/qwen4-35b-a3b-compact`; the Loop
variant is selected in the Panda Engine model library.
Runtime note: the local `runtime\panda\serve\server.py` skips the `turn_at` key for the Strata
Q4-Lite engine (it refuses unknown keys). The runtime folder is distributed separately from this
repository. `panda.exe`
opens the desktop Model Library; `panda.exe --console` opens the legacy text menu.
`START.bat` is kept as a thin wrapper around `panda.exe`.
`GET /_panda/status` reports the active model, its internal port and whether the backend
is reachable. In the GUI, selecting a row only inspects it; **Set active** changes the
next-start selection, while **Start** changes the live route. Switching a running model
can stop its current backend. **Stop engine** stops the API and all backends.

## Start

Double-click `panda.exe` in the repository root to open the Model Library and start the
Panda Engine API. Use `panda.exe --console` to open the legacy text menu.

- **First run:** browse the catalog and use **Install** on a model you want. Downloads use
  `.part` files and resume with `curl -C -`. A file is accepted only when its size matches
  the remote (when the server publishes it) **and** it also passes SHA-256 verification
  (when available) or a byte-prefix comparison against a ranged GET. When neither proof
  is available the download fails instead of installing an unverified file. Installing
  does not automatically start a model.
- **What Install fetches.** The repository holds only code and small configs. Install first
  brings the components that model needs from the release assets declared in
  `panda/components.json` (the Panda runtime, its Python environment, the Gyro-S engine,
  the Gyro-S pack and MTP head, the MiniCPM pack), verifying each archive against its
  SHA-256. Then it downloads the model files from the URLs in `panda/catalog.json`.
  The Gyro-S pack ships without `experts.bin`: the engine reads the experts from the GGUF
  itself, so the install needs neither a 25 GiB conversion nor the tools that produced it.
  The component archives are extracted once and reused; the model data is never part of the
  repository. The engine roots in `panda/catalog.json` are relative to this folder, and the
  shipped server configs have their install paths rewritten to it, so a copy in another
  directory finds its own runtime and engines.
  The `knownInkling` root is the exception: it points at an optional, separately installed
  Inkling 2 Mini app to reuse; a fresh copy simply does not use it. Model data downloaded
  for a model goes into this repository's `models\`, not there.
  **Inkling is the one model whose engine is not in this release**: its engine comes from
  the NInfer release (`ninfer.releasesApi`, `iamwavecut/ninfer-all`) and unpacking needs
  7-Zip at `C:\Program Files\7-Zip\7z.exe`. Its GGUF model file is still downloaded by
  Install, and it is marked installed only after `Test-Model` passes.
  A model is marked installed only after `Test-Model` passes, which also requires the
  components that model needs; a failed install lists the files that are still missing.
- **Python requirement.** The downloaded Python environment is a virtual environment whose
  base interpreter is `C:\Python315` (see `runtime\panda\.venv\pyvenv.cfg`), and the launcher
  needs a `python.exe` on `PATH` for the API router before any component exists. A machine
  without CPython 3.15 at that path must either install it or repoint `home` and `executable`
  in `pyvenv.cfg` at its own interpreter before the models can start.
- **Model Library:** search or filter the four catalog entries, inspect model/provider
  details, set a model active for the next start, or start an installed model. Status
  distinguishes installed, selected-for-next-start and a backend confirmed healthy by
  `GET /_panda/status`. No model size or performance estimates are shown.
- **Console mode:** `S` starts the active model and repoints the API at it. Any model
  number selects another model; if it is missing, Panda Engine offers to download it.
- `D` re-downloads models, `G` toggles MiniCPM game mode, `R` replays first-run setup,
  `X` stops API + backends, `Q` exits the menu.
- `O` launches **OpenCode** against the Panda Engine API. It backs up
  `~/.config/opencode/opencode.json`, sets `model` to the active model's OpenCode ID,
  points the Panda Engine-managed providers declared in `panda/catalog.json`
  (`ninfer`, `panda-mini` and `panda`) at `http://127.0.0.1:8081/v1`; every other
  provider (Ollama, Strata, PolyStrata, ...) keeps its own endpoint. It leaves the bundled Ollama
  entry on `http://127.0.0.1:11434`, and starts OpenCode in a
  new terminal (CLI from PATH, or the desktop CLI). Pressing `Q` restores the original
  config byte-for-byte; the backup marker lives in `panda\state\opencode-backup.json`.
  The CLI installed on this machine is OpenCode **V1**, while the live config is V2
  (OpenChamber); `O` therefore also writes a V1-compatible view with an isolated data
  directory under `panda\state\opencode-v1*` and launches the CLI with `XDG_CONFIG_HOME`
  / `XDG_DATA_HOME` pointed there. That is what makes all Panda Engine models - including
  `panda/gyro-gyro-s` - appear in the CLI's model picker. If another tool removed a Panda
  model definition from the live config, `O` restores it from the bundled `config/opencode.json`
  before syncing, so the selected ID is never dangling.
- `-AutoStart` skips the menu and starts the active model; `-ResetState` replays
  first-run setup; `-DryRun` prints actions without downloading or starting anything.
  These are console-mode switches: passing any of them to `panda.exe` routes the
  launcher to `panda.exe --console` so the flag is not silently discarded.

### Inkling context and parallel conversations

The GUI's Model settings expose two Inkling next-start settings: context
(64K, 88K, 96K or 128K) and parallel conversations (1 or 2). They are stored in
launcher state, written to `config.json` at start, and passed to NInfer as
`--max-context`, `--kv-capacity` and `--max-concurrency`; `--concurrent-prefill`
is added when 2 is selected. Saving a setting never restarts a running backend.

Measured on an RTX 5070 Ti 16 GB with Q2_K_XL: 88K (90112) with 2 conversations
runs at ~171 tok/s aggregate with no errors over 150 s; 92K (94208) and above
fail to start with 2 lanes, and 128K works with only 1. Prefer 88K for parallel work.

### Game mode (`G`)

Only for MiniCPM. With it on, START runs Panda Engine's adaptive VRAM guard
on internal port 8182 instead of the plain server:

- fast mode: model loads on demand into the GPU, ~4 GB VRAM reserved;
- free VRAM below 11 GB for ~8 s: restart with `panda-minicpmv-q4_k_m-cpu.json`
  (RAM/SSD, 0 experts in VRAM, ~3 GB VRAM);
- free VRAM above 13 GB for ~12 s: switch back to GPU mode.

The setting persists in launcher state. The guard is stopped before any other model
starts, so it cannot resurrect a backend under the API. Turning it off stops the guard
and its server; press `S` to start MiniCPM normally. The guard's fast config is
`panda-minicpmv-q4_k_m-review.json` (64K context, 1024 MiB conversation cache) rather
than the 131072/`auto` config - the VRAM thresholds depend on that headroom. Logs:
`logs\panda-router.log` and `runtime\panda\panda-adaptive-guard.log`.

## Settings preserved

- Inkling: `reasoning_effort=low`, penalties 0, 131072 context,
  `--structured-output --spec none --reasoning-loop conclude`, `--vision`. Panda Engine sets the
  context, port (8181) and selected artifact in `config.json` at every START. Running
  `panda\legacy\start.ps1` standalone instead uses whatever `config.json` currently holds,
  so its context there may differ from the Panda Engine default.
- MiniCPM: `panda-minicpmv-q4_k_m.json` (131072 context, expert profile, conversation
  cache, vision mmproj). Paths in all three MiniCPM configs now point inside Panda Engine.
- Gyro-S: `runtime\panda\panda-gyro-s.json`, using the bundled engine, pack, MTP and
  GGUF in `models\gyro-s*`; started directly by Panda Engine, no Panda Engine desktop.

The OpenCode config layer is copied manually: `config/opencode.json`, `AGENT_RULES.md`
and the bundled `plugins/` go into `%USERPROFILE%\.config\opencode\`. The old console `C`
shortcut was removed because it overwrote custom OpenCode configuration. All model IDs
are present there; they use port 8081, which is the Model Library API.

## Files

- `panda/gui.ps1` - default desktop Model Library UI.
- `panda/panda.ps1` - console menu, download/state logic, process orchestration and GUI actions.
- `panda/core/router.py` - unified API and streaming proxy.
- `panda/catalog.json` - models, runtime roots, ports, game-mode files.
- `panda/settings/` - snapshot of `panda-minicpmv-q4_k_m.json`.
- `runtime/panda/panda-gyro-s.json` - Gyro-S config pointing only inside Panda Engine.
- `panda.exe` - the double-click entry point, with `panda.ico` (old launchers are in `panda\legacy\`); `START.bat` forwards to it.
- Rebuild - `powershell -NoProfile -ExecutionPolicy Bypass -File panda\build-launcher.ps1` recompiles `panda.exe` from `panda\panda-launcher.cs` with `panda.ico` embedded (the default output is the tracked `panda.exe`, so it overwrites it; pass `-Out <path>` to build elsewhere). `python panda\make_panda_icon.py` regenerates `panda.ico` and `panda.png`.
