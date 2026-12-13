# How Kida works

The loader reads a template. Kida parses the component definition and call, checks statically known arguments and compiles a Python AST. Rendering provides dynamic values and slot bodies. Keep escaping explicit when crossing output formats. The sandbox is defense in depth, not process isolation.

## Follow a change

Misspell a keyword in a literal component call. Verify the checker reports it before render. Then use a dynamic input and check the rendered HTML separately.

Start with the [focused tests](../tests/test_component_authoring_contract.py) and the [design or integration notes](../docs/downstream-pilot-policy.md).
Exercise the [first example](../README.md) from an installed package as well.

## Write cards, steps and tabs

Furatena 0.2.0 uses Patitas 0.5.0 for the guide. In a [card grid](../site/content/docs/tutorials/_index.md),
start each card with a linked bullet. Put the subtitle in `description="…"`
on the link line and indent the body by two spaces. Keep the subtitle and
body separate so search and the rendered card both retain them.

Inside [steps](../site/content/docs/advanced/analysis.md) and
[tab sets](../site/content/docs/get-started/installation.md), use a
`###` heading for each item. Deeper headings stay inside the item. Close
the group with `:::` before returning to ordinary page content.

## Publish the guide

Edit public Markdown in [site/content](../site/content). Engineering notes stay outside
the public mount. The [Pages workflow](../.github/workflows/pages.yml) builds the
site in a separate Furatena environment on free-threaded Python 3.14.
To preview from the repository root, create a separate checkout once. The
revision below matches the Pages workflow. Use the same revision for both.

```sh
git clone --no-checkout https://github.com/lbliii/furatena.git .publisher
git -C .publisher checkout --detach cec4d8aad5eb3aba62544427a95abe5ddf2e5ee6
uv sync --project .publisher --python 3.14t --locked --no-dev
export PYTHON_GIL=0
.publisher/.venv/bin/fura --app-root site serve --author
```

Stop the preview and run the following from the same shell for a static build.
A fresh directory keeps prior exports out of the artifact.

```sh
export FURA_OUTPUT_ROOT="$(mktemp -d)"
fura=.publisher/.venv/bin/fura
"$fura" --app-root site check --content-only --warnings-as-errors
"$fura" --app-root site export --fresh --base-path /kida --base-url https://lbliii.github.io/kida
.publisher/.venv/bin/python site/verify_pages.py
```

Before switching, compare the guide, Markdown copy and search entry. Check a
deep link from the prior release. If a route or visibility check fails, restore
the last verified Pages artifact and revert the publishing change.
