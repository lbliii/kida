---
title: "Kida error codes and how to fix them"
nav_title: "Error Codes"
description: "Look up a Kida diagnostic by code and see which template, expression or render argument to change."
draft: false
weight: 50
lang: en
type: doc
tags:
- reference
- errors
- troubleshooting
keywords:
- error codes
- K-LEX
- K-PAR
- K-RUN
- K-TPL
icon: alert-triangle
---

# Kida error codes and how to fix them

Search this page for the code in your traceback. Two common errors point to
different parts of the same render call.

```python
from kida import DictLoader, Environment

env = Environment(loader=DictLoader({"base.html": "Hello, {{ name }}!"}))
template = env.get_template("base.html")
print(template.render(name="Ada"))  # Hello, Ada!
```

- [K-TPL-001](/docs/troubleshooting/template-not-found/) means the lookup
  failed. Asking for `templates/base.html` here fails because the only key
  in the loader is `base.html`.
- [K-RUN-001](/docs/troubleshooting/undefined-variable/) means rendering
  reached an undefined value. Calling `template.render()` here leaves
  `name` undefined.

Kida exceptions and static-analysis findings use the public `ErrorCode` registry
to categorize diagnostics and link to this page. Exception codes are enum
members (`exc.code.value`); analysis records expose the corresponding stable
string through `finding.code`. For full error handling guidance, see
[[docs/usage/error-handling|Error Handling]].

## Lexer Errors (K-LEX-xxx)

Lexer errors occur during tokenization of template source.

### k-lex-001

**Unclosed tag** — A `{%` or `{{` or `{#` was not closed.

Fix: Ensure every `{%` has a matching `%}`, every `{{` has `}}`, and every `{#` has `#}`.

### k-lex-002

**Unclosed comment** — A comment block `{# ... #}` was not closed.

Fix: Add the closing `#}` to the comment.

### k-lex-003

**Unclosed variable** — An output block `{{ ... }}` was not closed.

Fix: Add the closing `}}` to the expression.

### k-lex-004

**Token limit exceeded** — The template exceeded the maximum token count.

Fix: Split the template into smaller includes or simplify the template.

## Parser Errors (K-PAR-xxx)

Parser errors occur when building the template AST from tokens.

### k-par-001

**Unexpected token** — The parser encountered a token it did not expect at this position.

Fix: Check syntax around the reported line. Common causes: misplaced `{% end %}`, invalid tag name, or malformed expression.

#### Coming from Jinja2?

When you type a Jinja2-ism that Kida does not accept, the parser error suggestion points at the Kida equivalent. Common traps:

Matching explicit closers such as `{% endif %}`, `{% endfor %}`, and
`{% endblock %}` are accepted and do not trigger these migration errors.

| Jinja2 | Kida | Hint surfaced by parser |
|--------|------|------------------------|
| `{% macro name(...) %}` | `{% def name(...) %}` | "Kida uses `{% def %}` for macros" |
| `{% endmacro %}` | `{% end %}` | "Kida uses unified `{% end %}` for all blocks" |
| `{% namespace ns %}` / `namespace(count=0)` | `{% let %}` + `{% export %}` | "Kida has no `namespace()` — use `{% let %}` / `{% export %}`" |
| `{% fill name %}` | `{% slot name %}` inside `{% call %}` | "Kida has no `{% fill %}` tag" |
| `{% set x %}...{% endset %}` | `{% capture x %}...{% end %}` | "Kida uses unified `{% end %}` for block-capture" |

See [Migrating from Jinja2]({{< ref "docs/tutorials/migrate-from-jinja2" >}}) for the complete translation table.

### k-par-002

**Unclosed block** — A block tag (e.g. `{% if %}`, `{% for %}`) was not closed.

Fix: Add canonical `{% end %}` or the matching explicit closer, such as
`{% endif %}` or `{% endfor %}`, for every opening block tag.

### k-par-003

**Invalid expression** — An expression could not be parsed.

Fix: Check the expression syntax. Ensure proper operator usage, balanced parentheses, and valid filter/test syntax.

### k-par-004

**Invalid filter** — A filter name or filter arguments are invalid.

Fix: Use a valid built-in or registered filter name. Check filter argument types.

### k-par-005

**Invalid test** — A test name or test arguments are invalid.

Fix: Use a valid built-in or registered test name. Check test argument types.

### k-par-006

**Invalid identifier** — A block name, fragment name, or other identifier contains a hyphen.

