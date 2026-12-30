# Contributing

Keep changes dependency-free at runtime and use synthetic fixtures only. Document a schema version change if the meaning of a field changes; do not introduce implicit rounding or currency coercion. Add tests for both directions of any conversion and at least one rejected boundary case. Run `python -m unittest discover -s tests -v` before proposing changes.
