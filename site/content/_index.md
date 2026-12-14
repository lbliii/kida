---
title: Kida | Typed components for Python
description: Kida checks named arguments and literal values against the component definition. Use named slots for the parts each caller supplies.
layout: home
---

**Beta · Python 3.14+**

```bash
pip install kida-templates
```

```python
from kida import Environment

page = Environment().from_string("""
{% def badge(label: str) %}<strong>{{ label }}</strong>{% end %}
{{ badge(label="Ready") }}
""")
print(page.render().strip())
```

The result is `<strong>Ready</strong>`. To see a failure before rendering,
save the two template lines as `templates/page.html`, change `label=` to
`lable=` in the call and run `kida check templates/ --validate-calls`.
Correct the argument and run the same command again.

## Continue

- [Product overview](/product/)
- [Use cases](/use-cases/)
- [Check a component](/docs/get-started/)
- [Compare Jinja macros](/docs/tutorials/component-comparison/)
- [Follow a learning track](/tracks/)
- [Read the release notes](/releases/)
- [Browse the documentation](/docs/)
- [How Kida works](https://github.com/lbliii/kida/blob/main/docs/architecture-guide.md)
