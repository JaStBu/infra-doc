# Derive physical and logical Mermaid diagrams

Status: ready
Source: https://github.com/JaStBu/infra-doc/issues/16

## Goal and scope

Generate plain Mermaid diagram code from a validated `Inventory`: one diagram as a string, or several as `{diagram-id: code}`. Diagrams are created through the library API and a new `infra-doc diagram` CLI command. The command takes either all parameters as arguments or a `diagrams.json`, which loads the data once for several diagrams. Ordered `include`/`exclude` rules limit what a diagram shows. Examples get a `data/` folder, a README with the generated diagrams, and a script that keeps those diagrams up to date.

In scope:
- Diagram type `logical`: Mermaid `flowchart` with one `subgraph` per network; nodes grouped by their networks.
- Diagram type `physical`: Mermaid `flowchart` with the cables between physical ports (port names as edge labels) and the power connections.
- Scope rules (`include`/`exclude`, evaluated in order) on nodes, networks, links and power.
- Library API, the CLI command `infra-doc diagram`, the `diagrams.json` format.
- Example restructuring, example READMEs, and `examples/script/update_readme.py` with `--check` (usable as a CI step).

Out of scope:
- Mermaid styling and pretty-print options (classes, icons, themes, direction options, labels with kind or addresses).
- Diagrams that combine physical and logical information. The design leaves room for them: a new `type` value plus a renderer function, with the same scope.
- Storing diagram parameters or updating diagrams downstream (downstream-specific).
- A JSON Schema for `diagrams.json`.
- Any change to `.github/**` (repo rule). The owner adds the CI step that runs the update script with `--check`; the PR description proposes the command.
- A pytest test that fails when the example READMEs are stale (owner decision: enforcement is the workflow step).
- Changes to the inventory model or to `schema/inventory.schema.json`.

## Acceptance criteria

1. `render_diagram(inventory, spec)` returns Mermaid code for a `DiagramSpec` (`id`, `type: logical | physical`, `scope: list[ScopeRule]`). `render_diagrams(inventory, specs)` returns `dict[str, str]` in spec order. Duplicate spec IDs are rejected by `DiagramConfig` validation.
2. Output is deterministic (inventory order) and starts with `flowchart LR`. Mermaid IDs are `n_<id>` for nodes and `net_<id>` for networks, encoded without collisions (`_` → `__`, `-` → `_h`). Labels are `name`, or the ID when there is no name, in double quotes. Node, subgraph and edge labels are escaped with Mermaid entity codes so that they render literally: first `#` → `#35;`, then `"` → `#quot;`, `<` → `#lt;`, `>` → `#gt;`, `&` → `#amp;`. Example: `Router <Core>` renders as `Router <Core>`, `Chassis #35;` as `Chassis #35;`.
3. **physical**:
   - Every selected non-VM node is a Mermaid node.
   - Every selected link between two `physical` interfaces whose two end nodes are selected becomes `a ---|"<port a> - <port b>"| b`, e.g. `n_modem ---|"eth0 - ether1"| n_fw1`.
   - Every selected power connection with both end nodes selected becomes `source -.->|"<label>"| target`. The label is the source port for `mains` (no label without a port) and `poe <source port>` for `poe`.
   - VMs and virtual links never appear.
4. **logical**:
   - A node's networks are the union of `untagged` and `tagged` over its interfaces, limited to selected networks, in the order of `inventory.networks`.
   - Each selected network that has at least one node becomes `subgraph net_<id>["<label>"] … end`.
   - A network whose nodes all have several networks (no node placed inside) still renders as a subgraph: it gets an invisible placeholder as its only content, `p_<encoded id>[" "]` followed by `style p_<encoded id> fill:none,stroke:none` (same encoding as criterion 2, 4-space indent). Shared nodes stay outside. Mermaid renders an empty subgraph as an ordinary node, which the placeholder prevents.
   - A node with exactly one network is placed inside that subgraph. A node with several networks is placed outside, with one edge `n_<id> --- net_<net>` per network.
   - Nodes without a selected network are omitted.
