# Compositional intervention analysis

Use the public `librsi.components` module when the experimental choice is which members of a collection to enable. Hold every other feature of the experiment fixed, including mandatory controls. Supply matched measurements for each enabled set. Only components that may actually vary belong in the plan.

```python
from librsi.components import ComponentObservation, analyze_components, component_plan

components = ("first", "second")
rows = []
for enabled in component_plan(components):
    for sample in ("one", "two"):
        # Replace this illustrative measurement with the observed result.
        errors = 0 if enabled else 2
        rows.append(ComponentObservation(sample, enabled, errors))
report = analyze_components(rows, components=components, direction="decrease")
assert report["overall"]["minimal_sufficient"] == (("first",), ("second",))
```

A default plan measures the full set, each single removal and each paired removal. For 50 components, `focal=("first",)` requires only 100 configurations to measure that component and its interactions with every other member. For up to 12 components, `exhaustive=True` enumerates every subset. Assessment accepts additional measured configurations if present for every sample. Duplicate cells, missing comparison cells and differences in condition labels within a sample raise errors.

Supply `conditions={"group": "north"}` on observations for stratified estimates. Use one sample ID for each matched repeat. Every sample must have the same condition axes. Effects are paired means oriented so that improvements are positive. Each contribution compares the full configuration to the same configuration without that component. An interaction compares the first component's effect with and without the second. A negative interaction can reflect redundancy or interference. The report includes separate evidence for substitution and redundancy.

- A component is redundant at the full configuration when removal preserves admissibility and changes no individual outcome by more than the tolerance.
- A substitution replaces one component with another while leaving all other components present. Both choices must be admissible, the original must improve the mean beyond tolerance over omitting both, and the replacement must preserve every paired outcome within tolerance or improve it.
- A configuration is sufficient when its mean reaches the requested threshold within tolerance and all its observations are admissible. The default threshold is the full configuration's mean, calculated separately in each condition. Use a fixed threshold for a shared requirement. An admissibility failure always disqualifies a configuration.
- A minimal sufficient configuration has no sufficient proper subset. A sparse design can certify this only when every proper subset has been measured. Otherwise the report distinguishes the smallest observed candidates under `unverified_minima`. No monotonicity assumption is made. Only an exhaustive plan guarantees enumeration of every minimum.

The frozen result includes a digest of the matched measurements. Use `.to_dict()` for a JSON-compatible representation. The contrasts describe the measured cases. Apply experimental uncertainty controls, independent review and governance separately before acting.
