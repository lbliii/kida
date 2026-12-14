---
title: Port one reusable component.
description: Start with a familiar macro and compare the rendered result before changing
  the rest of a template.
layout: page
type: doc
weight: 10
---

## Pick a small macro

A label is a useful starting point. Capture its output for one value, then write the same markup as a Kida definition.

```html
{% def badge(label: str) %}<strong>{{ label }}</strong>{% end %}
{{ badge(label="New") }}
```

## Compare both renders

Look for `<strong>New</strong>`. Include a second case with special characters and check your escaping policy. Move to a component with slots once the first result matches. The [migration tutorial](/docs/tutorials/migrate-from-jinja2/) covers more syntax differences.

[Compare complete examples →](/docs/tutorials/component-comparison/)