Fix: Use underscores instead of hyphens. For example, `{% block settings-status %}` should be `{% block settings_status %}`.

### k-par-007

**Unsupported syntax** — A syntax construct was recognized but is not supported.

Fix: Check the error message for the specific construct. Common case: `{% set x %}...{% endset %}` block capture is not supported — use `{% let x = ... %}` or `{% capture x %}...{% end %}` instead.

`{% include %}` does not take arguments. A Jinja-style call is rejected with
`K-PAR-007` and a suggestion to import the component, then call it:

```kida
{% include "activity.html", tool="x", result=y %}
```

```text
K-PAR-007: include does not take arguments
Suggestion: Kida components are {% def %} blocks. Import and call:
{% from "activity.html" import <component> %} then
{{ <component>(tool=..., result=...) }}.
```

Replace `<component>` with the `{% def %}` name. `kida components --json`
prints that name in the `import` and `call` fields. `...` in the suggestion
is a placeholder for a value. `include` still shares the current context;
set variables with `{% let %}` before the include when you need to pass
values into a partial that is not a component. The older
`{% include "file.html" with var=value %}` hint is unchanged and still tells
you to use `{% let %}`.

## Runtime Errors (K-RUN-xxx)

Runtime errors occur during template rendering.

### k-run-001

**Undefined variable** — A variable or attribute was accessed that does not exist.

Fix: Pass the variable in the render context, use `| default(fallback)`, or check with `{% if var is defined %}`.

### k-run-002

**Filter execution error** — A filter raised an exception during execution.

Fix: Check the filter's input type and arguments. Use `| default()` for optional values.

### k-run-003

**Test execution error** — A test raised an exception during execution.

Fix: Check the test's input type and arguments.

### k-run-004

**Required value was None** — A required value (e.g. from `| require`) was None or missing.

Fix: Ensure the value is present in context or pass a valid default.

### k-run-005

**None comparison (sorting)** — `sort` or `sortattr` encountered None in a comparison.

Fix: Enable `strict_none=True` to raise, or filter out None values before sorting.

### k-run-006

**Include depth exceeded** — Too many nested `{% include %}` calls.

Fix: Reduce include nesting. Check for circular includes.

### k-run-007

**Generic runtime error** — A Python exception occurred during rendering.

Fix: Check the traceback for the underlying cause. Ensure context values have expected types.

### k-run-008

**Macro not found** — A `{% call %}` or `{{ macro_name() }}` referenced a macro/def that does not exist.

Fix: Ensure the macro is defined with `{% def %}` or imported before use. Check for typos in the name.

### k-run-009

**Key error** — A dictionary key lookup failed during rendering.

Fix: Use `dict.get(key, default)` or the `| default()` filter to handle missing keys.

### k-run-010

**Attribute error** — An attribute access failed during rendering.

Fix: Ensure the object has the expected attribute. Use optional chaining (`?.`) or `| default()` for optional attributes.

### k-run-011

**Division by zero** — A division or modulo operation encountered a zero divisor.

Fix: Guard with `{% if divisor != 0 %}` or use a default value.

### k-run-012

**Type error** — An operation received a value of the wrong type.

Fix: Check that the value has the expected type. Use filters like `| int`, `| string` to convert, or `| default()` for missing values.

### k-run-013

**Macro iteration** — A macro was used in a `{% for %}` loop (e.g. `{% for x in route_tabs %}`). This usually means a macro and a context variable share the same name; when the variable is missing, the name resolves to the imported macro.

