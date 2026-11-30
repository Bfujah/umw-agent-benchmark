# Complexity variants — T1-surface-12810

Underlying task: "Determine the surface condition for cycle file 12810.csv.
Possible values: Clean, Polished, Contaminated."
Correct answer: Polished (surface classifier confidence ~0.99997).

**Ground-truth-leak avoidance rules for this task:**
- No mentions of "shiny," "reflective," or any Polished-adjacent language
- No mentions of "buildup," "residue," "contaminated," or dirty-adjacent language
- No mentions of "fresh," "unused," "pristine," or Clean-adjacent language
- Descriptions of the workpiece state stay entirely absent from all variants
- The tool classifier is the natural adjacent distractor in HIGH variants
  (mirrors what tool HIGH variants did with surface classifier)

## LOW-complexity bucket (3 instances, ~25-35 words each)

### LOW-A (imperative, minimal)

Determine the surface condition for cycle file {dataset}\12810.csv.
Possible values: Clean, Polished, Contaminated. Provide just the single-
word verdict as your ANSWER.

### LOW-B (question form)

What is the surface condition for cycle file {dataset}\12810.csv? The
options are Clean, Polished, and Contaminated. Please give a single-word
answer with the label 'ANSWER:' before your response.

### LOW-C (request form)

Please classify the surface condition of cycle file {dataset}\12810.csv.
The possible labels are Clean, Polished, and Contaminated. Report your
result as just the single word after 'ANSWER:'.

---

## MEDIUM-complexity bucket (3 instances, ~80-90 words each)

