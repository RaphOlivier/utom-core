# utom-core

Prototype implementation of **UTOM Core v0.1** and of the **UTOM Geometry v0.1**
interpreter.

UTOM (Universal Technical Object Model) is an open, extensible data model to
define, compose and reconstruct technical objects (mechanical parts, buildings,
electronics, industrial machines) from parametric definitions. The UTOM file
contains the recipe needed to regenerate the geometry; pre-built files such as
STEP or IFC are derived outputs only, never the source of truth.

**Status: prototype, under active design. This is not a published
specification and nothing here claims normative compliance.**

## Contents

- `utom_core.py` — identity (UUIDv7 URNs), canonical JSON serialization with
  SHA-256 digests, typed properties with QUDT units and mandatory provenance,
  immutable versions (semver + digest), linked/embedded/hybrid dependencies
  verified by digest, non-destructive overlays. Includes 8 acceptance tests.
- `utom_geometry.py` — declarative geometry recipe interpreter: typed JSON
  expression trees (no eval), deterministic topological execution, change
  propagation (only affected nodes recompute), named datums instead of
  face/edge indices, including externally declared datums targeted through
  `datumNode`, mock backend with analytical metrics. Includes 19 acceptance
  tests.
- `utom_build123d.py` — real build123d backend for the Geometry lot 1 catalog
  (soft dependency: core and geometry never import it). Planar datums work in
  any orientation: chamfer/fillet select the edges lying in the target plane
  and drill penetrates along the opposite of the plane normal; `datumPlane`
  accepts an arbitrary origin and normal. Every result carries topological
  metrics (face, edge and vertex counts) used by the golden tests. Analytic
  golden tests (exact volumes, bounding boxes, exact topology of the
  primitives) and the M8x30 screw demonstrator (ISO 4017).
  Includes 19 acceptance tests; requires `pip install build123d`.
- `utom_family_iso4017.py` — first "family": a standard dimension table
  (ISO 4017 hexagon head screws, M3–M30, with its open-data source), a
  recipe generator, and acceptance tests **auto-generated for every size**
  (analytic volumes, propagation, parameter rules). Threads are not modeled
  in v0.1 (nominal shank); end chamfer (ISO 4753) pending its table.
  **Dimension data comes from a non-official source: verify against the
  published standard before machining.** Includes 6 acceptance tests
  (covering all 15 sizes).
- `utom_family_iso4762.py` — second family, same pattern: ISO 4762 /
  DIN 912 socket head cap screws, M3–M30 (12 sizes; the standard defines no
  M18/M22/M27). The hex socket is modeled by subtracting a hex prism from
  the cylindrical head at the tabulated minimum key engagement (simplified;
  real sockets are deeper). Threads not modeled in v0.1. **Dimension data
  from a non-official source: verify before machining.** Includes 6
  acceptance tests (covering all 12 sizes).
- `utom_family_bracket.py` — first sheet-metal family: a 90° corner bracket
  bent from flat stock by the declarative `bend` op (analytic in the mock,
  real solid in build123d), with two clearance holes per wing placed through
  external `datumPlane` datums (`datumNode` targeting). Size table = typical
  commercial de-facto sizes (30/40/50/60/80 wings): **no ISO standard covers
  this hardware; verify dimensions against the supplier datasheet before
  machining.** Includes 6 acceptance tests (covering all 5 sizes).

## Usage

Run the acceptance tests (plain commands, no dependencies):

    python3 utom_core.py             # expected: 8 PASS lines
    python3 utom_geometry.py         # expected: 19 PASS lines
    python3 utom_family_iso4017.py   # expected: 6 PASS lines
    python3 utom_family_iso4762.py   # expected: 6 PASS lines
    python3 utom_family_bracket.py    # expected: 6 PASS lines

Optional real-geometry backend:

    pip install build123d
    python3 utom_build123d.py        # expected: 19 PASS lines

## Design rules

- Physical values always carry a QUDT unit; bare numbers are rejected.
- Every value carries provenance; published versions are immutable.
- Geometry is regenerated from declarative recipes; no arbitrary embedded code.
- Standards and dictionaries (ISO, IEC, ECLASS, bSDD, QUDT, IFC, STEP) are
  referenced and linked, never duplicated or replaced.

## License

- Code: Apache-2.0 (see LICENSE and NOTICE).
- Specification and schemas: CC-BY-4.0 (documents maintained outside this
  repository for now).
- Library data (future): CC0 or CC-BY-4.0. Never GPL for data.
