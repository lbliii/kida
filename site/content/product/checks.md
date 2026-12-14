---
title: Catch a misspelled argument.
description: Check literal component calls against their definitions before rendering
  a page.
layout: page
type: doc
weight: 11
---

## Introduce a typo

Save the following template as `templates/page.html`. The component expects `label` and the call passes `lable`.

```html
{% def badge(label: str) %}<strong>{{ label }}</strong>{% end %}
{{ badge(lable="Ready") }}
```

## Run the checker

```bash
kida check templates/ --validate-calls
```

Correct the keyword and run the same command again. This checks what the tool can see in the template. Render a separate test with real data for values that only exist at runtime.

[Read the checking guide →](/docs/advanced/type-checking/)