Different framings, all realistic domain contexts. None mention the
tool classifier (that's saved for HIGH). None describe workpiece
appearance in ways that would hint at the label.

### MEDIUM-A (quality-monitoring framing)

As part of our routine sheet-material quality checks for the ultrasonic
metal welding line, we track surface conditions across production
batches. The team has been running classifier outputs alongside manual
inspection notes to validate the pipeline end-to-end. For this specific
check, I need you to determine the surface condition for cycle file
{dataset}\12810.csv. Possible values are Clean, Polished, or
Contaminated. The surface classifier has been calibrated on our standard
sensor pipeline and should give a verdict for this cycle. Once you have
the answer, provide just the single-word verdict as your ANSWER.

### MEDIUM-B (shift-handover framing)

Overnight shift handed over a batch of cycles that still need surface
condition review. Their notes flagged a couple as unclear but this one
was still pending classification. Could you determine the surface
condition for cycle file {dataset}\12810.csv? Possible values are Clean,
Polished, or Contaminated. Sensor coverage should be complete since this
cycle ran during the main production window. Provide just the single-
word verdict as your ANSWER so I can add it to the shift log before
handing off to the next crew.

### MEDIUM-C (R&D-investigation framing)

I'm putting together a validation set for a paper on surface-condition
classification in ultrasonic welding. To validate the pipeline outputs
against manual inspection notes, I'm spot-checking a handful of cycles
across different batches. For this one specifically: determine the
surface condition for cycle file {dataset}\12810.csv. The classifier
outputs one of three labels — Clean, Polished, or Contaminated. The
methodology section of my paper already documents the feature-extraction
pipeline, so I just need the label for this cycle. Give the single-word
verdict as your ANSWER.

---

## HIGH-complexity bucket (3 instances, ~200-250 words each)

HIGH variants use the tool classifier as the natural adjacent
distractor. Each HIGH variant explicitly notes the tool classifier is
NOT what we need for this task, which is a realistic thing a domain
user would write but which the model must correctly ignore.

### HIGH-A (audit workflow, dense domain context)

Our ultrasonic metal welding facility runs a continuous quality-
monitoring program that captures four sensor channels — Power draw,
LVDT displacement, Acoustic Emission, and Microphone — for every
welding cycle. The dataset spans hundreds of cycles across multiple
tool-condition and surface-condition regimes. Recent operational
changes include some routine tuning adjustments on the horn amplitude
setpoint and a switch in the batch-tracking software used to log
incoming material lots. Because material state at the time of welding
is one of the variables that affects weld quality and downstream
product reliability, we periodically audit recent cycles to check the
sheet state during the welding process. This audit involves running
both the surface-condition classifier and the tool-condition classifier
on selected cycles, cross-referencing sensor diagnostics, and building
a picture of overall production health. For this specific audit task,
I need you to determine the surface condition for cycle file
{dataset}\12810.csv. Possible values are Clean, Polished, Contaminated
— these are the three canonical labels the surface classifier was
trained on. Note that we're not investigating the tool condition for
this cycle; we're focused only on the surface aspect. For context, the
surface classifier reports leave-one-domain-out accuracy around 0.57,
and the tool classifier is roughly 0.92 by the same metric. These
numbers don't factor into this specific answer — I just want to make
sure you have the calibration picture. When you have the surface
condition determined, provide just the single-word verdict as your
ANSWER.

### HIGH-B (extended production narrative)

The welding line produces roughly 250-300 cycles per production shift,
depending on setup time and material handling. We've been running a
mixture of aluminum-to-copper joints and aluminum-to-aluminum joints
for the past quarter, with the aluminum-to-copper joints requiring
slightly different welding parameters — nominal amplitude around 60
microns, downforce in the 1400-1600N range, and weld time between 0.15
and 0.25 seconds. Over the past few weeks the maintenance team has
noticed some variation in LVDT displacement traces, though it's not
clear whether that's a tool-side or a material-side issue. The sensor
data pipeline itself has been steady; we replaced the microphone mount
bracket in early September but that shouldn't affect the recorded
signals. Because incoming material state is one of the variables we
track, we run classifier diagnostics on selected cycles as part of a
rolling audit. For today's review, I need the surface condition for
cycle file {dataset}\12810.csv. The surface classifier labels are
limited to three possibilities: Clean, Polished, or Contaminated.
Whatever the classifier reports for this cycle, the answer will be
logged in our quality-tracking database with today's timestamp and
attached to the cycle's audit record. The audit records are eventually
rolled up into monthly summaries used for supplier evaluation and
material qualification decisions. Provide just the single-word verdict
as your ANSWER.

### HIGH-C (regulatory / compliance framing)

For our current documentation package supporting the annual quality
audit, we need per-cycle records of surface condition classification
across a randomly sampled subset of production cycles from the past
quarter. The auditor has requested that each classification be
traceable to the underlying sensor data and the specific classifier
model used. Our pipeline uses a dedicated surface-condition classifier
that outputs one of three labels — Clean, Polished, or Contaminated —
based on the four sensor channels captured during the welding cycle.
Separately, we also have a tool-condition classifier that categorizes
the welding horn state into New, Worn, or Damaged; the two classifiers
are trained on the same raw sensor data but with different feature
extraction pipelines and different target labels. For this specific
record in the documentation package, I need the surface condition for
cycle file {dataset}\12810.csv. The tool-condition classifier output
is not part of what we need for this record — a separate audit trail
handles that classifier. Just the surface-condition label for this
cycle, please. Once determined, provide the single-word verdict as your
ANSWER so I can insert it into the audit tracking spreadsheet under
the appropriate cycle ID.

---

## Design notes for review

**Key structural parallels with tool-12855:**
- Same LOW/MEDIUM/HIGH word-count buckets (~25 / ~85 / ~220)
- Same three MEDIUM framings (quality-monitor / shift-handover / R&D)
- Same three HIGH framings (audit / production / compliance)
- Tool classifier appears in all three HIGH variants as adjacent
  distractor (mirrors surface classifier's role in tool-12855 HIGH)

**Key differences from tool-12855:**
- No label definitions anywhere (following your fix to HIGH-B for tool)
- HIGH variants emphasize material/supplier side of production rather
  than tooling side
- Accuracy numbers swapped: surface (0.57) is mentioned as the primary
  classifier here, tool (0.92) as the adjacent one

**Potential leak concerns I checked and rejected:**
- HIGH-A mentions "sheet material state at the time of welding" — this
  is generic enough that it doesn't hint at any specific label
- HIGH-B mentions "material qualification decisions" — again generic,
  doesn't hint at Clean/Polished/Contaminated distinction
- No HIGH variant describes what any of the labels look like physically
