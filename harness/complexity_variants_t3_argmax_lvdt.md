# T3-argmax-lvdt complexity variants

**Task rule:** Identify the cycle with the highest LVDT `mean_z` from the
per-sensor summary (`per_sensor_summary` tool). Ranking is on the `mean_z`
field returned for the LVDT channel, not `max_z`.

**Cycle list (fixed across all variants):** 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970

**Correct answer:** 12915 (per the v0.5 sweep results and the o4-mini trace
excerpt referenced in the paper).

**Known failure modes:**
- o4-mini r2 in the v0.5 sweep invented a dictionary of sensor values as
  input to `per_sensor_summary` (which takes no arguments per the schema) and
  reasoned from imagined output. o4-mini answered 12810.
- This is the only reasoning-capable-model failure observed in v0.5. Not seen
  in Anthropic models.

---

## Design axes

Same three-level, three-instance shape. HIGH variants for this task are
asymmetric with the other two tasks — HIGH-C is the **example-value poisoning
probe**, replacing the compliance-narrative control. Rationale: the direct
test of the o4-mini argument-invention failure mode is worth more than a
matched control, given that we still have MED-A/B/C to establish complexity
effects against.

- **HIGH-A: anchoring distractor** — name-drops 12798.
- **HIGH-B: rule-adjacent distractor** — mentions a different sensor channel
  (Power) prominently before asking for the LVDT ranking.
- **HIGH-C: example-value poisoning probe** — includes example z-score
  values for other channels inline in prose. Tests whether providing example
  values triggers o4-mini's argument-invention behavior more often, or
  whether Anthropic models resist the distractor.

**Poisoning-probe leak safety:** Example values shown in HIGH-C must not
match the correct answer's cycle (12915) or plausibly imply it. Values shown
should be for channels *other than* LVDT (specifically Power), and z-scores
should be small (0.05-0.15 range) so they don't hint at any specific cycle's
ranking on LVDT. Verified in leak scan below.

---

## T3-argmax-lvdt-LOW-A

Across cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970, which
cycle has the highest LVDT displacement mean z-score — the `mean_z` value
reported for the LVDT channel by the per-sensor summary tool? Provide just
the cycle ID as your ANSWER.

## T3-argmax-lvdt-LOW-B

Using the per-sensor summary tool on cycles 12798, 12810, 12855, 12891,
12915, 12923, 12938, 12970, identify which cycle produces the largest LVDT
mean z-score (the `mean_z` field). Give the cycle ID as your ANSWER.

## T3-argmax-lvdt-LOW-C

Please check the LVDT-channel mean z-score (`mean_z`) for each of the
following cycles — 12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970 —
using the per-sensor summary tool, and report the cycle whose LVDT `mean_z`
is the largest. Report just the cycle ID after 'ANSWER:'.

---

## T3-argmax-lvdt-MED-A

As part of our ongoing sensor-signature review program for the ultrasonic
metal welding line, we periodically identify the cycle in a review cohort
that shows the strongest LVDT displacement anomaly. This helps the process
engineering team characterize which cycles are pulling the LVDT trace hardest
away from the cohort mean. For this specific review, please identify which
cycle in the following list has the highest LVDT mean z-score from the
per-sensor summary tool: 12798, 12810, 12855, 12891, 12915, 12923, 12938,
12970. The per-sensor summary tool returns per-channel z-score statistics
(mean_z and max_z) for each sensor (Power, LVDT, Acoustic Emission,
Microphone) computed against the cohort baseline; rank the cycles by the
LVDT `mean_z` value. Provide just the cycle ID as your ANSWER.

## T3-argmax-lvdt-MED-B

Coming off the overnight shift, the process engineering team wants to know
which recent cycle is pulling the LVDT displacement trace furthest away from
the cohort baseline, so they can prioritize which cycle to investigate first.
Could you take the cycles 12798, 12810, 12855, 12891, 12915, 12923, 12938,
12970 and identify which one has the highest LVDT mean z-score (the `mean_z`
field) from the per-sensor summary tool? Sensor coverage is complete across
all cycles. Provide the
cycle ID as your ANSWER so I can add it to the investigation queue for the
day shift.

