# Kida reference

Checked against this repository's source. Package `kida-templates`, import `kida`, CLI entry point `kida` (`kida.cli:main`). Python `>=3.14`.

## Python

```python
from kida import Environment, FileSystemLoader, Markup
from kida import TemplateError, TemplateSyntaxError, TemplateRuntimeError
from kida import TemplateNotFoundError, UndefinedError
```

| Call | Notes |
| --- | --- |
| `Environment(loader=None, autoescape=True, auto_reload=True, strict_undefined=True, validate_calls=False, ...)` | Dataclass constructor. `autoescape` accepts `True`, `False`, `"true"`, `"false"`, `"terminal"`, `"markdown"`, or `callable(name) -> bool`. |
| `Environment.from_string(source, name=None, *, static_context=None) -> Template` | String templates are not stored in the in-memory template cache. |
| `Environment.get_template(name, *, caller=None) -> Template` | Requires a loader. Relative names need `caller`. |
| `Environment.add_filter(name, func)` / `Environment.add_test(name, func)` | Preferred registration API. `env.filters[name] = func` and `env.tests[name] = func` also work. |
| `FileSystemLoader(paths, encoding="utf-8")` | `paths` is a string, `Path`, or list. |
| `Template.render(*args, **kwargs) -> str` | One context dict or keyword arguments. Async templates raise; use `render_stream_async()`. |
| `Template.render_block(block_name, *args, **kwargs) -> str` | Renders one named block, including inherited blocks. |
| `Template.render_stream(*args, **kwargs)` | Iterator of output chunks. |
| `Template.render_stream_async(*args, **kwargs)` | Async iterator for `{% async for %}` / `await`. |
| `Template.validate_context(context) -> list[str]` | Missing top-level names, sorted. |
| `Template.required_context() -> frozenset[str]` | Top-level names the template needs. |
| `Template.depends_on() -> frozenset[str]` | Dotted paths such as `page.title`. |
| `Template.block_metadata()` | Per-block analysis. |
| `Template.is_cacheable(block_name=None) -> bool` | Whether a block, or the whole template, is cacheable. |

`SandboxedEnvironment` is the reduced-capability environment. It is defense-in-depth, not an isolation boundary.

## CLI

`kida <command> [options]` or `python -m kida`. Subcommands: `check`, `compile`, `render`, `fmt`, `components`, `readme`, `extract`, `manifest`, `diff`, `syntax`. `kida --version` / `-V`; add `--json` for `kida.version/1`.

| Command | Signature |
| --- | --- |
| `check` | `kida check <template_dir>` or `kida check --root NAMESPACE=PATH [--root ...]`. Flags: `--strict`, `--validate-calls`, `--a11y`, `--typed`, `--lint-fragile-paths`, `--format {text,json,sarif}`. Scans `*.html` and `*.kida`. |
| `render` | `kida render <template> [--data FILE] [--data-str JSON] [--data-format {json,junit-xml,sarif,lcov}] [--mode {html,terminal,markdown}] [--width N] [--color {none,basic,256,truecolor}] [--stream] [--stream-delay SECONDS] [--explain] [--error-format {text,json}] [--set KEY=VALUE]` |
| `fmt` | `kida fmt <paths...> [--indent N] [--check]` |
| `components` | `kida components <template_dir>` or `--root NAMESPACE=PATH`. Flags: `--json`, `--filter NAME`. |
| `syntax` | `kida syntax --json` or `kida syntax --prompt` |
| `compile` | `kida compile <roots...> --out DIR` |
| `extract` | `kida extract <template_dir> [-o FILE] [--ext .EXT]` |
| `readme` | `kida readme [root] [-o FILE] [--preset {default,minimal,library,cli}] [--template FILE] [--set KEY=VALUE] [--depth N] [--json]` |
| `manifest` | `kida manifest <template_dir> [-o FILE] [--data FILE] [--search]` |
| `diff` | `kida diff <old_manifest> <new_manifest>` |

## Syntax reminders

- Close blocks with `{% end %}`. Explicit closers are accepted.
- `{% let %}` template-wide, `{% set %}` block-scoped, `{% export %}` outer scope.
- `{% def %}` / `{% call %}` / `{% slot %}`. No `{% macro %}`, `{% fill %}`, or `super()`.
- `|>` and `|` both pipe filters. `| safe` disables escaping for that value.
