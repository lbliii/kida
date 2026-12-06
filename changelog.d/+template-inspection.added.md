`Template.source`, `Template.optimized_ast`, and `Template.environment` are
read-only inspection properties. `kida check` and analysis read them instead
of private template fields. Rendering is unchanged.
`estimate_template_weight()` applies its documented source-size factor for
templates larger than 5KB.
