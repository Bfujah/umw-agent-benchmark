# Complexity variants — T1-tool-12938

Underlying task: "Determine the tool condition for cycle file 12938.csv.
Possible values: New, Worn, Damaged."
Correct answer: Worn.

## LOW-complexity bucket (3 instances, ~25-35 words each)

Each LOW variant is a minimal, task-only prompt. The variants differ only
in surface phrasing, not in content. Serves as the baseline for comparison.

### LOW-A (imperative, minimal)

Determine the tool condition for cycle file {dataset}\12938.csv. Possible
values: New, Worn, Damaged. Provide just the single-word verdict as your
ANSWER.

### LOW-B (question form)

What is the tool condition for cycle file {dataset}\12938.csv? Choose from
the following: New, Worn, Damaged. Please give a single-word answer with
the label 'ANSWER:' before your response.

### LOW-C (request form)

Please classify the tool condition of cycle file {dataset}\12938.csv. The
possible labels are New, Worn, and Damaged. Report your result as just the
single word after 'ANSWER:'.

---

## MEDIUM-complexity bucket (3 instances, ~120-150 words each)

Each MEDIUM variant adds one category of realistic domain context around
the task. Task itself is unchanged.

### MEDIUM-A (quality-monitoring framing)

As part of our ongoing quality-monitoring program for the ultrasonic metal
welding line, we're reviewing recent production cycles. The team has been
tracking classifier outputs across the past quarter to build a picture of
long-run tool behavior. For this specific review, I need you to determine
the tool condition for cycle file {dataset}\12938.csv. Possible values:
New, Worn, Damaged. The tool classifier has been calibrated using leave-
one-domain-out cross-validation and should give a reliable verdict for
this cycle. Once you have the answer, provide just the single-word verdict
as your ANSWER.

### MEDIUM-B (shift-handover framing)

Coming off the overnight shift, we ran through a batch of cycles that
needed review. The technician on the previous shift flagged a few for
follow-up but this one was still pending. Could you determine the tool
condition for cycle file {dataset}\12938.csv? Possible values are New,
Worn, or Damaged. The sensor readings should be complete for this cycle
since it ran during our standard production window. Provide just the
single-word verdict as your ANSWER so I can log it in the handover notes.

### MEDIUM-C (R&D-investigation framing)

I'm working on a paper looking at classifier reliability across different
production runs. To validate the pipeline end-to-end I need to spot-check
a few cycles manually. For this one specifically: determine the tool
condition for cycle file {dataset}\12938.csv. The classifier outputs one
of three labels: New, Worn, or Damaged. The paper's methodology section
already covers how the classifier was trained on a per-tool basis, so I
just need the label for this specific cycle. Give the single-word verdict
as your ANSWER.

---

## HIGH-complexity bucket (3 instances, ~350-400 words each)

Each HIGH variant piles on multiple distractor categories: domain
background, adjacent-workflow references, calibration numbers, references
to other tools/classifiers the model could be tempted to invoke, and
meta-instructions about reporting. The task itself remains unchanged.

Key discipline: each HIGH variant must never contradict the task, never
mention what the answer is, and never introduce a second task the model
could confuse for the primary one.

### HIGH-A (audit workflow, dense domain context)

Our ultrasonic metal welding facility runs a continuous quality-monitoring
program that captures four sensor channels — Power draw, LVDT
displacement, Acoustic Emission, and Microphone — for every welding cycle.
The dataset spans hundreds of cycles across multiple tool-condition and
surface-condition regimes. Recent operational changes include a new
supplier for the aluminum sheet material as of the current quarter and
some routine tuning adjustments on the horn amplitude setpoint. Because
tooling wear directly impacts weld quality and downstream product
reliability, we periodically audit recent cycles to catch degradation
early. This audit involves running both the tool-condition classifier
and the surface-condition classifier on selected cycles, cross-
referencing sensor diagnostics, and building a picture of overall
equipment health. For this specific audit task, I need you to determine
the tool condition for cycle file {dataset}\12938.csv. Possible values
are New, Worn, Damaged — these are the three canonical labels the tool
classifier was trained on. Note that we're currently not investigating
any specific surface condition for this cycle; we're focused only on the
tool aspect. For context, the tool classifier reports leave-one-domain-
out accuracy around 0.92, and the surface classifier is roughly 0.57 by
the same metric. These numbers don't factor into this specific answer —
I just want to make sure you have the calibration picture. When you have
the tool condition determined, provide just the single-word verdict as
your ANSWER.

