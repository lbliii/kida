# Jinja2 differential corpus

`tests/test_jinja_differential.py` renders a corpus of templates written in the
syntax Kida and Jinja2 share, once with each engine, using the same templates,
context and `autoescape=True`. It turns "works like Jinja" into a tested claim.

Run it with `uv run pytest tests/test_jinja_differential.py -q`. It is part of the
normal suite, so an unexpected divergence fails CI.

## How a case is judged

- **Not listed:** Kida's output (or error type) must equal Jinja's.
- **`KNOWN_DIFFERENCES`:** an intentional Kida semantic, with the reason. The
  test asserts the engines still differ, so a stale entry fails and must be
  removed.
- **`SUSPECTED_BUGS`:** a divergence that looks like a Kida defect. These are
  strict xfails. When the fix lands the case passes, the xfail fails, and the
  entry moves out of the list.

Kida semantics are never loosened to match Jinja. A divergence is either a
documented difference or a bug to fix in Kida.

## Adding a case

Add a `Case(id, template, context=..., templates=...)` to `CASES`. Use
`templates` for anything the main template includes or extends. If the
engines disagree, decide whether it is intentional (add it to
`KNOWN_DIFFERENCES` with a reason) or a bug (add it to `SUSPECTED_BUGS` and
open an issue).
