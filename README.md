# [![Kida — Python template engine](https://raw.githubusercontent.com/lbliii/kida/main/site/brand/assets/readme.webp)](https://lbliii.github.io/kida/)

[![PyPI version](https://img.shields.io/pypi/v/kida-templates.svg)](https://pypi.org/project/kida-templates/)
[![Build Status](https://github.com/lbliii/kida/actions/workflows/tests.yml/badge.svg)](https://github.com/lbliii/kida/actions/workflows/tests.yml)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](https://pypi.org/project/kida-templates/)
[![Python 3.14t no-GIL tested](https://img.shields.io/badge/Python%203.14t-no--GIL%20tested-2ea44f.svg)](https://lbliii.github.io/kida/docs/about/thread-safety/#tested-support-status)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

**One template for the full page and every update.**

Kida is a Python template engine with typed components, named slots and
partial rendering. Rename a component argument and Kida can flag outdated
calls in CI, before a visitor opens the page.

Kida powers [Chirp’s templates](https://github.com/lbliii/chirp/blob/main/src/chirp/templating/kida_adapter.py).
Take [live search](https://github.com/lbliii/chirp#build-a-live-search).
Open a link and Chirp returns the page. Type a query and Chirp asks Kida for
just the results block. The form stays in place and the input keeps focus.

[Try the component checker](https://lbliii.github.io/kida/) · [Compare Jinja macros](https://lbliii.github.io/kida/docs/tutorials/component-comparison/) · [API and syntax](https://lbliii.github.io/kida/docs/)

## Render a page and a fragment

Install on Python 3.14 or later. Kida is pure Python with no runtime dependencies.

```sh
python -m pip install kida-templates
```

```python
from kida import Environment

page = Environment(validate_calls=True).from_string("""
{% def result(name: str) %}<li>{{ name }}</li>{% end %}
<h1>Fruit</h1>
{% block results %}
<ul>{% for item in items %}{{ result(name=item) }}{% end %}</ul>
{% end %}
""")

print(page.render(items=["Apple", "Pear"]).strip())
print(page.render_block("results", items=["Pear"]).strip())
```

The first call renders the heading and both fruits. The second returns just
`<ul><li>Pear</li></ul>`. Change the markup in `result` and both responses
pick it up.

## Catch a broken call in CI

Save the template between the triple quotes as `templates/search.html`.
Change `result(name=item)` to `result(nmae=item)` and run the checker.

```sh
kida check templates/ --validate-calls
```

`K-CMP-001` reports the unknown `nmae` argument and the missing `name`.
Fix the spelling and try `result(name=42)`. The checker can see that the
literal is an integer where the component expects a string (`K-CMP-002`).
For values like `item` that come from your app, render a test with real data.
Call validation is opt-in.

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

## Where Kida runs

- **Web apps.** Use [Chirp](https://github.com/lbliii/chirp) or add Kida to [Flask, Django or Starlette](https://lbliii.github.io/kida/docs/tutorials/).
- **Pages and docs.** [Plume](https://github.com/lbliii/plume) uses Kida for its layout section. [Furatena](https://github.com/lbliii/furatena) uses Kida templates to turn guides into documentation pages.
- **Terminals and CI.** [Milo](https://github.com/lbliii/milo-cli) renders terminal views with Kida. The [GitHub Action](https://lbliii.github.io/kida/docs/usage/github-action/) turns test and coverage data into job summaries.

## Project notes

Kida is in beta. Start with the [0.16.0 release notes](https://lbliii.github.io/kida/releases/0.16.0/)
when upgrading. The [thread-safety guide](https://lbliii.github.io/kida/docs/about/thread-safety/#whats-safe)
explains what you can share between renders on free-threaded Python.
Read the [security model](https://lbliii.github.io/kida/docs/advanced/security/)
before accepting templates from others. The sandbox alone cannot isolate untrusted code.

[Kida Verify agent plugin](plugins/kida-verify/) · [CLI reference](https://lbliii.github.io/kida/docs/reference/cli/) · [Architecture](docs/architecture-guide.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
