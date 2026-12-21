---
title: "Render a full HTML page or one block with Kida"
description: "Load a menu from a file, loop over dishes and render just the updated list when a dish sells out."
draft: false
weight: 20
lang: en
type: doc
tags:
- quickstart
- tutorial
keywords:
- quickstart
- first template
- tutorial
icon: zap
nav_title: "Quickstart"
---

# Render a full HTML page or one block with Kida

When a dish sells out, the heading stays the same. Put the list in a named
block so you can render the whole menu or just the dishes still available.

## Prerequisites

Use Python 3.14+ with [Kida installed](/docs/get-started/installation/)
(`python -m pip install kida-templates`). For a single line of HTML,
[start with a string](/docs/get-started/).

## Step 1: Create a Template

Create a directory called `templates`. Save this as `templates/menu.html`,
replacing the two-line menu if you followed the first example.

```html
{% def dish(label: str) %}<li>{{ label }}</li>{% end %}
<h1>{{ title }}</h1>
{% block menu %}<ul>
{% for item in items %}  {{ dish(label=item) }}
{% end %}</ul>{% end %}
```

The loop calls `dish` once per item. The first `{% end %}` after the call
closes the loop. The last one closes the block. Kida’s canonical ending
is `{% end %}`. Matching explicit closers such as `{% endfor %}` and
`{% endblock %}` also work.

## Step 2: Render the Template

Save `render.py` **beside** the `templates` directory.

```python
from kida import Environment, FileSystemLoader

env = Environment(loader=FileSystemLoader("templates"))
page = env.get_template("menu.html")
print(page.render(title="Lunch", items=["Fish & Chips", "Soup"]).strip())
```

## Step 3: Run It

From the directory containing `render.py`, run the script.

```sh
python render.py
```

```html
<h1>Lunch</h1>
<ul>
  <li>Fish &amp; Chips</li>
  <li>Soup</li>
</ul>
```

If you see [TemplateNotFoundError](/docs/troubleshooting/template-not-found/),
check your working directory. The loader already adds `templates/` to the name.

## Update just the list

Append this line to `render.py` and run it again.

```python
print(page.render_block("menu", items=["Soup"]).strip())
```

The second response omits the heading, so it needs no `title`.

```html
<ul>
  <li>Soup</li>
</ul>
```

Try moving the dish name inside `<strong>` in the definition. Both
responses use the new markup. To share `dish` across files,
[import the definition](/docs/usage/components/#component-source-and-imports).

## Key Concepts

| Task | Syntax |
|------|--------|
| Print a value | `{{ title }}` |
| Use a condition | `{% if items %}...{% end %}` |
| Loop over a list | `{% for item in items %}...{% end %}` |
| Leave a comment | `{# text #}` |
| Apply a filter | `{{ title \| upper }}` |
| Chain filters | `{{ title \|> escape \|> upper }}` |
| Match a value | `{% match status %}{% case "ok" %}...{% end %}` |

## Next Steps

[Share a layout between emails](/docs/get-started/first-project/) or
look up [template syntax](/docs/syntax/) and [differences from Jinja](/docs/get-started/coming-from-jinja2/).
