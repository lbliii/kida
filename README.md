# [![Kida — Python template engine](https://raw.githubusercontent.com/lbliii/kida/main/site/brand/assets/readme.webp)](https://lbliii.github.io/kida/)

[![PyPI version](https://img.shields.io/pypi/v/kida-templates.svg)](https://pypi.org/project/kida-templates/)
[![Build Status](https://github.com/lbliii/kida/actions/workflows/tests.yml/badge.svg)](https://github.com/lbliii/kida/actions/workflows/tests.yml)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](https://pypi.org/project/kida-templates/)
[![Python 3.14t no-GIL tested](https://img.shields.io/badge/Python%203.14t-no--GIL%20tested-2ea44f.svg)](https://lbliii.github.io/kida/docs/about/thread-safety/#tested-support-status)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

Kida turns Python data into HTML. Write the tags in a template and pass
the text to `render()`. Kida escapes the text by default.

```python
from kida import Environment

env = Environment()
source = "<li>{{ name }}</li>"
row = env.from_string(source)
dish = "Fish & Chips"
print(row.render(name=dish))
```

```html
<li>Fish &amp; Chips</li>
```

A browser shows **Fish & Chips**. Try `dish = "<b>Soup</b>"`. The tags
appear as text. To make every dish bold, put `<b>` and `</b>` around
`{{ name }}` in the template.

Install `kida-templates` on Python 3.14 or later. Import it as `kida`.
The package is pure Python with no runtime dependencies.

```sh
python -m pip install kida-templates
```

[Run the example and fix a typo](https://lbliii.github.io/kida/docs/get-started/) · [Load a template file](https://lbliii.github.io/kida/docs/get-started/quickstart/) · [API and syntax](https://lbliii.github.io/kida/docs/)

## Render a page and a fragment

Define the list item once with `{% def %}`. Give the list a block name so
you can update it separately when a dish sells out.

```python
from kida import Environment

page = Environment(validate_calls=True).from_string("""
{% def dish(label: str) %}<li>{{ label }}</li>{% end %}
<h1>Lunch</h1>
{% block menu %}
<ul>{% for item in items %}{{ dish(label=item) }}{% end %}</ul>
{% end %}
""")

print(page.render(items=["Fish & Chips", "Soup"]).strip())
print(page.render_block("menu", items=["Soup"]).strip())
```

The first call returns the heading and both dishes. The second returns
`<ul><li>Soup</li></ul>`. Change `dish` and both responses pick up the edit.

[Chirp’s live search](https://github.com/lbliii/chirp#build-a-live-search)
uses [Kida](https://github.com/lbliii/chirp/blob/main/src/chirp/templating/kida_adapter.py)
the same way. While you type, only the results change. The search box keeps focus.

## Catch a broken call in CI

Save the template between the triple quotes as `templates/menu.html`.
Change `dish(label=item)` to `dish(lable=item)` and run the checker.

```sh
kida check templates/ --validate-calls
```

`K-CMP-001` reports the unknown `lable` argument and the missing `label`.
Fix the spelling and try `dish(label=42)`. The checker can see that the
literal is an integer where the component expects a string (`K-CMP-002`).
For values like `item` that come from your app, render a test with real data.
Call validation is opt-in. [Try the checker](https://lbliii.github.io/kida/#call)
or [compare Jinja macros](https://lbliii.github.io/kida/docs/tutorials/component-comparison/).

## Moving from Jinja

A Jinja macro is a good way to reuse markup. Consider Kida when a component
needs several distinct areas of caller-supplied HTML or when you want to
check calls across a directory of templates.

| When you need to… | Use |
| --- | --- |
| Find callers that still use a renamed argument | A typed `{% def %}` and `kida check templates/ --validate-calls` |
| Let each caller supply a card’s actions and footer independently | [Named slots inside a call](https://lbliii.github.io/kida/docs/usage/components/) |
| Refresh a table after a form submission | `render_block()` on the original template |
| Send a long response in chunks | `render_stream()` or `render_stream_async()` |

Start with one macro and compare its output. An otherwise compatible Jinja
template does not need closer-only edits. Keep `{% endif %}`, `{% endfor %}`
and `{% endblock %}`, or use `{% end %}`. Port macros to `{% def %}` and check
scoping. Kida’s `{% set %}` is block-scoped and `{% let %}` is template-wide.

[Migration guide](site/content/docs/get-started/coming-from-jinja2.md) · [Component authoring guide](site/content/docs/usage/components.md#app-owned-authoring-contract)

[Port one Jinja2 macro](https://lbliii.github.io/kida/docs/tutorials/migrate-from-jinja2/#port-one-macro) and compare the rendered HTML.
If [a loop counter resets](https://lbliii.github.io/kida/docs/syntax/control-flow/#why-a-jinja2-loop-counter-resets) or [an include raises `TemplateNotFound`](https://lbliii.github.io/kida/docs/tutorials/refactor-safe-templates/#why-jinja2-cannot-find-a-template-in-the-same-folder),
check scope and file lookup first. [Trace a browser or server problem](https://lbliii.github.io/lbliii/python-web-troubleshooting/).

[Inspect Jinja template variables](https://lbliii.github.io/lbliii/jinja-template-variables/) · [Download the Python example](https://lbliii.github.io/lbliii/assets/labs/kida.zip) · [Jinja2 vs Kida template rendering](https://lbliii.github.io/lbliii/jinja-kida-rendering/)

## Where Kida runs

- **Web apps.** Use [Chirp](https://github.com/lbliii/chirp) or add Kida to [Flask, Django or Starlette](https://lbliii.github.io/kida/docs/tutorials/).
- **Pages and docs.** [Plume](https://github.com/lbliii/plume) uses Kida for its layout section. [Furatena](https://github.com/lbliii/furatena) uses Kida templates to turn guides into documentation pages.
- **Terminals and CI.** [Milo](https://github.com/lbliii/milo-cli) renders terminal views with Kida. The [GitHub Action](https://lbliii.github.io/kida/docs/usage/github-action/) turns test and coverage data into job summaries.

## Project notes

Kida is in beta. Start with the [0.16.1 release notes](https://lbliii.github.io/kida/releases/0.16.1/)
when upgrading. The [thread-safety guide](https://lbliii.github.io/kida/docs/about/thread-safety/#whats-safe)
explains what you can share between renders on free-threaded Python.
Read the [security model](https://lbliii.github.io/kida/docs/advanced/security/)
before accepting templates from others. The sandbox alone cannot isolate untrusted code.

[Kida Verify agent plugin](plugins/kida-verify/) · [CLI reference](https://lbliii.github.io/kida/docs/reference/cli/) · [Architecture](docs/architecture-guide.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

## Preview the documentation theme

Run `./studio.sh` with uv to build a temporary Pages site and open Plume
Studio. Pass a staged Pages directory to reuse an export. Click an element
to trace its styles, then use **Compare live** to try edits across the home
page and reader at phone or desktop widths. Review can patch local
presentation CSS. Generated theme files stay preview-only.
Stop with Ctrl-C.
