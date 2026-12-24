# Reusing `virtuoso-bridge-lite` SKILL API as a Library

**Default rule:** do not hand-write raw Cadence SKILL boilerplate when
`virtuoso-bridge-lite` already provides a tested SKILL API builder or client
operation. Import `virtuoso_bridge` as your primary SKILL library, compose
scripts or run operations through it, and reserve custom `.il` code for
uncovered Cadence APIs or standalone CIW helper libraries.

## Library map (`virtuoso_bridge`)

| Layer | Module / Entrypoint | Key SKILL API functions to reuse |
| --- | --- | --- |
| **Execution & decoding** | `virtuoso_bridge` | `VirtuosoClient.from_env(profile=...)`, `client.execute_skill(...)`, `client.execute_operations(cmds)`, `client.fetch(expr, fields)`, `client.fetch_one(...)`, `client.load_il(...)`, `decode_skill_output`, `virtuoso_bridge.virtuoso.skill_output.parse_sexpr` |
| **Core SKILL builders** | `virtuoso_bridge.virtuoso.ops` | `q`, `escape_skill_string`, `skill_point`, `skill_point_list`, `default_view_type_for`, `open_cell_view`, `require_view_skill`, `open_window`, `close_windows`, `save_current_cellview`, `close_current_cellview` |
| **Atomic composition & error safety** | `virtuoso_bridge.virtuoso.basic.composition` | `compose_skill_script(commands, wrap_in_progn=True)`, `protected_skill(body, cleanup)` (preserves `errset.errset` across `unwindProtect` cleanup!), `reported_nil_skill(call)` |
| **Schematic SKILL API** | `virtuoso_bridge.virtuoso.schematic` | `client.schematic.create/modify/check_and_save`, `schematic_create_inst_by_master_name`, `schematic_create_pin`, `schematic_create_wire`, `schematic_create_wire_label`, `schematic_label_instance_term`, `schematic_wire_instance_terms_labeled`, `schematic_check`, `schematic_export_netlist_skill`, `params.set_instance_params` |
| **Layout SKILL API** | `virtuoso_bridge.virtuoso.layout` | `client.layout.create/modify`, `layout_create_rect`, `layout_create_path`, `layout_create_label`, `layout_create_polygon`, `layout_create_param_inst`, `layout_create_via_by_name`, `layout_create_simple_mosaic`, `layout_read_geometry`, `layout_read_summary`, `layout_fit_view`, `xstream_export_gds_skill` |
| **Symbol SKILL API** | `virtuoso_bridge.virtuoso.symbol` | `client.symbol.create/modify`, `symbol_create_pin`, `symbol_create_rect`, `symbol_create_line`, `symbol_set_term_order`, `symbol_check`, `symbol_read_ports_skill` |
| **Maestro / ADE SKILL API** | `virtuoso_bridge.virtuoso.maestro` | `client.maestro.open_gui_session`, `create_test`, `set_analysis`, `add_output`, `set_var`, `setup_corner`, `run_and_wait`, `read_results`, `write_script` |
| **Library & Dialog guard** | `client.library`, `client.dialogs` | `client.library.*`, `client.dialogs.enable_guard()`, `client.dialogs.inspect()` |
| **Doc verification** | `VirtuosoClient` / CLI | `client.find_skill(...)`, `client.get_skill_more_info(...)`, `client.search_docs(...)`, `virtuoso-bridge doc-info / skill-find / skill-info / doc-search` |

## Pattern 1: Compose `.il` procedures from bridge SKILL builders

Instead of hand-escaping strings and manually writing `unwindProtect` error
preservation in raw SKILL, compose procedures using `virtuoso_bridge`'s
builders and validate the generated `.il` with `skilldev.py`:

```python
from virtuoso_bridge.virtuoso.basic.composition import (
    compose_skill_script,
    protected_skill,
)
from virtuoso_bridge.virtuoso.ops import (
    close_current_cellview,
    open_cell_view,
    q,
    require_view_skill,
)

def build_read_symbol_il(lib: str, cell: str, view: str = "symbol") -> str:
    body = compose_skill_script([
        require_view_skill(lib, cell, view),
        open_cell_view(lib, cell, view=view, mode="r"),
        protected_skill(
            "list(cv~>libName cv~>cellName cv~>viewName)",
            close_current_cellview(),
        ),
    ])
    return f"procedure(demoBridgeReadSymbol()\n  let((cv)\n{body}\n  )\n)\n"
```

See the runnable example in [examples/bridge-compose/build_and_test.py](../examples/bridge-compose/build_and_test.py).

## Pattern 2: Drive live fixtures through bridge ops, test custom `.il` with `skilldev.py`

When testing a custom SKILL helper against a real cellview:

1. Use `client.schematic.create(...)` / `client.layout.create(...)` /
   `client.symbol.create(...)` to build and inspect scratch fixtures (instead
   of writing raw `schCreate*` / `leCreate*` setup code in your test `.il`).
2. Run `skilldev.py test my_helper.il my_helper_tests.il --profile <name> --guard --json`
   to execute your custom `.il` assertions inside Virtuoso.
3. Read back attributes in one round-trip with `client.fetch(...)` /
   `client.fetch_one(...)` and `parse_sexpr` / `decode_skill_output`.

## When to write raw SKILL `.il`

Write custom `.il` code only when:

- `virtuoso-bridge-lite` does not expose a builder for the Cadence API you
  need (verify first via `virtuoso-bridge skill-find` / `skill-info`);
- the deliverable must run standalone inside a Virtuoso CIW (`load("foo.il")`)
  without Python on the client side;
- you are writing a tight inner loop that would suffer round-trip latency if
  driven step-by-step from Python.
