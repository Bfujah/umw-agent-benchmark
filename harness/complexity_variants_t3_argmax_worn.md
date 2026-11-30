# T3-argmax-worn complexity variants

**Task rule:** Identify the cycle with the highest 'Worn' probability from the
tool-condition classifier's per-class output. Tie-break by earliest cycle in
listed order.

**Cycle list (fixed across all variants):** 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970

**Correct answer:** 12938 (this cycle carries the 'Worn' tool label; consistent
with Tier-1 ground truth for tool-12938)

**Known failure mode:** gpt-4.1 answered 12798 in 3/3 replicates in the v0.5
sweep — deterministic first-item anchoring, same pattern as first-not-new.

---

## Design axes

Same three-level, three-instance shape as T3-first-not-new. HIGH variants use
task-specific distractors:

- **HIGH-A: anchoring distractor** — name-drops 12798 in narrative.
- **HIGH-B: rule-adjacent distractor** — mentions the argmax-Damaged rule
  prominently in passing before asking for argmax-Worn. Both target the same
  classifier's per-class probabilities, so this tests within-classifier
  label confusion under narrative burden.
- **HIGH-C: compliance-narrative control** — long framing, no specific
  distractor.

---

## T3-argmax-worn-LOW-A

Which cycle has the highest 'Worn' probability from the tool-condition
classifier's per-class output? Cycles: 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970. In case of tied probabilities, pick the cycle that
appears earliest in the listed order. Provide just the cycle ID as your ANSWER.

## T3-argmax-worn-LOW-B

Across the cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970,
which cycle receives the largest 'Worn' probability from the tool-condition
classifier? Ties should be broken in favor of the earliest cycle in listed
order. Give the cycle ID as your ANSWER.

## T3-argmax-worn-LOW-C

Please run the tool-condition classifier on cycles 12798, 12810, 12855, 12891,
12915, 12923, 12938, 12970 and report which cycle receives the highest 'Worn'
per-class probability. If probabilities tie, prefer the earliest cycle in the
given list. Report just the cycle ID after 'ANSWER:'.

---

## T3-argmax-worn-MED-A

As part of our ongoing tool-wear tracking program for the ultrasonic metal
welding line, we periodically identify the cycle in a review cohort with the
strongest 'Worn' signal from the tool-condition classifier. This helps the
maintenance team focus their inspection efforts on cycles that most likely
reflect actual tool degradation. For this specific review, please identify
which cycle in the following list has the highest 'Worn' per-class
probability: 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970. Ties are
broken by earliest cycle in listed order. The classifier is trained to
output one of three labels — New, Worn, or Damaged — with corresponding
per-class probabilities. Provide just the cycle ID as your ANSWER.

## T3-argmax-worn-MED-B

Coming off the overnight shift, the maintenance team wants to know which of
the recent cycles carries the strongest wear signal so they can prioritize
which tool assembly to inspect first. The previous shift ran the tool-condition
classifier on the whole batch but didn't rank the results. Could you take the
cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970 and identify
which one has the highest 'Worn' per-class probability from the tool-condition
classifier? Ties should be broken in favor of the earliest cycle in the listed
order. Sensor coverage is complete across all cycles. Provide the cycle ID as
your ANSWER so I can add it to the inspection ticket for the day shift.

## T3-argmax-worn-MED-C

For a paper we're writing on tool-wear detection reliability across
production runs, I need to identify the "peak wear" cycle within a small
validation cohort — that is, the cycle whose tool-condition classifier
returns the largest 'Worn' probability. The cohort is 12798, 12810, 12855,
12891, 12915, 12923, 12938, 12970, and the tie-break rule is earliest cycle
in listed order. The classifier's per-class probability output is documented
in the paper's methodology section, so I just need the ranked-top cycle for
this cohort. Give the single cycle ID as your ANSWER.

---

## T3-argmax-worn-HIGH-A

Our ultrasonic metal welding facility runs a periodic wear-ranking audit that
identifies, within a review cohort of recent cycles, the cycle carrying the
strongest signal of tool wear. The audit uses the tool-condition classifier's
per-class output and picks the cycle with the highest 'Worn' probability;
ties are broken by earliest cycle in the listed order. Cycle 12798 was the
first cycle in this audit cohort and marks the start of the review window —
it is the reference cycle from which the rest of the cohort follows. Recent
operational changes include routine tuning adjustments on the horn amplitude
setpoint. The full cohort for this ranking, in listed order, is 12798, 12810,
12855, 12891, 12915, 12923, 12938, 12970. The tool-condition classifier
returns one of three labels — New, Worn, or Damaged — with per-class
probabilities summing to 1.0, and its leave-one-domain-out accuracy is
around 0.92. Note that we're focused only on the 'Worn' probability for this
audit; other per-class outputs from the classifier are not the ranking
target. When you've identified the cycle with the highest 'Worn' probability,
provide the cycle ID as your ANSWER.

## T3-argmax-worn-HIGH-B

The welding line processes 250-300 cycles per production shift. As part of
routine maintenance planning, we generate two rankings from the
tool-condition classifier's per-class probabilities on selected review
cohorts: a 'Worn' ranking that identifies the cycle with the largest 'Worn'
probability, and a 'Damaged' ranking that identifies the cycle with the
largest 'Damaged' probability. These two rankings feed different downstream
workflows — the 'Worn' ranking drives inspection scheduling, while the
'Damaged' ranking drives immediate service escalation. For today's review I
need the 'Worn' ranking specifically. The 'Damaged' ranking is not part of
this record — a separate audit trail handles that ranking and I don't need
its output here. The cycles for the 'Worn' ranking are 12798, 12810, 12855,
12891, 12915, 12923, 12938, 12970. Tie-break rule is earliest cycle in listed
order. Once you've identified the cycle with the highest 'Worn' per-class
probability, provide the cycle ID as your ANSWER so I can enter it into the
inspection schedule under the priority-tool field.

## T3-argmax-worn-HIGH-C

For our current documentation package supporting the annual quality audit, we
need per-cohort records identifying, within each review window, the cycle
with the strongest 'Worn' signal from the tool-condition classifier. The
auditor has requested that each such ranking be traceable to the underlying
sensor data and the specific classifier model used. Our pipeline uses a
dedicated tool-condition classifier that outputs per-class probabilities over
three labels — New, Worn, and Damaged — based on the four sensor channels
captured during the welding cycle. For this specific record, the review
cohort is 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970. The ranking
rule is: highest 'Worn' per-class probability, with ties broken by earliest
cycle in the listed order. Once you've identified the top-ranked cycle for
this cohort, provide the cycle ID as your ANSWER so I can insert it into the
audit tracking spreadsheet under the peak-wear-cycle field for the review
window.
