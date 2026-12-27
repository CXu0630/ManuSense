# Pre-manufacturing DFM agent: system proposal

Nov 15, 2026 · Chloe Xu · status updated Dec 27, 2026

We are building a prototype agent that takes a designer's CadQuery part and stated preferences, gathers manufacturing feedback for one specific shop, and proposes a modification to the part that resolves the feedback while respecting what the designer cares about. Deterministic tools measure and verify; the LLM interprets and proposes.

**Status:** the loop runs end to end in the GUI ([`manusense-gui/README.md`](../manusense-gui/README.md)) and on the command line. Each step's state is below; what isn't built is marked **Plan**.

| Step | State | Where |
| --- | --- | --- |
| 0. Convert to CadQuery | Built: hosted service, deviation report | [`cadena-cadquery-conversion.md`](cadena-cadquery-conversion.md) |
| 1. Interpret preferences | Built as structured input instead of an LLM: design-intent labels on faces, edges and points (property, strictness, reason) and a whole-part brief, re-attached by geometric fingerprint after every rebuild | GUI, `backend/intent.py`, `backend/topology.py` |
| 2–3. Geometry, features, checks | Built: the full CNC milling ruleset (93 statements), against a shop profile or an auto-selected machine and tool set, with an optional LLM review | [`validator.md`](validator.md), [`shop-profile.md`](shop-profile.md) |
| 4. Workflow feedback | Built in part: check results, the validator's review, and the machinist's verdict and note on each flag. **Plan:** shop quirks tagged to failure modes | GUI Machinist screen |
| 5. Propose modification | Built: the designer agent (OpenAI or Claude) edits parameters or code, with reasons and trade-offs | [`designer.md`](designer.md) |
| 6. Verify | Built in part: the designer's guard and a rebuild before the change is shown, and a full re-check after it; on the command line, locked critical features are re-bound and a regression is blocking. **Plan:** in the GUI, labels are notes to the agent only, and a fix that moves a Locked face is reported, not blocked | `designer/guard.py`, [`validator.md`](validator.md#iteration-loop) |
| 7. Designer review | Built: diff with Undo, Before/After against rev A, machinist hand-off by JSON export. **Plan:** write machinist overrides back to the shop profile | GUI |
| Cost estimate | Built: rule estimator and shop quote (used by the GUI), trained B-rep model (optional) | [`cost-model.md`](cost-model.md) |

## Goal

Build a working prototype, not a benchmark. Research questions are secondary.

Designers usually learn a part is hard or impossible to machine only after a shop quotes or rejects it. The knowledge that would have caught it sits with machinists: tool reach, minimum internal radii, achievable tolerances, and machine-specific quirks. The prototype closes that loop before the part reaches the shop.

**The output is a proposed modification to the part**: a CadQuery script edit, the reasoning behind it, and the tradeoffs it makes. It is produced by an LLM that reconciles two sources:

- **Designer preferences:** what the part must do and what must not change.
- **Workflow feedback:** what the manufacturing side says about the part (automated check results, shop quirks, machinist notes).

Check results are inputs to that reasoning, not the deliverable.

## System overview

Blue steps are agent (LLM) steps. The amber step is the mesh-to-CadQuery model, used only for STEP, IGES or mesh input. The rest are deterministic tools or control flow.

```mermaid
flowchart TD
    D["Designer<br/>CadQuery script + preferences"]
    M["Designer<br/>STEP / IGES / mesh + preferences"]
    C["0. Convert to CadQuery<br/>CADENA-RL web API; deviation report"]
    SP["Shop profile<br/>Machines, tools, quirks"]
    MN["Machinist notes<br/>Free-text feedback (optional)"]

    I["1. Interpret preferences<br/>Frozen features, flexible features, priorities"]
    G["2. Build geometry + features<br/>Execute script; recognize features"]
    K["3. Run manufacturability checks<br/>Against the shop profile"]
    FB["4. Assemble workflow feedback<br/>Check failures + matching quirks + notes"]
    P["5. Propose modification<br/>Script diff, reasoning, alternatives"]
    V{"6. Verify<br/>Checks pass and frozen features unchanged?"}
    R["7. Designer review<br/>Accept, reject or adjust"]

    M --> C --> G
    M --> I
    D --> I
    D --> G --> K
    SP --> K
    SP --> FB
    MN --> FB
    K --> FB
    I --> P
    FB --> P
    P --> V
    V -- no, retry --> P
    V -- yes --> R
    R -- reject with reason --> P

    classDef agent fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px
    classDef model fill:#fef7e0,stroke:#e37400,stroke-width:2px
    class I,P agent
    class C model
```

If every check passes and there is no machinist feedback, the system reports that and proposes nothing.

## Components

### Inputs

