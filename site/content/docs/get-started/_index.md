---
title: Get Started
description: Render escaped HTML with Python, fix an undefined variable and reuse a list item.
draft: false
weight: 10
lang: en
type: doc
tags:
- onboarding
- quickstart
keywords:
- getting started
- installation
- quickstart
- server-side components
- python components
- typed props
- named slots
- jinja2 alternative
category: onboarding
cascade:
  type: doc
icon: arrow-clockwise
---

A lunch menu lists **Fish & Chips**. In the HTML source, the ampersand
becomes `&amp;`. Here’s the whole program.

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

## Install

Use a Python 3.14 or later virtual environment.
[Installation](/docs/get-started/installation/) also covers uv and source checkouts.

```sh
python -m pip install kida-templates
```

Save the program above as `menu.py`. Run `python menu.py` in the same directory.

## Change the dish

Replace `"Fish & Chips"` with `"<b>Soup</b>"` and run the script again.

```html
<li>&lt;b&gt;Soup&lt;/b&gt;</li>
```

The browser shows the literal text `<b>Soup</b>`. Kida [escapes](/docs/usage/escaping/)
the value you pass to `render()`. For bold text, set `dish = "Soup"` and write
`<li><b>{{ name }}</b></li>` in the template.

## Fix a missing name

Change `name=dish` to `dish=dish` in the Python call. Kida raises `UndefinedError`
because the template still asks for `name`. Restore `name=` or change the
template to `{{ dish }}`. If the names match, [check the data you passed in](/docs/troubleshooting/undefined-variable/).

## Render a Typed Component

Now the daily special and the soup need the same markup. Replace `menu.py`
with this version and run it again.

```python
from kida import Environment

menu = Environment().from_string("""
{% def dish(label: str) %}<li>{{ label }}</li>{% end %}
<ul>{{ dish(label=special) }}{{ dish(label="Soup") }}</ul>
""")
print(menu.render(special="Fish & Chips").strip())
```

```html
<ul><li>Fish &amp; Chips</li><li>Soup</li></ul>
```

`{% def %}` defines a component at the top level of the template.
`label: str` names its argument and gives its expected type. Add `<b>`
and `</b>` around `{{ label }}` once. Both dishes change.

## Check the call before rendering

Create a `templates` directory. Copy the two lines between the triple quotes
to `templates/menu.html`. Change `label=special` to `lable=special` in that file.

```sh
kida check templates/ --validate-calls
```

`K-CMP-001` flags the unknown `lable` and missing `label`. Restore `label` and
run the check again. This optional check can also catch a literal like
`label=42`. Test values such as `special` by rendering with real data.

## What's Next?

[Load the menu from a file](/docs/get-started/quickstart/) and render a list
of any length. Then [share a layout between two emails](/docs/get-started/first-project/).

## Quick Links

- [Components and slots](/docs/usage/components/) · [Jinja macro comparison](/docs/tutorials/component-comparison/)
- [Jinja syntax changes](/docs/get-started/coming-from-jinja2/) · [Migration guide](/docs/tutorials/migrate-from-jinja2/) · [Feature comparison](/docs/about/comparison/)
- [Syntax](/docs/syntax/) · [Filters](/docs/syntax/filters/) · [Python t-strings](/docs/get-started/tstring-templates/)
- [Framework tutorials](/docs/tutorials/) · [Python API](/docs/reference/api/)
