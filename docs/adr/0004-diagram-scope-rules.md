# ADR-0004: Ordered diagram scope rules and Mermaid flowcharts

- Status: Accepted
- Date: 2027-01-02

## Context

One inventory should produce several diagrams: a logical view grouped by network, a physical view of cables and power, and focused views such as power only or without PoE injectors. Diagram definitions also need to be reusable from a config file and from CLI arguments.

## Decision

Both diagram types (`logical` and `physical`) render plain Mermaid `flowchart` code. Diagrams take a list of ordered `ScopeRule`s, each with exactly one `include` or `exclude` selector. Selectors hold unanchored regexes (`re.search`) combined with AND, target one element type (`nodes`, `networks`, `links` or `power`; default `nodes`) and can also match `id`, `kind`, `name` and `tags` where applicable. Each element type starts full if no rule targets it or its first rule is `exclude`, and empty if its first rule is `include`. Links and power connections whose end nodes are not selected are dropped.

## Alternatives considered

- Rules on nodes only plus a separate `layers` option: cannot express power-only or link-only diagrams and duplicates filtering concepts.
- Duplicating multi-network nodes into every subgraph: redundant and ambiguous edges. The chosen logical view places single-network nodes inside their subgraph and multi-network nodes outside with one edge per network.
- `architecture-beta` or `block-beta` diagrams: still beta and less widely supported than `flowchart`.

## Consequences

Diagram scope is one small, ordered model shared by the library API, `diagrams.json` and the CLI. `apply_scope` returns an unvalidated copy, so dangling references after filtering (such as a VM whose host is excluded) are allowed. New diagram types add a renderer function and a `type` literal without changing scope semantics. Empty network groups use an invisible placeholder node because Mermaid renders empty subgraphs as nodes.
