---
title: Review a rename before it ships.
description: Catch an outdated keyword in a component call while the change is still
  in review.
layout: page
type: doc
weight: 11
---

## Rename a parameter

In the [badge component](/product/components/), change `label` to `text` in the definition and its body. Leave the old keyword in a call. Save the template under `templates/`.

```bash
kida check templates/ --validate-calls
```

## Close the loop

Update the caller and rerun the check. Render a representative page as well, especially if values come from a database. Put both checks in your team's review workflow. See the [GitHub Action guide](/docs/usage/github-action/).

[Follow a refactor →](/docs/tutorials/refactor-safe-templates/)
