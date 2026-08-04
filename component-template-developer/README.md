# RuiWare Component Template Developer

This folder stores component-template development artifacts exported from the
RuiWare component template developer page.

Generated template folders are written to:

```text
component-template-developer/templates/<template-id>/
```

Each exported folder contains:

- `template.json`: component template schema for parameters, part slots, rules, and constraints.
- `generator.py`: developer-owned generator skeleton for parameter-driven component instances.
- `README.md`: short template notes generated from the schema.

The final user workflow should call the finished component template with a
parameter form. Natural-language drafting is intended for developers only.
