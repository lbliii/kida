---
title: Turn records into a readable report.
description: Keep data preparation in Python and put the repeated markup in a template.
layout: page
type: doc
weight: 12
---

## Start with two records

```python
from kida import Environment

report = Environment().from_string(
    "<ul>{% for job in jobs %}<li>{{ job }}</li>{% end %}</ul>"
)
print(report.render(jobs=["Build", "Publish"]))
```

## Test an empty report

Try `report.render(jobs=[])`. Decide whether an empty list gives the reader enough information. For a larger report, extract a [component](/product/components/) for the row and test its call separately.

[Explore rendering contexts →](/docs/usage/rendering-contexts/)
