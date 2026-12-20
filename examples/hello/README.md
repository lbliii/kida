# Hello — The Basics

Render a list item twice with the same template.

## Run

From the repository root with Python 3.14+ and `kida-templates` installed, run

```sh
python examples/hello/app.py
```

```html
<li>Fish &amp; Chips</li>
<li>&lt;b&gt;Soup&lt;/b&gt;</li>
```

## Test

```sh
uv run pytest examples/hello/ -q
```

## What It Shows

`env.from_string()` turns markup into a template. Each call to `row.render()`
supplies a new name. A browser displays the second name as the text
`<b>Soup</b>`. For bold text, move the tags into the template and pass `"Soup"`.

[Load the menu from a file](https://lbliii.github.io/kida/docs/get-started/quickstart/)
and render just the list when a dish sells out.
