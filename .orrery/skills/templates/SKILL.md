---
name: kida-templates
description: Write, check, and render Kida templates that escape HTML by default. Use when authoring Kida templates or components, rendering a page or named block from Python, checking templates with the kida CLI, or migrating Jinja2 templates.
---

# Kida templates

Kida turns Python data into HTML. Output is escaped by default. The PyPI package is `kida-templates`; import it as `kida`. Python 3.14 or later is required. See [reference.md](reference.md) for the compact API and CLI list.

## Install

```sh
python -m pip install kida-templates
```

## Core API

```python
from kida import Environment, FileSystemLoader

env = Environment()
template = env.from_string("<li>{{ name }}</li>")
print(template.render(name="Fish & Chips"))

env = Environment(loader=FileSystemLoader("templates/"), validate_calls=True)
page = env.get_template("menu.html")
print(page.render(title="Lunch", items=["Soup"]))
print(page.render_block("menu", title="Lunch", items=["Soup"]))
```

- `Environment.from_string(source, name=None, *, static_context=None)` compiles a string.
- `Environment.get_template(name, *, caller=None)` loads a file through the loader.
- `Template.render(*args, **kwargs)` returns the full page. Pass one dict or keyword arguments.
- `Template.render_block(block_name, *args, **kwargs)` returns one named block.
- `Template.render_stream(*args, **kwargs)` yields chunks. Async templates must use `render_stream_async()`.
- Missing variables raise `UndefinedError` because `strict_undefined=True` by default.

## CLI

```sh
kida check templates/ --validate-calls
kida render templates/menu.html --data context.json
kida fmt templates/ --check
kida syntax --prompt
kida --version --json
```

`kida check` scans `*.html` and `*.kida`. Call validation is opt-in with `--validate-calls` or `Environment(validate_calls=True)`.

## Template rules

```kida
{% if user.is_admin %}
  <span>Admin</span>
{% else %}
  <span>User</span>
{% end %}

{% for item in items %}
  <li>{{ item }}</li>
{% else %}
  <li>No items</li>
{% end %}

{% def dish(label: str) %}<li>{{ label }}</li>{% end %}
{{ dish(label="Soup") }}
```

- `{% end %}` closes every block. Explicit closers such as `{% endif %}` are accepted.
- `{% let x = ... %}` is template-wide. `{% set x = ... %}` is block-scoped. `{% export x = ... %}` writes to the outer template scope.
- Components use `{% def %}` and `{% call %}`. Named slots use `{% slot name %}...{% end %}` inside `{% call %}`. There is no `{% macro %}`, `{% fill %}`, or `super()`.
- Optional values: `{{ nickname | default("Anonymous") }}` or `{% if nickname is defined %}`.

## Examples

String render:

```python
from kida import Environment

html = Environment().from_string("<h1>{{ title }}</h1>").render(title="Food & Drink")
# <h1>Food &amp; Drink</h1>
```

File render and a fragment:

```python
from kida import Environment, FileSystemLoader

env = Environment(loader=FileSystemLoader("templates/"))
page = env.get_template("menu.html")
print(page.render(title="Lunch", items=["Fish & Chips", "Soup"]))
print(page.render_block("menu", title="Lunch", items=["Soup"]))
```

Check before render:

```sh
kida check templates/ --validate-calls --format json
```

## Pitfalls

- Do not treat Kida as drop-in Jinja2. Rewrite `{% macro %}` to `{% def %}`, and `{% endif %}` / `{% endfor %}` to `{% end %}` unless you keep explicit closers on purpose.
- `{% set %}` inside `{% if %}` or `{% for %}` does not leak out. Use `{% let %}` or `{% export %}`.
- `{{ missing }}` raises `UndefinedError`. Jinja2 would print an empty string.
- `| safe` opts out of escaping. Use it only for trusted HTML.
- `autoescape="html"` is rejected. Use `True`, `"true"`, `"terminal"`, `"markdown"`, `False`, or a callable.
- `kida check templates/` looks at `.html` and `.kida` files only.

## Docs

- https://lbliii.github.io/kida/docs/
- https://lbliii.github.io/kida/docs/get-started/
- https://lbliii.github.io/kida/docs/reference/api/
- https://lbliii.github.io/kida/docs/reference/cli/
- https://lbliii.github.io/kida/docs/get-started/coming-from-jinja2/