5. Scope (`ScopeRule` = exactly one of `include: Selector` / `exclude: Selector`):
   - A selector targets one element type. The key `nodes`, `networks`, `links` or `power` sets the type and holds a regex on the element key (node or network ID; for links and power: matches if either endpoint string matches, e.g. `"ups1:out1"`). Without one of these keys the type is `nodes`.
   - The attribute keys `id` (same as the type key), `kind` (nodes only), `name` and `tags` (nodes and networks; `tags` matches if any tag matches) are regexes, combined with AND.
   - Regexes use `re.search` (unanchored), so `.` matches every non-empty value and `^poe` matches every value that starts with `poe`. Nothing is rewritten. A missing `name` never matches.
   - Evaluation per element type: the type starts full if no rule targets it or its first rule is `exclude`, and empty if its first rule is `include`. Rules are then applied in order.
   - Example: `[{include: {nodes: "."}}, {exclude: {kind: "^poe"}}]` yields all nodes except `poe_injector`, and links and power between the remaining nodes.
   - Example: `[{exclude: {links: "."}}]` is a power-only physical diagram; `[{exclude: {power: "."}}]` is a network-only one.
   - Invalid combinations (no key, two type keys, `kind` on a non-node type, `name`/`tags` on links or power) and invalid regexes are validation errors. This includes regexes that make `re.compile` raise `OverflowError` (e.g. `a{4294967296}`): CLI arguments exit 2, config files exit 1 with the normal `<file>: <loc>: <msg>` diagnostic; no traceback.
   - `Selector` and `ScopeRule` are immutable (`frozen=True`): assigning a field raises `ValidationError`. Matching always uses the current field values, so a copy made with `model_copy(update=...)` filters by the updated regex.
6. `apply_scope(inventory, rules) -> Inventory` returns a filtered copy (not revalidated). Renderers only use its result.
7. CLI:
   - `infra-doc diagram <path> --type {logical,physical} [--include KEY=REGEX]... [--exclude KEY=REGEX]...` prints one diagram. The relative order of `--include`/`--exclude` is kept; each option is one selector with one key.
   - `infra-doc diagram --config FILE [--id ID] [<path>]` reads `diagrams.json` (`{"data": "<path relative to the file>", "diagrams": [DiagramSpec...]}`), loads the data once and prints the JSON dict `{id: code}`, or only the code of `--id`. A `<path>` overrides `data`.
   - Exit codes: 0 ok; 1 invalid inventory, invalid config file (unreadable, bad JSON, duplicate keys, schema errors) or unknown `--id`, with messages on stderr; 2 usage errors (missing `--type`/data, `--type`/`--include`/`--exclude` together with `--config`, malformed `KEY=REGEX`, invalid selector).
