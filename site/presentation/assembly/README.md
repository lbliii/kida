# Assembly for Kida

Switch between two precomputed menu items to see the HTML source and browser text. Assemble the exploded drawing and try the misspelled call. The example shows the actual K-CMP-001 diagnostic code.

## How it fits into Furatena

This is a repository-local [Furatena presentation pack](https://github.com/lbliii/furatena/blob/main/docs/PRESENTATION_PACKS.md). It overrides selected views in the docs layout. Docs provides search, appearance controls and the documentation reader. The same Markdown supplies HTML, search, catalog and agent exports.

```yaml
presentation:
  layout: docs
  overrides: [assembly]
```

The manifest declares the homepage and the assets. The separate top-level `overrides` mapping in `site/docs.yaml` routes the product and use-case pages to `templates/views/showcase.html`. Keep those routes with the pack. To return to the stock views, remove both mappings together.

## Make it your own

The SVG in `templates/partials/art.html` separates the lid, insert and guides. A checkbox moves the parts with CSS. A separate radio group compares two precomputed calls. To reproduce the diagnostic, follow the example in `site/content/product/checks.md`.

Set the colors and type once at the top of `styles/product.css`. The homepage, guides, search and API share the same variables, including `--bg`, `--ink`, `--head` and `--accent`. Keep the artwork and demos scoped to their marketing views.

Edit navigation in `templates/partials/site_header.html` and footer links in `templates/partials/site_links.html`. The reader includes them through `docs_shell_nav.html` and `site_footer.html`. Docs supplies the article layout, focus mode, formats, related pages and agent tools. Change examples in `templates/views/home.html`, the icon in `site/theme/assets/branding/` and guide copy under `site/content/`. When adapting the pack, update the site links and route mappings together.

## Brand Kit

The default artwork and colors work without a kit. With a Furatena Brand Kit, the shared header uses the resolved site name and logo. Action labels and SVG arrows use the approved button color pair in both modes, including hover. Keep custom artwork in the pack and check any text over the actual image at narrow and wide widths. See [image guidance and button colors](https://github.com/lbliii/furatena/blob/main/docs/BRAND_AND_STANDARDS.md#images-and-button-colors).

## Preview locally

From the repository root with the publisher in `site/publisher.txt` installed, run

```sh
fura --app-root site theme inspect views/home.html --json
fura --app-root site check --content-only --warnings-as-errors
fura --app-root site serve
```

Check that the active template path includes `presentation/assembly/`. Test the controls by keyboard, switch to dark mode and open an article from search. The Pages build also verifies the exported assets, section links, search entries and Markdown files under the repository prefix.