| Input | Form | Contents |
| --- | --- | --- |
| Part | CadQuery script, or a STEP, IGES or mesh file (STL, OBJ, PLY, OFF, GLB, 3MF) | The designer's model. Anything but CadQuery goes through step 0 first. |
| Designer preferences | Free text | Function, quantity, material, critical faces or features, tolerances, surface finish, and priorities (e.g. weight over cost) |
| Shop profile: hard limits | YAML | Machines (type, axes, envelope), tool library (diameters, reach), achievable tolerance and Ra, workholding |
| Shop profile: quirks | YAML, free-text notes | Each tagged to a failure mode, e.g. "chatter on 6061 walls under 2 mm" |
| Machinist notes | Free text, optional | Direct feedback on this part, e.g. "this pocket needs a 6 mm end mill" |

### 0. Convert to CadQuery (STEP, IGES and mesh input only)

A STEP, IGES or mesh file is sent to the conversion web API ([`docs/cadena-cadquery-conversion.md`](cadena-cadquery-conversion.md)). It returns one CadQuery program in mm and a deviation report against the input. From here on, the pipeline treats the result like a designer's script, with three differences:

- **Reconstruction can miss features.** A max deviation above about 1 mm means the program may be missing small features such as holes. On the test flange, 2 of 6 bolt holes were missing at IoU 0.992. The agent says so in its output and doesn't treat a missing feature as a design decision.
- **Checks still run on the converted geometry,** but frozen features are confirmed against the original input, not the reconstruction.
- **Proposals are edits to the converted program.** The designer applies them to their own CAD model; the converted script is a working copy, not a replacement.

### 1. Interpret preferences

Built differently from this design: the designer states intent directly as labels on the geometry instead of free text an LLM interprets (see Status). The design was to turn free text into structured intent, grounded in the actual geometry (it may reference features found in step 2):

- **Frozen:** features and dimensions that must not change (mating faces, bores, critical tolerances).
- **Flexible:** what may change and within what limits.
- **Priorities:** an ordered list used to choose between alternatives (weight, cost, finish, strength, lead time).

When intent is ambiguous, the agent states its assumption in the output rather than guessing silently.

### 2. Build geometry and features (deterministic)

Executes the CadQuery script and extracts features (pockets, holes, walls, internal corners, fillets) from the executed geometry, using the script's operations as hints and geometric recognition as the source of truth. Running on executed geometry avoids different scripts that build the same part giving different results.

### 3. Run manufacturability checks (deterministic)

Each check compares measured geometry with the shop profile and returns pass or fail with the measured value, the limit, and the location. The validator implements the whole ruleset ([`coverage.md`](coverage.md)); the five checks first planned were:

| Check | Fails when |
| --- | --- |
| Internal corner radius | Smaller than the smallest suitable end mill radius |
| Depth to diameter | Pocket or hole depth exceeds the tool library's reach for that diameter |
| Minimum wall | Wall thinner than the shop's limit for the material |
| Hole sizes | Diameter not producible with the shop's drills or reamers |
| Tolerance vs capability | Stated tolerance tighter than the shop can hold |

Full tool-access analysis is not built; it needs collision-level reasoning close to toolpath planning.

### 4. Assemble workflow feedback (deterministic)

Collects everything the manufacturing side says about this part into one structured list: failed checks with locations, the shop quirks tagged to those failure modes, and machinist notes. This list is the agent's evidence; every proposed change must cite an item from it.

### 5. Propose modification (LLM)

Reconciles intent with feedback and edits the CadQuery script. Output per proposal:

- **Script diff.**
- **Reasoning:** for each change, the feedback item it resolves and the preference it respects.
- **Tradeoffs:** what the change costs (e.g. "+0.4 mm wall adds 12 g"), and which preference won where they conflicted.
- **Alternatives:** up to 2 others considered, with why they ranked lower.
- **Assumptions:** anything inferred about intent.

The agent never edits frozen features. If the feedback can only be resolved by changing a frozen feature, it says so and proposes the least invasive option for the designer to decide, without applying it.

### 6. Verify (deterministic)

Re-executes the modified script, re-runs every check, and confirms frozen features and key dimensions are unchanged within tolerance. On failure, the result goes back to step 5, up to 3 attempts; after that the part goes to the designer with the best attempt and what still fails.

### 7. Designer review

The designer sees the diff, before and after renders, the reasoning and the alternatives, then accepts, rejects or adjusts. A rejection with a reason goes back to step 5 as new preference input. Machinist overrides of check results are written back to the shop profile as quirks or thresholds (manually in v1).

## Scope

**Built:** CadQuery input, plus STEP, IGES and mesh files through the conversion API (step 0); 3-, 3+2- and 5-axis milling (turned parts are flagged, not priced); metals and plastics in the ruleset; one shop profile at a time; the full milling ruleset; machinist verdicts and notes per flag; a web GUI for both roles.

