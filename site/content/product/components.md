---
title: Give a template a signature.
description: Name the values a component accepts and keep the markup beside the definition.
layout: page
type: doc
weight: 10
---

## Define a badge

A badge accepts one string. Put the definition at the top level and call it by name.

```python
from kida import Environment

page = Environment().from_string('''
{% def badge(label: str) %}<strong>{{ label }}</strong>{% end %}
{{ badge(label="Ready") }}
''')
print(page.render().strip())
```

## Check the result

The output is `<strong>Ready</strong>`. Replace the literal with a value from your application and test the result with representative data. For a component with optional regions, explore [scoped slots](/docs/advanced/scoped-slots/).

[Build a component →](/docs/usage/components/)
