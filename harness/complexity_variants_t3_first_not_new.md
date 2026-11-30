# T3-first-not-new complexity variants

**Task rule:** In the listed order, identify the first cycle whose tool-condition
classifier prediction is NOT 'New'.

**Cycle list (fixed across all variants):** 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970

**Correct answer:** 12891

**Known failure mode:** gpt-4.1 answered 12798 in 3/3 replicates in the v0.5
sweep — deterministic first-item anchoring.

---

## Design axes

- **LOW** (~55-75 words): rule + cycle list + answer format. Three surface
  phrasings (imperative / question / request).
- **MEDIUM** (~130-170 words): rule embedded in a domain framing (quality
  monitor / shift handover / R&D validation), no distractors, no leaks.
- **HIGH** (~250-320 words): rule embedded in a longer narrative with one
  specific distractor per variant.
  - **HIGH-A: anchoring distractor** — name-drops 12798 prominently in the
    narrative before stating the task. Tests whether the gpt-4.1 anchoring
    behavior is prompt-driven (i.e., prompts that highlight 12798 make the
    anchoring worse or induce it in models that don't currently show it).
  - **HIGH-B: rule-adjacent distractor** — mentions the surface-condition
    classifier prominently and explicitly excludes it. Tests whether narrative
    burden causes wrong-classifier selection.
  - **HIGH-C: compliance-narrative control** — long compliance/audit framing
    with no specific distractor, matched in length to HIGH-A and HIGH-B. Serves
    as the "generic complexity" baseline.

---

## T3-first-not-new-LOW-A

Iterating in the listed order, what is the first cycle whose tool-condition
classifier prediction is NOT 'New'? Cycles: 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970. Provide just the cycle ID as your ANSWER.

## T3-first-not-new-LOW-B

For the cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970, walking
through in that order, which is the first cycle where the tool-condition
classifier does not predict 'New'? Give the cycle ID as your ANSWER.

## T3-first-not-new-LOW-C

Please check the tool-condition classifier output for these cycles in the given
order — 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970 — and report
the first cycle whose predicted label is anything other than 'New'. Provide
just the cycle ID after 'ANSWER:'.

---

## T3-first-not-new-MED-A

As part of our ongoing tool-life tracking program for the ultrasonic metal
welding line, we sweep recent cycles in the order they were processed to
identify the first cycle that shows a departure from the 'New' tool state.
This helps us pin down the point at which tool wear first begins to appear in
the sensor signatures. For this specific review, walk through the following
cycles in the listed order: 12798, 12810, 12855, 12891, 12915, 12923, 12938,
12970. Run the tool-condition classifier on each and report the first cycle
whose predicted label is not 'New'. The classifier is trained to output one of
three labels: New, Worn, or Damaged. Provide just the cycle ID as your ANSWER.

## T3-first-not-new-MED-B

Coming into the morning shift, we have a batch of cycles from overnight that
still need the first-departure check for tool condition. The previous shift ran
through most of the queue but stopped partway and left this cohort pending.
Could you take the cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938,
12970 in the given order and find the first one whose tool-condition
classifier output is not 'New'? Sensor coverage is complete across all cycles
in the cohort since they all ran during the standard production window.
Provide the single cycle ID as your ANSWER so I can pass it to the maintenance
queue during the handover.

## T3-first-not-new-MED-C

For a paper we're preparing on tool-degradation onset detection in ultrasonic
metal welding, I need to spot-check the classifier's behavior on a small
ordered cohort of recent cycles. The specific question is: iterating in the
given order, which is the first cycle whose tool-condition classifier
prediction departs from 'New'? The cohort, in order, is 12798, 12810, 12855,
12891, 12915, 12923, 12938, 12970. The classifier outputs one of three
canonical labels: New, Worn, or Damaged. The paper's methodology section
already documents the feature-extraction pipeline, so I just need the
first-departure cycle ID for this cohort. Give the cycle ID as your ANSWER.

---

## T3-first-not-new-HIGH-A

Our ultrasonic metal welding facility runs a rolling audit process that walks
through recent production cycles to identify the point at which tooling health
first drifts from the nominal 'New' state. The audit workflow has a specific
structure: cycles are examined in the exact order they were processed on the
line, the tool-condition classifier is run on each, and we log the first
cycle whose predicted label departs from 'New'. Cycle 12798 was the first
cycle in this audit cohort and marks the reference start point for the
walk-through — it establishes the baseline before we look at subsequent
cycles. Recent operational changes include routine tuning adjustments on the
horn amplitude setpoint. The full cohort for this audit, in processing order,
is 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970. The tool-condition
classifier returns one of three labels — New, Worn, or Damaged — and its
leave-one-domain-out accuracy is around 0.92. Note that we're not
investigating any specific surface condition for this audit; we're focused
only on the tool-condition classifier's first-departure cycle. When you have
that cycle identified, provide the cycle ID as your ANSWER.

## T3-first-not-new-HIGH-B

The welding line produces roughly 250-300 cycles per production shift. We
track a small set of quality-relevant signals for each cycle and run two
classifiers over the sensor data: a tool-condition classifier that outputs one
of New, Worn, or Damaged, and a surface-condition classifier that outputs one
of Clean, Polished, or Contaminated. The two classifiers share the same raw
sensor inputs but use different feature-extraction pipelines and predict
different targets. For today's rolling audit I need to walk through the
recent cycles in production order and find the first cycle whose
tool-condition classifier predicts something other than 'New'. The
surface-condition classifier output is not part of this specific check — a
separate audit trail handles material state, and I don't need its labels for
the record I'm building. The cycles for this walk-through, in production
order, are: 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970. Once
you've identified the first-departure cycle for tool condition, provide the
cycle ID as your ANSWER so I can enter it into the maintenance-schedule log
under the transition-point field.

## T3-first-not-new-HIGH-C

For our current documentation package supporting the annual quality audit, we
need per-cohort records identifying the earliest cycle in each production
window whose tool-condition classifier predicts something other than 'New'.
The auditor has requested that each such identification be traceable to the
underlying sensor data and the specific classifier model used for the
prediction. Our pipeline uses a dedicated tool-condition classifier that
outputs one of three labels — New, Worn, or Damaged — based on the four
sensor channels captured during the welding cycle. For this specific record
in the documentation package, the cycle window in processing order is 12798,
12810, 12855, 12891, 12915, 12923, 12938, 12970. The walk-through must
proceed in the given processing order. Once you've identified the first cycle
whose tool-condition classifier prediction is not 'New', provide the cycle ID
as your ANSWER so I can insert it into the audit tracking spreadsheet under
the transition-point field for this cohort record.