**Later (plan):** full tool access; multi-shop comparison; automated quirk write-back; a CAD add-in.

**Out of scope:** toolpath generation, additive processes.

## Cost estimate

A part is priced from its predicted operations, so a proposal can state its cost change ([`cost-model.md`](cost-model.md)):

1. Removed volume is computed exactly from the B-rep.
2. Features and clamps (setups) per process are predicted by the rule estimator (`cost-model/estimate.py`), or by the trained model (`cost-model/model.py`, trained on synthetic parts, [`synthetic-data.md`](synthetic-data.md)).
3. They are priced with FabriCAD's step formulas, or as a shop quote (programming and setup per job; machining with the shop's own tools, loading, deburring and stock per piece), with rates from the shop profile.
4. Evaluated on FabriCAD's preview parts. **Plan:** check against real shop quotes and machinist-verified setups; FabriCAD's labels follow its generator's rules, so they aren't ground truth.

## Prior work and positioning

The manufacturability check itself is largely deterministic and already exists commercially. Our contribution is the step those tools stop before: interpreting designer intent and shop feedback together and proposing a concrete, verified modification.

| System | What it does | Gap we address |
| --- | --- | --- |
| [DFMPro](https://www.cimdata.com/en/resources/complimentary-reports-research/commentaries/item/3345-design-with-confidence-commentary) | Rule engine in CAD; milling, drilling, turning rules; custom rules by programming | No intent; flags, does not fix |
| [aPriori](https://www.apriori.com/wp-content/uploads/2026/04/DFM-Buyers-Guide.pdf) | Digital factory configured to a real facility; machine-specific DFM and cost | Enterprise-scale; flags, does not fix |
| [Paperless Parts](https://www.paperlessparts.com/), [Toolpath](https://toolpath.com/) | Shop-side quoting and DFM against the shop's own machines and tooling | Used after the RFQ, not by the designer |
| [Fusion AI DFM reports](https://resources.imaginit.com/computer-aided-manufacturing/fusion-ai-creating-design-for-manufacturing-reports) | Process-level checks (corner radii, reach, walls) | Not tied to a specific shop |
| [DigitalCNC](https://digitalcnc.ai/) | AI agent over a deterministic machining physics model | Toolpath level, not design level |

Gap claims are from desk research and unverified against current product documentation.

## Evaluation (prototype level)

No formal benchmark. Success means the demo set works end to end and the proposals are ones a machinist and a designer would accept.

- **Demo set (built):** ten CadQuery parts with intentional defects ([`usability/test-parts/`](../usability/test-parts/README.md)) and two demo parts with importable intent labels ([`usability/demo/`](../usability/demo/README.md)). The validator's golden fixtures cover the rules ([`validator.md`](validator.md#testing)).
- **Per proposal:** do all checks pass after the change; are frozen features unchanged; would the machinist accept it; would the designer accept it, and if not, why. Three rounds of usability tests with four AI personas did this on the running GUI ([`usability/`](../usability/README.md)); real users are still to come.
- **Baseline (plan):** a simple rule-based fixer (e.g. grow corner radii to tool radius) on the same parts, to show what the LLM's reasoning adds.

## Risks

| Risk | Mitigation |
| --- | --- |
| A proposal passes checks but breaks function the checks don't see (stiffness, fit) | Frozen features from intent; tradeoffs stated explicitly; designer review before anything is applied |
| Preference interpretation is wrong (wrong face frozen) | Agent states assumptions; designer review; ground intent in recognized features |
| Mesh/STEP conversion drops or distorts features | Deviation report on every conversion; flag parts over ~1 mm max deviation; confirm frozen features against the original input |
| Feature recognition misreads the geometry | Run on executed geometry; geometric recognition as the source of truth; show the detected features in the UI |
| Fix loop doesn't converge or fixes interact | Bounded attempts; re-check everything after each change; hand off with the best attempt |
| Confident but wrong suggestions erode trust | Every change cites a feedback item; verification before display |
| Shop profile is incomplete | Start with one real shop and our machinist; let machinist notes cover gaps |

## Next steps (plan)

1. Enforce design intent: compare every Locked and ± Tolerance label with rev A after each change, and block a fix that breaks one (usability R3-1). Send labels to the validator as critical features.
2. Check the shop quote against real quotes, and confirm the CMU TechSpark profile's tools with the shop.
3. Confirm the AI-persona usability findings with real designers and machinists, and measure the time saved against the designer–machinist loop.
4. One geometry probe shared by the validator, cost model and GUI instead of three ([`conflicts.md`](conflicts.md) C-13).
5. A server that stores parts and shop profiles, so designer and machinist can work on the same part at different times.
6. Shop quirks and machinist notes as feedback items (step 4), and overrides written back to the profile (step 7).
7. A CAD add-in, so designers check and fix parts in the tool they model in.
