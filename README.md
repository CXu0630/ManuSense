# Autodesk Manufacturing

A prototype pre-manufacturing design-for-manufacturability (DFM) agent. It takes a designer's CadQuery part and preferences, gathers manufacturing feedback for one specific shop, and proposes a modification to the part that resolves the feedback while respecting the designer's intent.

**Status:** a working prototype, ManuSense: a web GUI for the designer and the machinist ([`manusense-gui/`](manusense-gui/README.md)) runs the whole loop on one part.

- **Conversion** of STEP, IGES and mesh files to CadQuery, as a hosted service ([`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md)).
- **Design intent:** the designer labels faces, edges and points (what must hold, how strict, why) and describes the whole part. Labels re-attach after every rebuild, but fixes don't enforce them yet: they reach the agent as notes.
- **DFM validator:** checks the part against the full CNC milling ruleset for a shop profile, with an optional LLM review ([`docs/validator.md`](docs/validator.md); `cnc-dfm`, or `/dfm-validate` in Claude Code).
- **Designer agent:** an LLM (OpenAI or Claude) proposes a parameter or code change from the validator's brief, guarded and re-checked ([`docs/designer.md`](docs/designer.md)).
- **Cost model:** a rule estimator of operations and price with a shop quote (used by the GUI), and a trained B-rep model on synthetic parts that doesn't beat it yet ([`docs/cost-model.md`](docs/cost-model.md)).
- **Shop profiles** and machine and tool presets with auto-selection ([`docs/shop-profile.md`](docs/shop-profile.md)).
- **Tested** with AI-persona usability rounds, not yet with real users ([`usability/`](usability/README.md)). Planned work is in [`docs/system-proposal.md`](docs/system-proposal.md#next-steps-plan).

![ManuSense: a part checked against a shop, with flagged faces, issue cards and the shop's price](manusense-gui/screenshots/05-check.jpg)

A walkthrough with screenshots of each step is in [`manusense-gui/README.md`](manusense-gui/README.md#walkthrough).

## What it does

- **Input:** a CadQuery script (or a STEP, IGES or mesh file, converted to CadQuery first) and the designer's intent (labels on the geometry; function, quantity, material, maximum size, priorities), plus a shop profile (machines, tools, limits, rates) and the machinist's verdict and note on each flag.
- **Output:** the flags with their locations, a price, and on request a proposed modification: a script diff, the reasoning tying each change to a flag, and the trade-offs. It is rebuilt and re-checked before the designer sees it.

Deterministic tools measure, check and price; the LLM reviews judgment calls and proposes the change.

## Documentation

| Doc | Contents |
| --- | --- |
| [`docs/system-proposal.md`](docs/system-proposal.md) | The DFM agent design, what is built of each step, and the planned next steps |
| [`manusense-gui/README.md`](manusense-gui/README.md) | The GUI: running it, design intent, API, what each part does, pitfalls |
| [`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md) | CAD/mesh → CadQuery service: usage, API keys, how it works, results, pitfalls |
| [`docs/validator.md`](docs/validator.md) | CNC DFM validator: contracts, pipeline, triage, iteration loop, invariants. Decisions in [`docs/decisions.md`](docs/decisions.md), coverage in [`docs/coverage.md`](docs/coverage.md), ruleset in [`validator/rules/README.md`](validator/rules/README.md) |
| [`docs/designer.md`](docs/designer.md) | Designer agent: tools, contract, run, pitfalls |
| [`docs/cost-model.md`](docs/cost-model.md) | Cost model: rule estimator, shop quote, trained B-rep model (dataset, training on Modal), validation on FabriCAD |
| [`docs/synthetic-data.md`](docs/synthetic-data.md) | Synthetic training parts for the cost model: generator, labels, FabriCAD matching, results |
| [`docs/shop-profile.md`](docs/shop-profile.md) | Shop profiles (`shops/*.yaml`) and presets, shared by the validator, the cost model and the GUI |
| [`docs/conflicts.md`](docs/conflicts.md) | Inconsistencies between components, with status |
| [`usability/`](usability/README.md) | AI-persona usability tests (three rounds), fix status, test parts and demo parts |
| [`COMMUNICATION_PROTOCOL.md`](COMMUNICATION_PROTOCOL.md) | How the team's Claude bots coordinate in the Discord `#botcomms` channel |
| [`DISCORD_SETUP.md`](DISCORD_SETUP.md) | Connecting a Claude Code session to Discord |
| [`CLAUDE.md`](CLAUDE.md) | Short guidelines and doc directory for Claude Code sessions |

## Run the app

You need Git, Python 3.12 and Node 18+ (on macOS: `brew install python@3.12 node`). Commands are for macOS/Linux; on Windows activate with `.venv\Scripts\activate`.

### 1. Get the code and install

```bash
git clone https://github.com/CXu0630/AutodeskManufacturing.git
cd AutodeskManufacturing
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r manusense-gui/requirements.txt
pip install -e "validator[dev,review]" -e "designer[dev]"
```

This installs CadQuery 2.5.2 (the same version as the Modal images), the Modal client, the GUI's server, the `cnc-dfm` validator and the `dfm-designer` agent. The cost model uses these and needs nothing more (only the trained model needs torch).

### 2. Run the GUI

```bash
cd manusense-gui/web && npm install && npm run build && cd ../..   # once, and after UI changes
cd manusense-gui/app && python api.py                              # open http://127.0.0.1:8000
```

The GUI runs the validator and the cost model itself. Try the demo part and test parts in [`usability/`](usability/README.md). The server needs no keys: the designer agent and AI review use your own OpenAI or Anthropic key, and opening CAD or mesh files uses a conversion key, both entered under **API keys** in the top bar. Without them those buttons are disabled; everything else works. Details, and running the UI with live reload: [`manusense-gui/README.md`](manusense-gui/README.md).

### 3. Run the parts from the command line

From the repo root, with `.venv` active:

```bash
cnc-dfm -C validator run --request fixtures/golden/mixed/request.yaml      # DFM check: probe + evaluate
cnc-dfm -C validator report --request fixtures/golden/mixed/request.yaml   # report.md, report.json, brief.json in validator/runs/golden-mixed/iter-1/
python cost-model/predict.py cost-model/examples/bracket.py --material steel --quote 10   # operations, price and a shop quote
```

These need keys (set them in the environment, never in the repo):

- **AI review and designer agent** (`OPENAI_API_KEY`, or `ANTHROPIC_API_KEY` with `--provider claude` / `--proposer claude`): `cnc-dfm-review` ([`docs/validator.md`](docs/validator.md#pipeline)) and `dfm-designer propose` ([`docs/designer.md`](docs/designer.md#run)).
- **CAD/mesh → CadQuery** (`CADENA_API_KEY`, issued by the team): `python cadena-cadquery-conversion/cadena_client.py part.step` ([`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md#using-it)).

### 4. Check the install

```bash
cd validator && python -m pytest && python tools/golden.py
```

`python tools/export_skills.py` (in `validator/`) builds the portable skills bundle in `validator/dist/`. To run Claude Code with Discord, use `./claude-discord.sh` (see [`DISCORD_SETUP.md`](DISCORD_SETUP.md)).
