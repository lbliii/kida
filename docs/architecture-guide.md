# How Kida works

The loader reads a template. Kida parses the component definition and call, checks statically known arguments and compiles a Python AST. Rendering provides dynamic values and slot bodies. Keep escaping explicit when crossing output formats. The sandbox is defense in depth, not process isolation.

## Follow a change

Misspell a keyword in a literal component call. Verify the checker reports it before render. Then use a dynamic input and check the rendered HTML separately.

Start with the [focused tests](../tests/test_component_authoring_contract.py) and the [design or integration notes](../docs/downstream-pilot-policy.md).
Exercise the [first example](../README.md) from an installed package as well.

## Publish the guide

Edit public Markdown in [site/content](../site/content). Engineering notes stay outside
the public mount. The [Pages workflow](../.github/workflows/pages.yml) builds the
site in a separate Furatena environment on free-threaded Python 3.14.

Preview the guide from the repository root with the same [publisher versions](../site/publisher.txt)
as CI. Furatena 0.4.0 installs its own copy of the documented library, so keep the
publisher separate from your development environment. API pages use the source
in this checkout.

```sh
export PYTHON_GIL=0
publisher="$(mktemp -d)/publisher"
uv venv --python 3.14t "$publisher"
uv pip install --python "$publisher/bin/python" -r site/publisher.txt
uv pip check --python "$publisher/bin/python"
"$publisher/bin/fura" --app-root site serve --author
```

Stop the preview and run the following from the same shell for a static build.
A fresh directory keeps prior exports out of the artifact.

```sh
export FURA_OUTPUT_ROOT="$(mktemp -d)"
"$publisher/bin/fura" --app-root site check --content-only --warnings-as-errors
"$publisher/bin/fura" --app-root site export --fresh --release-feed --base-path /kida --base-url https://lbliii.github.io/kida
"$publisher/bin/python" site/verify_pages.py
```

Furatena publishes `rss.xml` and adds release dates to article metadata. Keep
`--release-feed` enabled to preserve subscription links and existing item IDs.

Pull requests build and verify the site. Only the main branch can upload and
deploy the staged `$FURA_OUTPUT_ROOT/pages` directory. To update the publisher,
edit [publisher.in](../site/publisher.in) and rerun the compile command at the
top of `site/publisher.txt`.

Before switching, compare the guide, Markdown copy and search entry. Check a
deep link from the prior release. If a route or visibility check fails, restore
the last verified Pages artifact and revert the publishing change.
