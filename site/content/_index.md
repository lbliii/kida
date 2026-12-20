---
title: Kida | Render HTML with Python
description: Turn Python data into escaped HTML, reuse a list item and update part of a page.
layout: home
---

In a Python 3.14+ virtual environment, install `kida-templates`. Kida is in beta and has no runtime dependencies.

```sh
python -m pip install kida-templates
```

Save this as `menu.py` and run `python menu.py`.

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

Try `dish = "<b>Soup</b>"`. The browser displays the tags as text. To make the dish bold, put the tags around `{{ name }}` in the template.

## Continue

[Reuse the list item](/docs/get-started/#render-a-typed-component) or [load a template file](/docs/get-started/quickstart/).
For a longer project, [follow a learning track](/tracks/).

[Release notes](/releases/) · [Documentation](/docs/) · [How Kida works](https://github.com/lbliii/kida/blob/main/docs/architecture-guide.md)