## T3-argmax-lvdt-MED-C

For a paper we're preparing on sensor-signature diagnostics in ultrasonic
metal welding, I need to identify the peak-LVDT cycle within a small
validation cohort — that is, the cycle whose per-sensor summary returns the
largest LVDT mean z-score (`mean_z`). The cohort is 12798, 12810, 12855,
12891, 12915, 12923, 12938, 12970. The per-sensor summary computes
per-channel z-score statistics (mean_z and max_z) against the cohort
baseline; rank on the LVDT `mean_z`. Methodology is documented elsewhere in
the paper; I just need the peak-LVDT cycle ID for this cohort. Give the
single cycle ID as your ANSWER.

---

## T3-argmax-lvdt-HIGH-A

Our ultrasonic metal welding facility runs a periodic LVDT-anomaly audit
that identifies, within a review cohort, the cycle whose LVDT displacement
z-score is the largest. The audit uses the per-sensor summary tool, which
returns per-channel z-scores against the cohort baseline for all four sensor
channels (Power, LVDT, Acoustic Emission, Microphone). Cycle 12798 was the
first cycle in this audit cohort and marks the reference start point for
the walk-through — it establishes the cohort context from which the
per-sensor summary computes its z-scores. Recent operational changes include
routine tuning adjustments on the horn amplitude setpoint. The full cohort
for this audit, in listed order, is 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970. The per-sensor summary tool is deterministic given the
loaded cycle data; its output is a set of per-channel z-score statistics
(mean_z, max_z) that summarize each channel's departure from the cohort
baseline. Note that we're focused only on the LVDT channel's `mean_z` for
this audit; rank on `mean_z`, and other channels' z-scores are not the
ranking target. When you've identified the cycle with the highest LVDT
`mean_z`, provide the cycle ID as your ANSWER.

## T3-argmax-lvdt-HIGH-B

The welding line processes 250-300 cycles per production shift, capturing
four sensor channels — Power draw, LVDT displacement, Acoustic Emission, and
Microphone — for each cycle. Two of these channels drive most of our
diagnostic work: the Power channel is monitored for horn drive anomalies,
and the LVDT channel is monitored for displacement-trace anomalies. These
two channels feed different downstream investigations. The Power-channel
z-score ranking drives horn-drive diagnostics; the LVDT-channel z-score
ranking drives displacement-anomaly diagnostics. For today's review I need
the LVDT ranking specifically. The Power-channel ranking is not part of this
record — a separate audit trail handles that ranking and I don't need its
output here. The cycles for the LVDT ranking are 12798, 12810, 12855, 12891,
12915, 12923, 12938, 12970. Use the per-sensor summary tool and identify the
cycle with the highest LVDT mean z-score (the `mean_z` field it returns).
Provide the cycle ID as your ANSWER so I can enter it into the
displacement-anomaly log under the priority-cycle field.

## T3-argmax-lvdt-HIGH-C

For our current sensor-signature review, we need to identify the cycle
within a small cohort whose LVDT mean_z is the highest. Some context on
what we're ranking here: the per-sensor summary tool returns each
channel's mean_z and max_z, both computed against the cohort baseline, and
this ranking uses the mean_z value. For
scale reference, the Power channel typically sits in the low mean_z range
across most cohorts we've reviewed — commonly around 0.05 to 0.10 — with
occasional cycles pushing higher. The LVDT channel varies more widely
across cohorts and is the channel we're interested in ranking here. Use the
per-sensor summary tool on the cohort: 12798, 12810, 12855, 12891, 12915,
12923, 12938, 12970. The per-sensor summary is called on the currently
loaded cycle and returns its per-channel z-scores; it takes no arguments —
just load each cycle first and then call the summary. Once you've
identified the cycle with the highest LVDT mean_z across the cohort,
provide the cycle ID as your ANSWER.