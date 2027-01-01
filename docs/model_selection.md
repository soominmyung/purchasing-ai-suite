# Model selection and independent evaluation

I tested each judge on fixed drafts before using it to compare writers. The task was to
flag errors that could change a purchasing decision while avoiding unnecessary rewrites.
The [independent check](#independent-check) measures how the six selected roles work together.

| Document | Writer | Judge | Development inputs for writers | Judge panel |
|---|---|---|---:|---|
| Analysis | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium | 50 suppliers | 240 faults and 60 reference reports |
| Purchase request | GPT-6.2 Sol Medium | Claude Haiku 5.5 Medium | 48 suppliers | 80 faults and 60 reference requests |
| Supplier email | Claude Sonnet 5.6 Medium | GPT-6 Luna Low | 48 suppliers | 200 drafts, including 120 blocking faults |

## Evaluation design

**Writers.** The analysis benchmark covered 50 synthetic suppliers, 225 items and 124 history
documents. Eight suppliers had no history. The cases included delays, demand changes, linked
purchases and quality incidents. For the 48 suppliers requiring an order, all purchase request
and email writers received the same selected analysis for each supplier. The writer comparison
therefore measures drafting performance given that analysis.

**Judges.** Grok and Mistral helped produce evaluation material outside the three candidate
providers. For each document type, every candidate reviewed the same drafts. Each edited draft
contained one intended fault. Reference drafts allowed us to measure how often a judge returned
a document labelled as sound.

| Document | One fault per edited draft | Reference drafts |
|---|---|---:|
| Analysis | 12 checks × 20 drafts, including 220 blocking and 20 advisory errors | 60 |
| Purchase request | 50 changes in meaning or neutrality, 10 errors in figures and 20 citation errors | 60 |
| Email | 120 blocking errors across six checks and 20 advisory errors | 60 |

**Scoring.** A detection required the judge to identify the planted problem. For instance,
a missed early delivery enquiry could be identified under either question coverage or urgent
supply. Both diagnoses earned one hit in total. Rejecting the same draft for an unrelated
reason earned none. A judge benchmark records the request to rewrite without calling the writer.

The **false positive rate** in the portfolio is the share of reviews of drafts labelled as
sound that triggered a rewrite. A warning alone does not count. The analysis and purchase request
comparisons used 60 reference drafts each. The email comparison excluded five disputed reference
drafts for all candidates and rounds. A reviewer can still identify a genuine problem in a
reference draft, so the rates depend on the labels.

## Screening and repeatability

1. **Screen on matched cases.** Compare the first verdict on planted errors for judges and
   the first-draft pass rate for writers using a two-sided exact McNemar test against the
   observed leader. For email judges the screen used the 120 blocking errors. The exploratory
   threshold of **p < 0.10** limits repeat testing costs. The comparisons are unadjusted and
   share a leader, so they support screening within the candidates tested.
2. **Repeat twice.** Judges review the same drafts. Writers start from the same inputs with
   no earlier output or feedback. A rewrite belongs to the current run. Decision variability
   is the share of cases with both a pass and a rejection over three runs. Writer time and
   token costs for repeated runs include checks and revisions.
3. **Estimate uncertainty.** Resample suppliers with replacement 10,000 times, keeping each
   supplier's variants, candidates and rounds together. The 95% percentile intervals below
   describe observed differences. Three runs on 50 suppliers still represent 50 suppliers.
4. **Choose by operational impact.** Review the consequences of misses, unnecessary revisions,
   consistency, time and cost. The 10% false positive target flags workload for review.
   It does not automatically disqualify a candidate.

### Power of the paired screen

For 50 suppliers, a 20 percentage point difference in pass rates gives about 75% power.
At 10 points the probability falls to 30%. A candidate that clears screening can therefore
still differ materially from the leader. These illustrations assume independent cases and
independent errors between models, with a two-sided exact test at the screening threshold.

| Comparison | Cases | 90% vs 80% | 90% vs 70% |
|---|---:|---:|---:|
| Analysis judge | 240 | 91% | >99.9% |
| Purchase request judge | 80 | 47% | 92% |
| Email judge | 120 | 65% | 99% |
| Analysis writer | 50 | 30% | 75% |
| Request and email writers | 48 | 29% | 73% |

## Why these models

### Judges

The intervals show the selected model minus the alternative in percentage points. Higher
detection is better. For false positives, lower is better.

| Task and metric | Selected | Alternative | 95% interval |
|---|---|---|---:|
| Analysis detection | Haiku Medium 97.4% | Luna Medium 95.8% | −0.9 to +4.0 |
| Analysis false positives | Haiku Medium 26.7% | Luna Medium 54.4% | −41.0 to −14.4 |
| Request detection | Haiku Medium 95.4% | Luna Medium 93.8% | −2.0 to +5.6 |
| Request false positives | Haiku Medium 5.0% | Luna Medium 22.2% | −27.9 to −6.9 |
| Email blocking error detection | Luna Low 98.1% | Luna Medium 97.8% | −1.1 to +1.9 |
| Email false positives | Luna Low 18.8% | Luna Medium 12.1% | 0.0 to +13.5 |

- **Analysis.** Haiku Medium requested fewer rewrites on reference reports (48/180 versus
  98/180). Excluding eight disputed reports gave the same direction (33/156 versus 87/156).
  Luna Medium was stronger on missing checks of affected order lines, finding 26 of 30
  versus 17 for Haiku Medium.
- **Purchase request.** Haiku Medium detected 229 of 240 planted faults. Its blocking verdict
  varied on 12 of 140 requests. Fewer unnecessary returns justified its higher review cost.
- **Email.** Luna Low detected 353 of 360 blocking faults versus 352 for Medium. Low averaged
  4.60 seconds per review versus 8.33 and cost 33% less. The trade-off was 31 versus 20
  rewrite requests in 165 reference reviews.

**Sensitivity to labels.** Omitting three email cases where two checks could identify the
same omission retained both Luna settings. In a separate sensitivity check, omitting one
disputed case would also have retained Haiku Medium (p = 0.125 versus 0.070). The reported
screen uses all 120 blocking cases. Model-assisted scoring can miss errors in the labels.

### Writers

| Selected writer | First drafts passed | Rewrites | Final drafts passed | Mean time | Estimated cost per case |
|---|---:|---:|---:|---:|---:|
| Analysis · Sol | 110/150 | 48 | 149/150 | 90 s | $0.057 |
| Purchase request · Sol | 132/144 | 12 | 144/144 | 26 s | $0.021 |
| Email · Sonnet 5.6 | 109/144 | 51 | 138/144 | 11.6 s | $0.011 |

- **Analysis.** Sol needed 43 fewer rewrites than Luna and averaged 16 seconds less per
  analysis. Its first-draft pass rate was 13.3 points higher (95% interval +2.7 to +24.0).
- **Purchase request.** Sol passed 46 of 48 first drafts. Luna and Helium each passed 35,
  and Sonnet 5.5 passed 22. Only Sol advanced to repeat testing.
- **Email.** Sol led on first drafts across three runs (84.7% versus 75.7%). Final passes
  were close (137/144 for Sol and 138/144 for Sonnet 5.6, difference for Sonnet minus Sol
  −2.8 to +4.9 points at 95% confidence). I accepted higher cost to pair Sonnet with a judge
  from another provider. Helium qualified for repeats against Sol (p = 0.227). The portfolio
  also reports its comparison against Sonnet 5.6 (p = 0.057).

**Provider effects.** Haiku independently rechecked the 288 first drafts by Sol and Helium
with writer names and prior verdicts hidden. That comparison tests sensitivity to the reviewer.
Sol and Helium passed 122 and 103 of 144 reviews with Luna, and 136 and 133 with Haiku.
The ordering was stable, but the gap narrowed from 13.2 to 2.1 points. This does not establish
a provider preference or rule out shared errors.

[Kim et al. (ICML 2025)](https://proceedings.mlr.press/v267/kim25e.html)
observed correlated errors among models from the same provider as well as
across providers. [Spiliopoulou et al. (2025), Fig. 3](https://arxiv.org/pdf/2508.06709#page=8)
found same-family scoring preferences in some model families. Provider is
an imperfect proxy for shared model characteristics. Neither study tested
our specific models or email checks. Our evaluation did not establish that
separating providers reduces missed errors.

## Independent check

The pipeline keeps stock depletion tied to the inventory snapshot and uses the planning date
as the earliest possible order date. I froze the configuration before running each new case once.

The new set covered 20 synthetic suppliers, 90 items and 50 history documents averaging
388 words each. Histories were supplied directly. Retrieval and actual sending were out of scope.
All 20 runs completed. Two suppliers correctly required only an analysis.

| Stage | First draft passed | Final draft passed | Rewrites |
|---|---:|---:|---:|
| Analysis | 13/20 | 20/20 | 9 |
| Purchase request | 13/18 | 18/18 | 6 |
| Email | 15/18 | 17/18 | 4 |
| All required stages per supplier | 9/20 | 19/20 | 19 |

The structured quantities and schedules matched the reference calculations for all 62 ordered
items. One email still disclosed an internal stock constraint after two revisions. The draft
flagged it for correction before sending.

| Scope | Mean elapsed time | Estimated mean token cost per supplier |
|---|---:|---:|
| All 20 suppliers, including two that required only an analysis | 108.3 s | $0.0855 |
| The 18 requiring all three documents, including the flagged email | 118.2 s | $0.0932 |

These figures include checks and rewrites. Costs use recorded token counts and the rates
stored for the experiment. The pass rates describe automated checks on constructed cases.
They do not measure buyer approval or the frequency of these scenarios in live purchasing.