8. Example data lives in `examples/simple/data/` and `examples/extended/data/` (same substructure). `$schema` paths are updated and the data still loads and validates.
9. `examples/simple/README.md` documents CLI-argument diagrams (logical, physical). `examples/extended/README.md` documents `examples/extended/diagrams.json` with at least `logical`, `physical`, `power` (links excluded) and `network` (power excluded, `poe` kinds excluded). Both show the generated code in ```` ```mermaid ```` blocks between hidden `infra-doc-diagram` markers: `<!-- infra-doc-diagram <args> -->` … `<!-- /infra-doc-diagram -->`. The simple README passes all diagram arguments in the marker; the extended README uses `--config diagrams.json --id <id>`.
10. `uv run python examples/script/update_readme.py [--check] FILE...` regenerates every marked block. With `--check` it writes nothing, lists stale files and exits 1. A start marker before the current block is closed is an error naming the file and the line of the unclosed block (exit 1, file unchanged); it never swallows prose or the next block. It exits 0 when all files are current. After generation, `--check` on both example READMEs exits 0.
11. No pytest test checks whether the committed example READMEs are current; that is left to a workflow step added by the owner. The script's own behaviour is covered by tests on temporary copies.
12. `uv run pytest` and `sast-hub run` pass.

## Relevant files

To create:
- `src/infra_doc/scope.py`: `Selector`, `ScopeRule`, `apply_scope`.
- `src/infra_doc/diagram.py`: `DiagramSpec`, `DiagramConfig`, `render_diagram`, `render_diagrams`, private `_physical`, `_logical`, `_mermaid_id`, `_label`, `_node_networks`.
- `tests/test_scope.py`, `tests/test_diagram.py`.
- `examples/simple/README.md`, `examples/extended/README.md`, `examples/extended/diagrams.json`.
- `examples/script/update_readme.py`.
- `docs/adr/0004-diagram-scope-rules.md` (via the `write-adr` template conventions of the existing ADRs).

To change:
- `src/infra_doc/cli.py`: `diagram` subcommand.
- `src/infra_doc/__init__.py`: exports.
- `tests/test_cli.py`, `tests/test_examples.py`.
- Move (`git mv`): `examples/simple/inventory.yaml` → `examples/simple/data/inventory.yaml`; `examples/extended/{networks.yaml,power.yaml,physical/,virtual/}` → `examples/extended/data/…`. Add one `../` to each `$schema` path (yaml comment line and the `$schema` key in `kubernetes.json`).
- `README.md`, `docs/usage.md`, `docs/architecture.md`.

Must not be touched: `.github/**`, `opencode.json(c)`, `.opencode/**`, `.agents/agent-hub.json`, `tools.json`, `renovate.json`, `secops.json`, `sast.json`, `schema/inventory.schema.json` (model unchanged), `src/infra_doc/model.py`, `validation.py`, `loader.py`.

## Implementation phases

Phases 1–5 are implemented on the branch (commits `66a0963`, `a863121`, `b9c3025`, `6181cc6`, `7817b7d`). Do not redo them; implement **Phase 6** only. Phases 1–5 stay as the reference for the design.

### Phase 1: scope

- `scope.py`, importing only `model`.
  - Pydantic models with `extra="forbid"` (reuse `model._Model`).
  - `Selector`: fields `nodes`, `networks`, `links`, `power`, `id`, `kind`, `name`, `tags`, all `str | None`.
  - `model_validator(mode="after")`: checks the rules of criterion 5 and compiles every regex with `re.compile`; a `re.error` becomes `ValueError("invalid regex '<p>': <msg>")`.
  - Property `target -> Literal["nodes","networks","links","power"]`.
  - `ScopeRule`: `include: Selector | None`, `exclude: Selector | None`, exactly one set.
  - `apply_scope(inventory, rules: Sequence[ScopeRule]) -> Inventory`:
    - Per target: compute the initial set (criterion 5), then apply matching rules in order, on indices so that duplicates and order are kept.
    - Then drop links and power whose end node is not selected.
    - Return `inventory.model_copy(update={...})`; clusters stay unchanged.
- `tests/test_scope.py`, using inline inventories via `build_inventory([("t", {...})])`:
  - the issue example (poe excluded); first rule `exclude`; no rules means everything.
  - Order matters (`include a, exclude a` vs `exclude a, include a`).
  - Unanchored matching (`.`, `^poe`); `tags` any-match; missing `name`.
  - Link and power endpoint matching; edges dropped with their nodes.
  - Every invalid selector combination and an invalid regex raise `ValidationError`.
- Checks: `uv run pytest tests/test_scope.py`; `sast-hub run`.

### Phase 2: Mermaid rendering

- `diagram.py`, importing `model` and `scope`.
  - `DiagramSpec(id: Id, type: Literal["logical","physical"], scope: list[ScopeRule] = [])`.
  - `DiagramConfig(data: str | None = None, diagrams: list[DiagramSpec] = Field(min_length=1))`; a validator rejects duplicate `id`s.
  - `render_diagram(inventory, spec) -> str`: `apply_scope`, then dispatch on `spec.type` through a `dict[str, Callable[[Inventory], str]]`. This dict is the extension point for new types.
  - `render_diagrams(inventory, specs: Sequence[DiagramSpec]) -> dict[str, str]`.
  - Lines are indented by 2 spaces; the output ends without a trailing newline.
  - `_physical` and `_logical` follow criteria 2–4. Link ends are checked for `physical` type through a name → interface lookup per node, like `validation._Index`.
- `tests/test_diagram.py`:
  - Exact expected strings for small inventories: physical with a cable, mains with and without a port, poe; VM and virtual link skipped.
  - Logical with a single-network node inside, a multi-network node outside with edges, a node without network omitted, an empty network omitted.
  - ID encoding (`a-b` vs `a_b`, reserved word `end` → `n_end`); label escaping.
  - `render_diagrams` order; duplicate IDs rejected.
  - A smoke test on `examples/extended/data` (both types, non-empty, every non-VM node in physical).
- Checks: `uv run pytest`; `sast-hub run`.

### Phase 3: CLI and public API

- `cli.py`: subparser `diagram` with:
  - optional positional `path`, `--type`, and `--include`/`--exclude`: a custom `argparse.Action` appends `("include"|"exclude", "KEY=REGEX")` to one shared `dest` so the order is kept.
  - `--config`, `--id`.
- The config is read with `json.loads(..., object_pairs_hook=loader._unique_object)`. `data` is resolved relative to the config file's directory.
- Map config `ValidationError`s to stderr lines `<file>: <loc>: <msg>` (exit 1). Selector errors from CLI arguments go through `parser.error` (exit 2).
- `InventoryError` is handled as in `validate`. Output: code, or `json.dumps(result, indent=2)`.
- Update the module docstring and parser description ("Validate infra-doc inventories and generate diagrams.").
- `__init__.py`: export `DiagramConfig`, `DiagramSpec`, `ScopeRule`, `Selector`, `apply_scope`, `render_diagram`, `render_diagrams` (alphabetical in `__all__`).
- `tests/test_cli.py`:
  - single diagram to stdout; include/exclude order from arguments.
  - Config with `data` relative to the file; `--id`; `<path>` overrides `data`; output parses as JSON with the spec IDs.
  - Exit codes 1 (bad JSON, duplicate key, schema error, unknown id, invalid inventory) and 2 (the usage cases of criterion 7), parametrized like `test_usage_errors`.
- Checks: `uv run pytest`; `sast-hub run`.

### Phase 4: examples

- Move the data (see *Relevant files*) and fix the `$schema` paths. Update `EXAMPLES` uses in `tests/test_examples.py` to `…/simple/data` and `…/extended/data`.
- `examples/script/update_readme.py`, stdlib plus `infra_doc`:
  - Block syntax: a start line `<!-- infra-doc-diagram <args> -->`, an end line `<!-- /infra-doc-diagram -->`, and in between generated content: ```` ```mermaid ````, the code, ```` ``` ````.
  - The marker name `infra-doc-diagram` is a stable, documented identifier; do not change it later without migrating existing READMEs.
  - `<args>` are split with `shlex.split`, prefixed with `diagram`, and passed to `infra_doc.cli.main`. This runs inside `contextlib.chdir(<markdown dir>)` and `contextlib.redirect_stdout`, so relative paths are relative to the README.
  - A non-zero exit or an unclosed block fails with a message naming the file and the line.
  - `main(argv) -> int` with `--check`; `if __name__ == "__main__": sys.exit(main())`.
  - One script serves both examples, because the markers carry the arguments.
- `examples/simple/README.md`: data summary, the commands (`uv run infra-doc diagram data --type logical`, `… --type physical`), two marked blocks (`<!-- infra-doc-diagram data --type logical -->`, `<!-- infra-doc-diagram data --type physical -->`).
- `examples/extended/diagrams.json`: `data: "data"` and the specs of criterion 9.
- `examples/extended/README.md`: explains the config and its scope rules, shows `uv run infra-doc diagram --config diagrams.json`, and has one marked block per diagram (`--config diagrams.json --id <id>`).
- Generate the blocks: `uv run python examples/script/update_readme.py examples/simple/README.md examples/extended/README.md`.
- `tests/test_examples.py`: load the script via `importlib.util.spec_from_file_location`. Only in `tmp_path` (a small README with a marker pointing at copied or inline data): a stale copy gives 1 and stays unchanged with `--check`, is fixed without `--check`, and then `--check` gives 0; an unclosed block and a failing command give a non-zero exit. Do **not** run `--check` on the committed example READMEs in pytest.
- Checks: `uv run pytest`; `sast-hub run`; `uv run python examples/script/update_readme.py --check examples/simple/README.md examples/extended/README.md` exits 0.

### Phase 5: documentation

- Apply *Documentation impact*. Write ADR-0004.
- Checks: `uv run pytest`; `sast-hub run`; re-run the update script with `--check`.

### Phase 6: review fixes (PR #23 review, 6 findings)

1. **Empty subgraphs** (blocker, `diagram.py` `_logical`): when a network is emitted but no node has it as its only network, append inside the subgraph `p_<encoded>[" "]` and `style p_<encoded> fill:none,stroke:none` (criterion 4). Reuse `_mermaid_id("p", network.id)`.
   - `tests/test_diagram.py`: exact-string test with two networks whose only member is a multi-network node; both subgraphs contain the placeholder, the node stays outside with two edges. Extend `test_logical_exact` expectations only if they change (they should not: `lan`/`iot` have single-network members).
2. **Nested start marker** (`examples/script/update_readme.py` `_update_file`): while scanning for the end marker, a line matching `_START` raises `UpdateError(f"{path}:{index + 1}: unclosed infra-doc-diagram block")` (line of the open block). No write happens because the error is raised before `write_text`.
   - `tests/test_examples.py`: README with block 1 missing its end marker, prose, then a complete block 2; exit non-zero, stderr names the file and `:1:`, file content unchanged.
3. **Mutable selectors** (`scope.py`): set `model_config = ConfigDict(frozen=True)` on `Selector` and `ScopeRule` (pydantic merges it with `_Model`'s config). Remove the `_patterns` private cache; `_matches_any`/`_matches_name_and_tags` compile the current field value via a helper `_pattern(field) -> re.Pattern[str] | None` using `re.compile` (the `re` module caches). The validator still compiles every regex once to report errors.
   - `tests/test_scope.py`: assigning `rule.include.nodes` raises `ValidationError`; `selector.model_copy(update={"nodes": "^ups1$"})` used in a rule selects `ups1`, not `router`.
4. **Invalid regex errors** (`scope.py` validator): catch `(re.error, OverflowError)` and raise `ValueError("invalid regex '<p>': <msg>")`.
   - `tests/test_scope.py`: `a{4294967296}` raises `ValidationError`. `tests/test_cli.py`: `--include nodes=a{4294967296}` exits 2 (add to the usage-error parametrization); a config file with that regex exits 1 with `<file>:` on stderr and no `Traceback`.
5. **Label escaping** (`diagram.py` `_escape`): apply the replacements of criterion 2 in that order (`#` first). It is already used for node, network and edge labels; keep it the single escape function.
   - `tests/test_diagram.py`: node name `Router <Core>` → `"Router #lt;Core#gt;"`; node name `Chassis #35;` → `"Chassis #35;35;"`; `A & B` → `"A #amp; B"`; a network name with `<`/`#` in a subgraph label; a port name with `<`/`#` in a cable edge label and a power edge label. Update `test_id_encoding_and_label_escaping` if needed (`#quot;` unchanged).
6. **CLI syntax in docs**: `docs/usage.md` CLI table: `infra-doc diagram --config FILE [--id ID] [<path>]`. Check `cli.py` help strings and `README.md` for the same wording (none found at planning time).
- Regenerate the README blocks: `uv run python examples/script/update_readme.py examples/simple/README.md examples/extended/README.md` (the extended logical diagram gains placeholders if `mgmt`/`clients` have no single-network member).
- Apply the Phase 6 items of *Documentation impact*.
- Checks: `uv run pytest`; `sast-hub run`; `uv run python examples/script/update_readme.py --check examples/simple/README.md examples/extended/README.md` exits 0.

## Verification

1. `uv run pytest`: all tests pass, including the new scope, diagram, CLI and update-script tests.
2. `sast-hub run`: no findings.
3. `uv run infra-doc validate examples/extended/data` and `uv run infra-doc validate examples/simple/data`: valid, exit 0.
4. `uv run infra-doc diagram examples/simple/data --type physical`: Mermaid code starting with `flowchart LR`, exit 0.
5. `uv run infra-doc diagram examples/extended/data --type physical --include nodes=. --exclude kind=^poe`: no `n_injector1`, no edge to it.
6. `uv run infra-doc diagram --config examples/extended/diagrams.json`: a JSON object with the keys `logical`, `physical`, `power`, `network`.
7. `uv run infra-doc diagram --config examples/extended/diagrams.json --type logical`: exit 2.
8. `uv run python examples/script/update_readme.py --check examples/simple/README.md examples/extended/README.md`: exit 0. `grep -c 'infra-doc-diagram' examples/*/README.md`: every block has a start and an end marker.
9. *Manual:* paste each generated block into the Mermaid Live Editor (Mermaid 11.x), or view the README on GitHub. Every diagram renders without syntax errors; in the extended logical diagram `mgmt` and `clients` render as groups (not as plain nodes) and the placeholders are invisible.
10. `git status`: no changes under `.github/` or other protected paths, and no change to `schema/inventory.schema.json`.
11. *Manual:* render `uv run infra-doc diagram <tmp data> --type physical` for an inline inventory with node name `Router <Core>`, a node named `Chassis #35;` and a port `eth<0>`: labels show exactly these strings.
12. `echo '{"diagrams":[{"id":"x","type":"physical","scope":[{"include":{"nodes":"a{4294967296}"}}]}]}' > /tmp/opencode/d.json && uv run infra-doc diagram --config /tmp/opencode/d.json examples/simple/data`: exit 1, one diagnostic line, no traceback. `uv run infra-doc diagram examples/simple/data --type physical --include 'nodes=a{4294967296}'`: exit 2.