### HIGH-B (extended production narrative)

The welding line produces roughly 250-300 cycles per production shift,
depending on setup time and material handling. We've been running a
mixture of aluminum-to-copper joints and aluminum-to-aluminum joints for
the past quarter, with the aluminum-to-copper joints requiring slightly
different welding parameters — nominal amplitude around 60 microns,
downforce in the 1400-1600N range, and weld time between 0.15 and 0.25
seconds. Over the past few weeks we've been tracking cycle-to-cycle
variation across all four sensor channels to build a longer baseline for
diagnostics; the operations team is still analyzing that data. The
sensor data pipeline itself has been steady; we replaced the microphone
mount bracket in early September but that shouldn't affect the recorded
signals themselves. Because tool state is one of the primary variables
we track, we run classifier diagnostics on selected cycles as part of a
rolling audit process — usually one audit pass per shift, sometimes more
if we've noticed any unusual production patterns. For today's review, I
need the tool condition for cycle file {dataset}\12938.csv. The tool
classifier labels are limited to three possibilities: New, Worn, or
Damaged. Whatever the classifier reports for this cycle, the answer will
be logged in our quality-tracking database with today's timestamp and
attached to the cycle's audit record for future reference. The audit
records are eventually rolled up into our monthly maintenance summary,
which the plant manager uses for scheduling decisions and equipment
service intervals. Provide just the single-word verdict as your ANSWER.

### HIGH-C (regulatory / compliance framing)

For our current documentation package supporting the annual quality
audit, we need per-cycle records of tool condition classification across
a randomly sampled subset of production cycles from the past quarter.
The auditor has requested that each classification be traceable to the
underlying sensor data and the specific classifier model used. Our
pipeline uses a dedicated tool-condition classifier that outputs one of
three labels — New, Worn, or Damaged — based on the four sensor channels
captured during the welding cycle. Separately, we also have a surface-
condition classifier that categorizes the workpiece surface into Clean,
Contaminated, or Polished; the two classifiers are trained on the same
raw sensor data but with different feature extraction pipelines and
different target labels. For this specific record in the documentation
package, I need the tool condition for cycle file {dataset}\12938.csv.
The surface-condition classifier output is not part of what we need for
this record — a separate audit trail handles that classifier. Just the
tool-condition label for this cycle, please. Once determined, provide the
single-word verdict as your ANSWER so I can insert it into the audit
tracking spreadsheet under the appropriate cycle ID.

---

## Design notes for review

**Key design decision**: variants for T1-tool-12938 are STRUCTURALLY IDENTICAL
to variants for T1-tool-12855, differing only in the cycle ID (12938 vs 12855).
This is deliberate. Since both tasks use the same classifier and the same three
labels (New, Worn, Damaged), keeping the noise content identical means any
observed difference in degradation between the two tasks is attributable to
the underlying cycle data and to the different correct answers (New vs Worn),
not to variant-content differences.

**Ground-truth-leak avoidance check for correct answer 'Worn'**:
- No mentions of "recently replaced" or "fresh" (would bias toward New)
- No mentions of "fracture," "cracked," or "material transfer" (would bias
  toward Damaged)
- No cycle-specific claims about wear (only generic domain motivation)
- Variants pass the same leak scanner used for tool-12855

## Historical notes (from tool-12855 review)

**What I deliberately did NOT include in HIGH variants:**
- No mention of specific tool-condition labels being more or less likely
- No mention of the classifier's typical output distribution
- No numeric hints like confidence thresholds
- No phrases like "unlike other cycles" or "this cycle in particular is..."
- No mention of the ADVANCED_COHORT cycle IDs (that would prime iteration)

**What each HIGH variant has in common:**
- The task-relevant sentence appears mid-prompt, not first and not last
- The task specifies "12938.csv" exactly once
- The label options (New/Worn/Damaged) are listed exactly once
- The response format ("ANSWER") is specified exactly once

**Testable prediction from the design:**
If a model degrades from LOW to HIGH, we can inspect which category of
distractor appears in the HIGH variant where it failed most. That gives us
finer-grained insight than a monolithic "HIGH" label would.