Fix: Rename the macro to avoid collision. Use verb-prefixed names for macros (e.g. `render_route_tabs`) and noun-like names for context variables (`route_tabs`). See [[docs/syntax/functions#macro-vs-context-variable-naming|Macro vs Context Variable Naming]].

### k-run-014

**Environment garbage collected** — The `Environment` object was garbage collected while templates still reference it.

Fix: Keep a reference to the `Environment` for the lifetime of your application. Store it in a module-level variable or application state.

### k-run-015

**Template not compiled** — A template method was called before the template was compiled.

Fix: Use `env.get_template()` or `env.from_string()` to create templates. Do not construct `Template` objects directly.

### k-run-016

**No loader configured** — `get_template()` was called on an `Environment` with no loader.

Fix: Pass a loader when creating the environment: `Environment(loader=FileSystemLoader("templates/"))`.

### k-run-017

**Not in render context** — A function that requires an active render context was called outside of template rendering.

Fix: Only call `get_render_context()` or context-dependent functions during `template.render()`.

### k-run-018

**Size limit exceeded** — Template arithmetic would build a value larger than the Environment allows. Kida checks `**`, `*` (numbers and str/list/tuple repetition), `+` and `~` on sequences, `range()` and the `center`, `indent`, `batch` and `slice` filters *before* building the result, so `{{ 9 ** 9 ** 9 }}` or `{{ "a" * n }}` with a huge `n` fails immediately instead of consuming memory. The error names the limit and the template line.

Fix: Use smaller operands, or raise `Environment(max_int_bits=...)` / `Environment(max_sequence_size=...)` if the size is intentional. Pass `None` to turn a limit off.

## Template Loading Errors (K-TPL-xxx)

Template loading errors occur when resolving or loading template files.

### k-tpl-001

**Template not found** — The loader could not find the requested template.

Fix: Check the template name and path. Verify the loader configuration (e.g. `FileSystemLoader` paths).

### k-tpl-002

**Syntax error in template** — The template file contains invalid syntax.

Fix: Fix the syntax error at the reported line. See parser and lexer errors above for related codes.

### k-tpl-003

**Circular import** — Two or more templates extend or include each other in a cycle.

Fix: Restructure template inheritance to eliminate the cycle. Use a shared base template or `{% include %}` instead of circular `{% extends %}`.

### k-tpl-004

**Definition not top-level** — A `{% def %}` or `{% region %}` was declared
inside another block, loop, conditional, component, or region.

Fix: Move `{% def %}` and `{% region %}` declarations to the template top
level. Top-level declarations are visible to render, block render, component
metadata, and static validation. Nested defs are not render-block targets and
cannot be validated reliably.

### k-tpl-005

**Invalid template-root configuration** — Explicit multi-root inspection found
a missing directory, duplicate namespace, or duplicate logical template
identifier.

Fix: Give every `--root` a unique namespace, verify each directory exists, and
ensure every template has one unambiguous `namespace/relative/path` identifier.
Inspection never applies unprefixed first-loader-wins behavior.

## Security Errors (K-SEC-xxx)

Security errors occur in sandboxed environments when a template tries to access restricted resources.

### k-sec-001

**Blocked attribute** — Access to an attribute was denied by the sandbox policy.

Fix: Check the `SandboxPolicy.allowed_attributes` configuration. Add the attribute if it should be accessible, or access the data through a different path.

### k-sec-002

**Blocked type** — An object type is not allowed in the sandbox.

Fix: Check the `SandboxPolicy.blocked_types` configuration. Remove the type from the blocked list if it should be allowed, or pass only supported types in the render context.

### k-sec-003

**Range limit exceeded** — A `range()` call exceeded the sandbox's maximum allowed range size.

Fix: Reduce the range size or increase `SandboxPolicy.max_range`.

### k-sec-004

**Blocked callable** — A function or method call was denied by the sandbox policy.

Fix: Check the `SandboxPolicy.allow_calling` configuration. If calling is required, enable it only for trusted templates, or use a filter instead of calling methods directly.

### k-sec-005

**Output limit exceeded** — Rendered output exceeded `SandboxPolicy.max_output_size`.

Fix: Reduce template output size or increase `SandboxPolicy.max_output_size`. Consider paginating large datasets.

## Component Validation (K-CMP-xxx)

Component validation diagnostics are emitted by `Environment(validate_calls=True)`
and `kida check --validate-calls`. They are compile-time diagnostics for
`{% def %}` call sites, including calls to literal `{% from "..." import ... %}`
component imports. Dynamic imports are skipped because Kida cannot know the
target template at check time.

### k-cmp-001

**Component call signature mismatch** — A component call used unknown keyword
arguments, omitted required parameters, or supplied duplicate keyword
arguments.

Fix: Compare the call site with the component's `{% def %}` signature. Rename
misspelled props, add missing required props, or remove props the component does
not accept.

Example:

```kida
{% def card(title: str) %}{{ title }}{% end %}
{{ card(titl="Settings") }}
```

Use `title=` instead of `titl=`.

### k-cmp-002

**Component literal type mismatch** — A literal argument does not match the
component parameter annotation. Kida validates literal `str`, `int`, `float`,
`bool`, `None`, and simple `|` unions. Variable arguments and custom types are
documentary and skipped.

Fix: Pass a literal with the annotated type, update the annotation if the
component accepts both shapes, or move validation into Python when the value is
dynamic.

Example:

```kida
{% def badge(count: int) %}{{ count }}{% end %}
{{ badge("five") }}
```

Pass `5` or change the parameter type if string counts are intentional.

### k-cmp-003

**Component bound twice** — One template binds the same component name more
than once: a {% def %} written twice, a {% def %} plus an import of the same
name, or imports of that name from two different templates. The later binding
silently replaces the earlier one, so the earlier component is never used. When
the two come from different files, the wrong file can win without any error.

By default this is a compile error that names both sites and, for imports, the
files they resolve to. Set `Environment(duplicate_definitions="warn")` to get a
warning instead, or `"ignore"` to keep the old last-binding-wins behavior.

Fix: Rename one component, or import with an alias so both names exist.

Example:

```kida
{% from "a.html" import card %}
{% from "b.html" import card %}
```

Use `{% from "a.html" import card as card_a %}` and
`{% from "b.html" import card as card_b %}`. Importing the same component from
the same template twice is not an error.

## Privacy Findings (K-PRI-xxx)

Static privacy lint findings are conservative review signals; they never echo
secret-like literal values.

### k-pri-001

**Sensitive context path** — A template reads a context path whose name looks
sensitive. Fix: Confirm the value is intended for rendered output.

### k-pri-002

**Secret-like literal** — Template source contains a literal that resembles a
secret. Fix: Move secrets out of templates and redact fixtures.

### k-pri-003

**Sensitive value marked safe** — A sensitive-looking value bypasses escaping.
Fix: Remove `| safe` or document and enforce the sanitizer/trust boundary.

### k-pri-004

**Broad context output** — A template appears to render a broad request,
session, debug, or context object. Fix: Render only the required fields.

### k-pri-005

**Dynamic template name** — A dynamic include/import target cannot be checked
against a static privacy allowlist. Fix: Prefer literal template names when the
policy requires static proof.

## Context Contract Findings (K-CTX-xxx)

### k-ctx-001

**Missing context path** — A template dependency is absent from the provided
route/framework contract. Fix: Provide the path or explicitly mark it optional.

### k-ctx-002

**Unused context path** — Strict extra-data checking found a provided path the
template does not read. Fix: Remove it or disable extra-data checking for broad
framework contexts.

## Escape Audit Findings (K-ESC-xxx)

### k-esc-001

**Escaped output** — An output expression is protected by the active render
surface. This is an informational static observation.

### k-esc-002

**Trusted markup boundary** — `| safe` or an equivalent node bypasses escaping.
Fix: Document why the value is trusted and sanitized.

### k-esc-003

**Unescaped output** — Autoescape is disabled for an output or template block.
Fix: Enable escaping or make the trust boundary explicit.

### k-esc-004

**Trusted JSON markup** — `tojson` intentionally returns trusted JSON markup.
Its default output escapes `<`, `>`, `&` and `'` as unicode escapes, so it is safe in
script blocks and single-quoted attributes. Use `tojson(attr=true)` inside
double-quoted HTML attributes.

### k-esc-005

**Trusted attribute markup** — `xmlattr` intentionally returns trusted HTML
attribute markup. Ensure its input keys and values are appropriate for output.

## Accessibility Findings (K-A11Y-xxx)

### k-a11y-001

**Image missing alternative text** — A non-decorative `<img>` has no `alt`
attribute. Fix: Add meaningful `alt` text or an explicit decorative role.

### k-a11y-002

**Heading order skipped** — Heading levels jump by more than one. Fix: Use a
sequential document outline.

### k-a11y-003

**Document language missing** — `<html>` has no `lang` attribute. Fix: Declare
the document language.

### k-a11y-004

**Form control missing label** — A form control has no associated `<label>`,
`aria-label`, or `aria-labelledby`. Fix: Add an accessible name.

## Template Declaration Type Findings (K-TYP-xxx)

### k-typ-001

**Undeclared variable** — A template uses a variable absent from its
`{% template %}` declaration. Fix: Declare it or correct the reference.

### k-typ-002

**Unused declaration** — A declared template variable is never read. Fix:
Remove the declaration or use the intended value.

### k-typ-003

**Likely variable typo** — An undeclared variable closely resembles a declared
name. Fix: Review and apply the suggestion only when semantically correct.

## Template Path Findings (K-PATH-xxx)

### k-path-001

**Fragile same-folder template path** — A same-folder include, extends, embed,
or import uses a root-relative path. Fix: Use the suggested `./` path so moving
the folder does not require editing its internal references.

## Modularity Findings (K-MOD-xxx)

### k-mod-102

**Extraction candidate** — Several independent signals suggest that a source
region may support a typed local component boundary. Review the exact span,
contributing signals, tentative props and slots, dependencies, and related
locations before changing source. This opt-in informational diagnostic is
conservative and never supplies an automatic edit.

### k-mod-103

**Pass-through component** — A local component has exactly one same-owner
caller and only forwards an identical prop/slot interface to one downstream
component without owning markup, behavior, accessibility policy, or context.
Consider calling the downstream component directly. Keep the wrapper when it
represents a documented public, product, test, or adapter boundary. This
opt-in informational diagnostic is conservative and never supplies an
automatic edit.

## Warnings (K-WARN-xxx)

Compile-time warnings that indicate potential issues but do not prevent rendering.

### k-warn-001

**Filter precedence** — The filter pipe `|` binds tighter than the null coalescing operator `??`. This means `x ?? [] | length` is parsed as `x ?? ([] | length)`, which applies the filter only to the fallback, not the full expression.

Fix: Add parentheses to clarify intent: `(x ?? []) | length`.

### k-warn-002

**Jinja2 `set` scoping difference** — An `{% if %}` branch contains `{% set x = ... %}` whose Jinja binding is read after the block, or it targets a name already bound template-wide via `{% let x %}` or `{% export x %}`. In Kida this creates a branch-scoped value that does not leak to outer scope; in Jinja2 an `if` does not create a scope.

Fix: For a fresh name that must remain visible, use `{% let x = ... %}`. To update an existing template-wide binding, use `{% export x = ... %}`. The diagnostic is advisory and never supplies an automatic edit.

Enabled by default. Suppress with `warnings.filterwarnings("ignore", category=MigrationWarning)` or `Environment(jinja2_compat_warnings=False)`. The read-after-block analysis follows nested `if` branches, stops at unambiguous rebinding, and does not claim that assignments inside Jinja-local `for` scopes escape. Ambiguous binding origins remain unreported.

The warning is also available through `kida check`, `diagnose_source()`, and
`diagnose_directory()` with its template path, line, suggestion, and proven
confidence. It is advisory and has no automatic edit.

### k-warn-003

**Block does not override the parent chain** — A child template defines a
{% block %} that its parent chain does not have. The block does not fill a
parent slot, so it only renders when a caller invokes `render_block()` with
that name. A typo or a rename in the layout is the usual accidental case.
Frameworks that emit HTMX out-of-band swaps also define child blocks this way
and render them by name.

Only a literal {% extends "x" %} is checked, and only when the parent template
loads. Blocks defined anywhere up the inheritance chain count. The warning names
the parent file and lists the blocks it does have, and is recomputed when the
parent changes. Compile-time warnings and `kida check` share this analysis.

Fix: Rename the block to match the parent, or add it to the parent. If a
framework renders the block by name, register it with
`Environment(rendered_blocks={"title_oob"})` or
`env.register_rendered_block("title_oob")`. To suppress one site, put
`{# kida: noqa: K-WARN-003 #}` on the block tag or the line immediately
before it.

### k-warn-004

**Duplicate template import** — The same source template is imported more than
once in one file. Each extra `{% from %}` / `{% import %}` repeats work even
when the per-render import cache serves the later request.

Fix: Import the file once and list every needed name:
`{% from "components/card.html" import card, card_header %}`.

### k-warn-005

**Unjustified `with context` import** — `{% from %}` / `{% import %}` used
`with context` without an inline justification. Context-sharing imports
re-execute on every render and skip the per-render import cache.

Fix: Drop `with context` unless the imported macros need caller variables.
When they do, add `{# kida: allow with context #}` on the same or previous
line, or `{# kida: noqa: K-WARN-005 #}`.

`Environment(strict_warnings=True)` and `kida check --strict-warnings` turn
every `K-WARN-*` finding, including K-WARN-003/004/005, into an error.

## See Also

- [[docs/usage/error-handling|Error Handling]] — Exception types, format_compact(), SourceSnippet
- [[/docs/troubleshooting/undefined-variable/|Undefined Variable]] — Debugging K-RUN-001
- [[/docs/troubleshooting/template-not-found/|Template Not Found]] — Debugging K-TPL-001