## Assumptions, risks, open points

Open points: none. The owner's decisions (PR #23 review):
1. **Scope syntax and semantics** (criterion 5): confirmed as specified (ordered include/exclude, per-type initial state, unanchored `re.search`).
2. **Logical grouping** (criterion 4): confirmed. A node is in a network if any interface has it in `untagged`/`tagged`. Multi-network nodes (router, trunk switch) sit outside the subgraphs with edges. Nodes without networks (grid, UPS, ISP) are omitted.
3. **Physical diagram** (criterion 3): confirmed. One `flowchart` with cables and power; via scope it can be network only, power only, or network + power.
4. **"Keep diagrams up to date":** changed from the earlier default. No pytest staleness test; the owner adds a workflow step. The PR description proposes `uv run python examples/script/update_readme.py --check examples/simple/README.md examples/extended/README.md`.
5. **Markers and script:** confirmed. One generic script. The hidden marker is named `infra-doc-diagram` (start `<!-- infra-doc-diagram <args> -->`, end `<!-- /infra-doc-diagram -->`) and holds the diagram arguments. The simple example uses CLI arguments; the extended example uses `diagrams.json`. File name `README.md` (repo convention).

Review of the implementation (PR #23, six findings; owner: fix all): handled in Phase 6 and in criteria 2, 4, 5, 7 and 10. Decisions made for the fixes:
- Empty subgraphs get an invisible placeholder node plus one `style` line. This is the only styling in the output and is functional, not a pretty-print option; styling stays out of scope.
- Selectors are made immutable *and* match on current field values (no cached patterns). Immutability blocks unvalidated assignment; lazy compiling keeps `model_copy(update=...)` consistent.
- Label escaping uses Mermaid entity codes, which replaces the earlier quote-only escaping (criterion 2 changed).
- `--config` is required for config mode; there is no default discovery of `./diagrams.json` (docs fixed, behaviour unchanged).

Assumptions and risks:
- Without the pytest staleness test, stale example READMEs are caught only once the owner's workflow step exists. Until then, run the `--check` command manually.
- Mermaid identifier pitfalls (`end`, IDs starting with `o`/`x` after `---`, hyphens) are avoided by the prefixes and the encoding. Still do the manual render check (verification 9).
- In `diagrams.json`, selectors are JSON objects and may have several keys. On the CLI, each option is one key, because regexes may contain `,`.
- The update script runs `cli.main` once per block, so the extended data is loaded per block. This is cheap. Load-once is provided by `--config` and `render_diagrams`.
- Mermaid entity decoding and the placeholder workaround were checked against Mermaid 11.17.2 by the reviewer only for the failure; the fix is confirmed by the manual render checks (verification 9, 11). If GitHub's Mermaid version differs, re-check there.
- `apply_scope` returns an unvalidated subset; dangling references (e.g. a VM whose host was excluded) are allowed in that subset.
- `examples/script/` is outside the `sast.json` paths (`src`, `tests`). It is checked only through its tests on temporary copies. Changing `sast.json` is not allowed.
- Moving example files changes the paths shown in the docs. There are no links to the individual files outside README and `docs/usage.md`.

## Documentation impact

Phases 1–5 applied the items below. Phase 6 adds:
- `docs/usage.md`: CLI table row `infra-doc diagram --config FILE [--id ID] [<path>]`. *Diagrams* section: networks whose nodes all have several networks still render as a group (invisible placeholder); labels are escaped with Mermaid entity codes so names render literally; selectors are immutable. Examples section: a start marker before the previous block's end marker is an error.
- `docs/adr/0004-diagram-scope-rules.md`: add one consequence line: empty network groups use an invisible placeholder node because Mermaid renders empty subgraphs as nodes.

Original items:

- `README.md`: replace "Diagrams are not generated yet" with a short description of logical and physical Mermaid diagrams, and add a `uv run infra-doc diagram … --type physical` line to the minimal example. Point the example links at the example READMEs.
- `docs/usage.md`:
  - API table: `render_diagram`, `render_diagrams`, `apply_scope`.
  - CLI table: `infra-doc diagram`, with output and exit codes.
  - New section "Diagrams": types, `diagrams.json` format, scope rules with the examples from criterion 5.
  - Examples section: new `data/` paths, the READMEs, the `infra-doc-diagram` marker syntax, and the update script with `--check` (exit 1 on stale files; intended for a CI step).
- `docs/architecture.md`:
  - Modules table: `scope.py`, `diagram.py`; `cli.py` now also has `infra-doc diagram`.
  - Dependency direction: `cli → loader → validation → model`, and `cli → diagram → scope → model`.
  - Extension points: **Diagram type** (a renderer function plus a `type` literal in `diagram.py`) and **Scope key** (in `Selector`).
- `docs/data-model.md`, "Deriving the logical view": add the node-to-network membership rule used by logical diagrams.
- `docs/adr/0004-diagram-scope-rules.md`: ordered include/exclude rules with per-type initial state and unanchored regexes, Mermaid `flowchart` for both types. Alternatives considered: rules on nodes only with a separate `layers` option; duplicating multi-network nodes per subgraph; `architecture-beta`/`block-beta` (still beta).
