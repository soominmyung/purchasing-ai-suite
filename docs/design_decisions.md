# Purchasing decisions under uncertainty

[한국어](#한국어) · [Review criteria](eval_rubric.md#lead-time-decisions) · [Worked example](../dev/README.md)

A buyer facing a production or packing problem needs to know **what to do before the next
order deadline**. The supplier may be unable to give a recovery date. The system separates
what the supplier said, what the analyst assumed and what follows numerically from that
assumption. A buyer can challenge each part separately.

## 1. Allow a reasoned estimate when the supplier gives no date

A fixed allowance for every disruption would be easy to reproduce. It would also treat a
packing backlog and a complete production stop alike. Always retaining the baseline would
hide the risk of waiting too long.

The [analyst](../prompts/analysis.md) starts from 18 weeks. An explicit four-week extension
for all five products in the [Sandori example](../dev/README.md) gives 22 weeks. If the
supplier gives no duration, the buyer can keep the baseline with appropriate follow-up or
use a provisional allowance. The proposal must explain its size, identify the assumption
and say what needs confirmation. The judge reviews direction, magnitude and scope
(J3a–c). J2 checks whether open problems are addressed, including when no change is proposed.
An unsupported number or a claim of confirmation that the supplier never gave can block a draft.

<a id="buyer-decision"></a>

### Why a lead-time notice can call for a question

**Can the buyer see the risk and decide what to do before the order deadline?** That question
guides the [analysis review](eval_rubric.md#lead-time-decisions). The system drafts documents.
The buyer confirms the terms and decides whether and when to place the order.

Suppose a supplier asks for four extra weeks on new orders. The duration is clear. Whether
the notice covers a batch already in production may still be open. Asking whether that batch
is covered can give the buyer a concrete next step while the report provisionally retains
18 weeks. If waiting for the answer could leave a stock gap, the buyer also needs a way to
secure interim supply in time.

Requiring a revised number for every notice could turn an unresolved question of scope
into an assumption that carries through to the purchase request. J2a and J2b therefore
accept a relevant question, proposed change or action. Merely repeating the notice leaves
the risk open. A review pass does not establish that the supplier can meet the original date.

### Case 24

**The extra two weeks changed the buyer's immediate task.** One draft allowed another week
to place the order. The other called for an order immediately and interim supply by 1 August.

In this synthetic development case, the forwarder refused affected pallets. The supplier
had no compliant carton stock in reserve and goods needed repacking. It gave no recovery
date. One draft allowed two weeks for replacement and repacking. The other allowed four
weeks, explicitly including collection by the forwarder. Both requested confirmation.
The record did not establish how long any of those steps would take.

The snapshot was 7 March 2026. Item 812402 had 4,620 available cases and 21 weeks of
cover. UK sales normally ran at 220 cases per week. The forecast was 380 from June through
August, then back to 220. Both drafts applied the uplift only after planned regular arrival.

| Same item and history | Two-week allowance | Four-week allowance |
|---|---:|---:|
| Total planning lead time | 20 weeks | 22 weeks |
| Projected stockout | 1 Aug | 1 Aug |
| Latest order date shown to the buyer | 14 Mar | 7 Mar (overdue) |
| Planned regular arrival | 1 Aug | 8 Aug |
| Risk and gap | High, 0 weeks | Critical, 1 week |
| Days of higher demand covered by the regular order | 31 | 24 |
| Baseline for 26 weeks | 5,720 cases | 5,720 cases |
| Proposed regular order | **6,429 cases** | **6,269 cases** |

At 22 weeks the calculated order deadline was 28 February, before the snapshot. Code
uses 7 March as the earliest possible placement date. That is why two additional weeks
of lead time move the planned arrival by only one week.

Both drafts used `ceil(5720 + (380 − 220) × days / 7)`. The later arrival reduces the
regular order by 160 cases because one week of **incremental** demand falls before it.
The buyer must still cover the full shortage during that week. The 160 cases alone
would not cover a week of forecast demand.

**What passed.** Both drafts passed the applicable checks. The two planning assumptions
came from separate runs on the same input with different writer prompts. This comparison
illustrates sensitivity to assumptions. It neither isolates a prompt effect nor establishes
which forecast was more accurate. There are no observed receipts for this case. Before
committing, the buyer should verify carton availability, the collection slot and interim supply.

Run the [two scenarios](../tests/test_stock_figures.py) from the repository root without
a model call.

```sh
python -m pytest -q tests/test_stock_figures.py -k case_24
```

The test fixes the two assumed lead times, reproduces the figures and checks the August
overlap for this example. It does not recreate the model's choice or judge verdict.

## 2. Separate judgement from numerical verification

A second model could repeat the arithmetic, but the same calculation can be checked
exactly in code. The analyst still produces the figures it needs to reason about actions
in one response. [Code](../services/documents.py) recalculates risk, shortage and order
dates. C10 compares these with the structured answer. C5 [evaluates the proposed quantity
expression](../services/quantity_calculation.py) and checks the final rounding. J3b
examines the rates, period, assumptions and any double counting.

In a development check, adding one case to each of 24 proposals while keeping the formula
and factor fixed passed the factor tolerance in all 24. The expression check rejected all
24. A mathematically valid expression can still use a wrong period.
[Tests](../tests/test_quantity_calculation.py) verify that a valid expression still reaches the judge.

### Why a second judgement does not settle a date

In two successive rounds on the same 42 development drafts from 14 suppliers,
the judge caught 28 of 28 shifted arrivals and then 27 of 28. The same input can change
in either direction. Two documents went from pass to rejection and two from rejection
to pass. These are repeated observations on the same suppliers.

In `analysis-v2.4` the judge sees `original` and `proposed` together for each item.
C10 also compares [explicit regular arrivals](../services/arrival_dates.py) with the
schedule when a single-item stock finding states the planned order date. Code flagged
40 of 40 date edits used to develop this check. It recognised the target date pair in
14 of the 18 unedited drafts. None of the 18 triggered a date alert. This measures
coverage on known examples. J4 still examines every finding in context.

## 3. Run code checks before the judge

**Decision.** Keep the [code-first path](../services/agents.py) for this buyer-reviewed
drafting workflow. While a code rewrite remains, a blocking code error sends the draft
back immediately. Once that budget is exhausted the judge can review an attempt with
remaining code failures. The judge retains its own rewrite allowance.

A judge on every draft could catch independent errors earlier. It could also object to
several actions because they share one wrong stockout date. Fixing the date first gives
the judge a consistent basis for review. Routing only some failures to both checks adds
another decision. Even within C4, an extra citation to an unrelated item and duplicate
finding IDs have different implications for how much of the draft can be trusted.

### Evidence for the sequence

We counted one initial draft per supplier per variant across seven development runs.
The first two used the same 50 supplier scenarios. The next five reused a subset of 26.
Rewrites, repeated judge calls and deliberately injected faults are excluded from the
denominator. The last column counts drafts returned for a code fix whose **first judge
review after that fix** required a further rewrite.

| Development runs | Initial drafts | Sent back by code before review | Sent back again by the judge |
|---|---:|---:|---:|
| With and without the worked example | 2 × 50 | 1 | 0 |
| Quantity calculation, original and two variants | 3 × 26 | 1 | 0 |
| Consolidated instructions and revised supplier question | 2 × 26 | 1 | 1 |
| **Total** | **230** | **3 (1.30%)** | **1 (0.43% of all drafts)** |

In the earlier example run, case 24 lacked a finding reference (C4). In the original
quantity run, case 34 failed the arithmetic check (C5). Both passed after one rewrite.
In case 31 a quantity change cited another item's finding (C4). The revision fixed the
citation but retained a statement that Finance had already authorised the fallback.
The judge flagged it (J5) on its first review. The second rewrite passed. All three
code-first cases therefore cleared the blocking checks.

**Interpretation.** Only three drafts entered this path. One of those three required
another round. These are observations on repeated inputs across changing prompts and
rubrics, not a production failure rate. No parallel run established that the judge
would have caught the approval error on the original draft or that one rewrite would
have fixed both errors. No net cost or time saving is claimed.

**Revisit** if code failures recur, the second round repeatedly delays buyers, or an
independent error survives the available rewrites. Compare the same drafts under both
policies for missed errors, unnecessary objections, elapsed time and total cost before
adding a branch. [Sequence tests](../tests/test_code_checks.py) verify the routing rules.

## 4. Limit rewrites and retain the attempts

Retrying until every check passes could run indefinitely. Under the [defaults](../config.py)
analysis has two rewrites for code failures and two for judge failures. A formatting problem
cannot consume the judge's allowance. The purchase request and email each get up to two
rewrites. These limits are separate from retries for [transient provider errors](../services/retries.py).

For final analysis selection, the [pipeline](../services/agents.py) compares judged attempts
by blocking failures, then warnings, then recency. A single failed check can describe
several errors. The ranking cannot measure their business impact. A remaining blocking
failure leaves the result marked `needs_review`. [Tests](../tests/test_code_checks.py)
cover fallback to an earlier attempt and selection on ties.

## 5. Retrieve history by supplier and item identity

Similar wording can retrieve a relevant-looking notice for the wrong supplier.
[Header matching](history_retrieval.md) keeps the supplier boundary explicit and supplies
whole documents, preserving exceptions and dates. Defaults select up to five recent
documents per scope in a 12-month window. Similar supplier names raise a notice for the
buyer without merging histories.

Missing or incorrect headers, older records and the per-scope limit can leave relevant
evidence out. A buyer should check retrieval notices and correct the source records.
[Retrieval tests](../tests/test_history_retrieval.py) cover look-alike names, time limits
and omitted records.

## 6. Distinguish a reason to rewrite from a warning

Rewriting for every style issue creates another chance to alter a correct figure.
An unsupported change or a missing action for a Critical item blocks the analysis.
A long summary (C8) or an analyst's opinion inside a finding (J8) raises a warning.
A warning stays visible but does not trigger a rewrite by itself.

The distinction is a policy choice. The judge can miss an error or read a concise
statement too broadly. [Severity and feedback tests](../tests/test_code_checks.py)
verify how a verdict is handled. [Judge evaluation](model_selection_for_portfolio.md#analysis-judge-results)
examines whether the model reaches the right verdict.

## 7. Test shorter instructions against the entire workflow

Removing a worked example can reduce copying, but even a short example can disambiguate
a rule. We compared first-pass acceptance, rewrites, unresolved issues and token use
before changing the writer. We also read the supplier questions directly.

| Development comparison on the same 26 suppliers | Existing prompt | Consolidated instructions | One question rule revised |
|---|---:|---:|---:|
| Prompt words | 2,298 | 2,080 | 2,296 |
| First drafts passing | 23 | 20 | 22 |
| Rewrites | 3 | 6 | 5 |
| Drafts with a blocking failure after rewrites | 0 | 0 | 0 |
| Revised quantities matching their expressions | 24/24 | 24/24 | 24/24 |

Consolidation saved 290 input tokens per draft but required more rewrites in this run.
The single-rule variant asked directly about the impact of recurring paperwork errors on
delivery or quantity in all three cases reviewed for that issue. The original asked about
controls without explicitly asking about that impact in those cases. We kept the existing
prompt because neither candidate reduced the overall rewrite burden. Passing the judge
does not guarantee that every useful question was asked.

**Evidence limits.** Cases 24 and 31 above come from this development comparison.
We reused an archived baseline and ran the variants on the same inputs with
`gpt-6.2-sol` and `claude-haiku-5-5`, both at medium effort, under `analysis-v2.2`.
The set included 22 suppliers with earlier quantity changes and four controls.
The variants were informed by earlier results. These are descriptive results from
selected cases, with no independent estimate of production accuracy. The repository
[model defaults](../services/agents.py) and [judge settings](../config.py) are separate.

<a id="j2a"></a>

### When a preventive action is enough

In case 05, Purchasing and the forwarder would check the invoice against the packing
list and have errors corrected before dispatch. A past hold had ended, but the supplier
had yet to explain how it would prevent another one. The original judge rejected the
draft because the buyer had not separately asked about delay. When we replayed the
same draft twice under the same rule, both decisions passed.

We changed the writer and J2a together in `analysis-v2.3`. For each open supplier-wide
risk to this order, a question, proposed change or action can be sufficient. Where the
scope is unclear, the buyer still needs a way to identify affected items. The check
remains blocking. The production J2a instruction went from 119 to 55 words. We used GPT-6.2 Sol drafts
and Claude Haiku 5.5 as judge, both at medium effort.

| Fixed drafts | Prior J2a passes | Revised J2a passes |
|---|---:|---:|
| Five originals | 10/10 | 10/10 |
| Two with the relevant question removed and preventive action retained | 0/4 | 4/4 |
| Three with the response to one risk removed | 0/6 | 0/6 |

The test used five development suppliers and ten drafts. Only J2a changed between the
two full judge prompts. Each draft was judged twice per rule. The counts are decisions
on selected examples, including repeated decisions on the same draft. The action cases
kept concrete pre-dispatch checks and removed only the relevant supplier question.
The omissions kept the source evidence and removed the response to that risk.

In a separate run on eight selected suppliers, six first drafts passed all blocking checks
under each version. The change permits an effective alternative to a prescribed question.
We have no evidence yet of a lower overall rewrite rate. Earlier question-only fault labels
need review before reuse under the [new rubric](eval_rubric.md).

<a id="order-timing"></a>

## 8. Leave commitments to the buyer

The system prepares an analysis, a purchase request and an email draft. The purchase
request and email can still be produced when the analysis needs review. A `ready`
verdict means the applicable blocking checks passed. The workflow does not approve
spending, place an order or send the supplier email.

The buyer must resolve open issues, check that assumptions still hold and obtain approval
before committing. An organisation requiring enforced sign-off would need a separate
approval control. The [sample output](../dev/README.md) and
[delivery tests](../tests/test_pipeline_api.py) show what the buyer receives after a run.

### An overdue order with an outstanding approval

**Decision.** Keep [J6](eval_rubric.md#severity) blocking. Check whether the proposed
sequence could work under the conditions in the record. Leave the choice of an
authorised course of action to the buyer and the relevant approver.

| Question | Responsibility |
|---|---|
| Has the draft assumed approval that is still pending? | J5 checks the premise of a question or action against the record. |
| Does the plan commit before a required decision, wait unnecessarily past a deadline or leave a Critical shortage uncovered? | J6 checks timing and feasibility. A workable alternative is acceptable. |
| Can Finance decide today, and who should be alerted if it cannot? | The buyer checks current availability, escalates if necessary and obtains the required decision before committing. |

**Case 31.** Finance had to sign off the choice between 6,760 cases and 8,840 cases
conditional on buying another product. A draft treated the smaller quantity as already
approved. J5 flagged that assumption. The revision requested a decision that day and
made placement conditional on approval. A request for a decision on a given day
cannot establish when the decision will arrive.

**Case 14.** The order was overdue. The supplier offered 6,500 cases if the buyer
also took 900 cases of another item, with 4,680 as the fallback. Three internal replies
were required before answering the supplier. The draft combined same-day ordering,
a conditional choice and the fallback. On three readings of that same draft, J6
rejected the sequence twice and accepted it once. Whether the fallback could be
committed immediately was open to interpretation.

In a development comparison using Haiku 5.5 medium, a more detailed rubric changed
the shared instructions, J3a and J6 together. Both versions detected 34 of 34 planted
error occurrences across two rounds. On the ten unmodified drafts, the overall
pass/fail decision changed between rounds for one draft under the baseline and six
under the detailed version. These were selected cases, and the comparison cannot
isolate the effect of J6. It gave us little reason to prescribe a single escalation sequence.

**Operational limit.** The buyer reviews the generated drafts before use. The pipeline
does not pause between documents to collect an approval. A buyer who receives a new
decision must reconcile the quantity and conditions in both downstream drafts before
using them. Revisit this boundary before any automated commitment or external send.
That workflow would require a verifiable approval state and an enforced check at the
point of execution.

<a id="purchase-conditions"></a>

## 9. Structure the quantities and keep the terms in context

**A quantity can be right while the terms are still open.** In development case 31,
a UK forecast of 340 cases a week for 26 weeks supported a request for **8,840 cases**
of noodles. The supplier would release that quantity only with **1,100 cases** of tea
on the same order. Purchasing could seek a waiver. Without one, it could seek approval
for the bundle or fall back to **6,760 cases** of noodles. Finance still had to sign off
the choice. The forecast, the supplier's offer and the buyer's authority to commit
answer three different questions.

| What needs to survive the handoff? | How the pipeline represents it |
|---|---|
| Which item, what quantity and how it was calculated | Item code, original and proposed quantities, arithmetic expression and links to findings. Code checks the calculation and assembles the item table. |
| Which terms apply and what remains open | Findings, reasons, questions and actions carry the wording. Their references connect the proposal to the evidence. |
| What the approver needs to decide | The purchase request can cite a related product even when it is outside the requested items. P1a checks conditions and certainty, P1b checks numbers and P1c checks sources. |
| What the supplier needs to answer | The email asks about the proposed quantity and relevant supplier questions. It excludes internal questions and must avoid naming products outside the enquiry or promising an order. |

**Why stop there?** A single conditional flag would not tell the buyer whether a waiver
replaces a linked purchase or which approvals still apply to the fallback. A full set of
condition types would require the analyst to classify combinations that the development
cases do not exhaust. We keep the existing response format and review meaning in context.

An earlier [judge](../services/quality_checks.py#L747) experiment added a list of corrections
to each verdict. The API rejected the output schema for all 12 checks together as too complex.
The [analysis writer](../services/agents.py#L222) parses JSON from response text. The judge
experiment cannot predict an API error for new fields in the writer's response.

In one development request, the justification retained the tea condition and fallback.
The [input test](../tests/test_purchase_request.py) checks that related evidence reaches the
writer. It cannot guarantee that every generated sentence preserves the terms. The buyer
still checks the proposed quantity against the conditions before using the draft.

Reconsider a dedicated field if the same material condition is repeatedly lost, or if
code must act on it. Start with a condition that has a defined source and a testable rule.
For automated commitments, use an authoritative approval record as described in
[decision 8](#order-timing). [Review checks](eval_rubric.md#conditional-quantities) · [한국어](#purchase-conditions-ko)

---

## 한국어

[English](#purchasing-decisions-under-uncertainty) · [검증 기준](eval_rubric.md#lead-time-decisions) · [파이프라인 입출력](pipeline_io_and_checks.md)

공급처에서 출하가 중단됐다는 연락을 받았는데 언제 재개할지는 모른다면 구매 담당자는 오늘 무엇을 결정할 수 있을까? 이 프로젝트에서는 **공급처가 확인한 사실, 분석 모델이 세운 가정, 그 가정에 따른 계산 결과**를 구분한다. 담당자는 세 부분을 각각 검토할 수 있다.

### 1. 이력에 기간이 없으면 근거 있는 추정을 허용한다

모든 지연에 같은 기간을 더하면 포장 적체와 전면 생산 중단을 똑같이 취급하게 된다. 반대로 무조건 기본 18주를 유지하면 발주를 앞당겨야 할 상황을 놓칠 수 있다.

[Sandori 예시](../dev/README.md)처럼 공급처가 전 품목에 4주를 더 요청했다면 적용 기간과 대상을 확인하고 22주를 반영한다. 지연 기간이 미정이면 기존 일정을 유지하면서 필요한 확인과 대응을 제안하거나, 잠정 기간을 적용할 수 있다. [작성 모델](../prompts/analysis.md)은 추정 규모의 근거와 확인할 가정을 밝힌다. Judge는 변경의 방향·크기·적용 범위(J3a~c)를 검토하고, 변경하지 않았더라도 미해결 문제를 다뤘는지(J2) 확인한다. 근거 없는 기간을 붙이거나 공급처가 확정한 것처럼 쓰면 반려 사유가 된다.

<a id="buyer-decision-ko"></a>

#### 납기 연장 통보에 확인 질문으로 대응할 수 있는 이유

**구매 담당자가 보고서를 읽고 위험을 파악해 발주 기한 안에 필요한 판단을 내릴 수 있는가?** 이 질문을 [분석보고서 검증 기준](eval_rubric.md#lead-time-decisions)의 출발점으로 삼았다. 시스템은 의사결정에 필요한 초안을 작성한다. 실제 거래 조건을 확인하고 발주 여부와 시점을 결정하는 주체는 구매 담당자다.

예를 들어 공급처가 신규 주문에 4주를 더 요청했다면 연장 기간은 명확하다. 그래도 이미 생산에 들어간 물량까지 적용되는지는 불분명할 수 있다. 이때 기존 18주를 잠정 유지하면서 해당 물량에도 연장이 적용되는지 묻는 것은 담당자가 취할 수 있는 구체적인 대응이다. 회신을 기다리다 재고가 소진될 우려가 있다면 그 전에 임시 물량을 확보할 방안도 필요하다.

모든 연장 통보에 수치 변경을 강제하면 적용 여부에 관한 추정이 발주요청서까지 확정된 전제로 전달될 수 있다. 그래서 J2a·J2b에서는 각 위험에 실질적으로 대응하는 질문·변경안·조치 중 하나를 인정한다. 이력을 요약하는 데 그치면 위험은 여전히 남는다. 검증을 통과해도 공급처가 기존 입고일을 지킬 수 있는지는 별도로 확인해야 한다.

#### 24번 사례에서 달라진 구매 결정

운송사가 문제가 있는 팔레트의 인수를 거부했다. 공급처에는 규격에 맞는 여분의 상자가 없었고 재포장이 필요했다. 정상화 시점은 미정이었다. 같은 개발용 가상 이력을 받은 한 초안은 상자 교체와 재포장에 2주, 다른 초안은 운송사 수거까지 고려해 4주의 여유를 뒀다. 둘 다 공급처에 확인을 요청했다. 실제 소요 기간은 이력만으로 확정할 수 없었다.

2026년 3월 7일 기준 812402번 품목의 가용재고는 4,620상자, 품절까지 21주다. 영국 판매량은 평시 주당 220상자, 6~8월 전망은 주당 380상자다. 두 초안 모두 정규 입고일부터 남은 성수기 수요만 반영했다.

| 항목 | 2주 추가 가정 | 4주 추가 가정 |
|---|---:|---:|
| 총 조달 기간 | 20주 | 22주 |
| 예상 품절일 | 8월 1일 | 8월 1일 |
| 표시된 최종 발주일 | 3월 14일 | 3월 7일(기한 경과) |
| 정규 입고 예정일 | 8월 1일 | 8월 8일 |
| 위험도와 재고 공백 | High, 0주 | Critical, 1주 |
| 정규 입고 후 남은 성수기 | 31일 | 24일 |
| 기본 26주 수량 | 5,720상자 | 5,720상자 |
| 정규 발주 제안량 | **6,429상자** | **6,269상자** |

22주를 역산한 발주 기한은 2월 28일이다. 이미 지난 날짜여서 기준일인 3월 7일에 바로 발주한다고 계산한다. 그래서 조달 기간은 2주 늘어도 실제로 계획할 수 있는 입고일 차이는 1주다.

두 안 모두 `5,720 + (380 − 220) × 남은 성수기 일수 ÷ 7`을 마지막에 한 번 올림했다. 정규 발주량 차이 160상자는 1주간의 **수요 증가분**이다. 입고 전 재고 공백을 메우려면 그 주의 전체 수요에 대응해야 한다. 22주 안에서는 구매 담당자가 즉시 발주하고 8월 1일까지 임시 물량도 확보해야 한다.

**검증 범위**는 두 가정에서 날짜와 수량이 맞는지, 각 가정에 설명과 확인 절차가 있는지까지다. 두 초안 모두 검사를 통과했다. 작성 지시가 다른 두 실행이므로 문구 하나가 차이를 만들었다고 단정할 수 없다. 실제 입고 기록도 없어 어느 추정이 정확했는지 알 수 없다. 구매 담당자는 대체 상자 확보일과 수거 가능일, 임시 공급 가능 여부를 확인해야 한다.

저장소 루트에서 `python -m pytest -q tests/test_stock_figures.py -k case_24`를 실행하면 [두 가정의 계산 결과](../tests/test_stock_figures.py)를 API 호출 없이 재현할 수 있다. 추정 기간은 테스트 입력으로 고정한다. 모델의 판단과 Judge 판정은 다시 실행하지 않는다.

### 2. 업무 판단과 검산을 분리한다

분석 모델은 한 번의 응답 안에서 후속 조치를 판단할 수 있도록 변경 후 수치와 수량 산식을 함께 작성한다. 모델에 다시 계산을 맡길 경우 같은 오류가 반복될 수 있어 [코드](../services/documents.py)가 위험도·공백·발주일을 재계산하고 C10이 대조한다. C5는 [산식과 최종 올림](../services/quantity_calculation.py)을, J3b는 입력값·적용 기간·추정 근거와 중복 반영 여부를 확인한다.

개발 실험에서 산식과 배율은 그대로 두고 제안 수량 24건을 각각 1상자 늘렸다. 모두 기존 배율 검사의 허용 오차 안에 있었고 새 산식 검사는 24건 전부 반려했다. 계산이 맞아도 기간 선택이 잘못될 수 있다. [테스트](../tests/test_quantity_calculation.py)는 유효한 산식도 Judge가 검토하는지 확인한다.

#### 재판정으로 입고일을 확정하기 어려운 이유

개발용 공급처 14곳에서 만든 42건을 두 회차에 걸쳐 동일한 입력으로 검증했다. 잘못된 입고일 28건 중 첫 회에는 28건, 다음 회에는 27건을 검출했다. 문서 전체로 보면 통과에서 반려로 바뀐 건과 반려에서 통과로 바뀐 건이 각각 두 건이었다. 같은 공급처의 반복 관측이므로 독립 표본 수는 늘지 않는다.

`analysis-v2.4`에서는 각 품목의 `original`과 `proposed`를 함께 제공한다. 단일 품목의 재고 사실에서 계획 발주일과 정규 입고일을 [명확히 읽을 수 있는 경우](../services/arrival_dates.py)에는 C10이 날짜도 검산한다. 규칙 개발에 쓴 날짜 오류 40건은 모두 검출했다. 원본 18건 중 대상 날짜 쌍을 인식한 건은 14건이며 18건 모두 날짜 경보가 없었다. 이 결과는 알려진 표현에 대한 회귀 검사다. J4는 모든 문장을 문맥과 함께 계속 검토한다.

### 3. 코드 검사를 먼저 실행한다

**결정**. 구매 담당자가 검토할 초안을 만드는 현재 업무에서는 [코드 우선 실행](../services/agents.py)을 유지한다. 코드 검사에서 차단 오류가 발생하고 수정 기회가 남으면 먼저 재작성한다. 이 기회를 소진하면 코드 오류가 남은 초안도 Judge가 검토할 수 있다. Judge의 재작성 기회는 따로 보장한다.

두 검사를 매번 함께 실행하면 서로 독립된 오류를 일찍 발견할 수 있다. 반면 잘못된 품절일 하나가 여러 조치에 반영돼 있으면 Judge가 같은 원인에서 비롯된 문제를 여러 번 지적할 수 있다. 일부 오류에만 Judge를 병행하는 방법도 검토했다. 같은 C4라도 다른 품목의 사실 하나를 추가로 인용한 경우와 사실 번호가 중복돼 참조 자체가 불분명한 경우는 검토 가능한 범위가 달라 검사 번호만으로 분기하기 어렵다.

#### 순차 검증에서 실제로 관측한 경로

개발 실험 7회에서 공급처별 첫 초안만 집계했다. 앞의 두 실험은 동일한 50곳, 나머지 다섯 실험은 그중 같은 26곳을 사용했다. 재작성본, Judge 반복 판정, 오류를 의도적으로 넣은 자료는 분모에서 제외했다. 마지막 열은 코드 오류를 수정한 뒤 **Judge가 처음 검토했을 때 추가 재작성이 필요했던 초안 수**다.

| 개발 실험 | 최초 초안 | 코드 우선 반려 | 이후 Judge 반려 |
|---|---:|---:|---:|
| 완성형 예시 포함·삭제 | 50건 × 2 | 1 | 0 |
| 수량 산식 개편 전·중간안·최종안 | 26건 × 3 | 1 | 0 |
| 지시 통합안·공급처 질문 수정안 | 26건 × 2 | 1 | 1 |
| **합계** | **230건** | **3건(1.30%)** | **1건(전체의 0.43%)** |

- 예시 포함 실험의 24번은 수량 변경의 근거 번호 누락(C4), 산식 개편 전 34번은 수량 계산 불일치(C5)를 한 번씩 고친 뒤 통과했다.
- 질문 수정안의 31번은 다른 품목의 사실을 인용했다(C4). 첫 수정본에서도 재무팀 승인 전인 대안을 이미 승인된 것처럼 쓴 문장이 그대로 남았다. Judge가 이때 처음 초안을 읽고 해당 오류(J5)를 발견했다. 두 번째 재작성에서 통과했다.

**해석의 한계**. 코드 우선 반려 3건 중 1건에서 추가 수정이 필요했고, 세 건 모두 최종 차단 검사를 통과했다. 작성 지시와 검증 기준을 바꿔 가며 같은 공급처를 반복 사용했으므로 운영 발생률을 추정할 수 없다. 동시 실행을 직접 비교하지 않았으므로 최초 Judge가 승인 오류를 잡았을지, 한 번에 두 오류를 고쳤을지, 비용이나 시간이 얼마나 줄었을지는 알 수 없다.

**재검토 조건**. 코드 차단이 잦아지거나 두 번째 수정이 구매 업무를 반복적으로 지연시키거나 별개 오류가 최종본까지 남으면, 동일한 초안으로 순차 실행과 병행 실행을 비교한다. 미탐·불필요한 지적·전체 소요 시간·총비용을 확인한 뒤 분기 추가 여부를 결정한다. [회귀 테스트](../tests/test_code_checks.py)는 현재의 실행 순서와 수정 기회를 검증한다.

### 4. 재작성 횟수를 제한하고 시도별 기록을 남긴다

통과할 때까지 반복하면 비용과 대기 시간에 상한을 두기 어렵다. [기본 설정](../config.py)은 분석의 코드 검사와 Judge에 각각 두 번씩 재작성 기회를 둔다. 구매요청서와 이메일은 각각 최대 두 번이다. 일시적 통신 오류의 [재시도](../services/retries.py)는 따로 처리한다.

[분석 최종본 선택](../services/agents.py)은 Judge가 검토한 초안 중 차단 실패 수, 경고 수, 최신 순을 따른다. 한 검사에서 여러 문제를 짚어도 실패는 한 건이다. 이 순위만으로 실제 업무 손실 규모를 알 수는 없다. 차단 오류가 남으면 `needs_review`로 표시한다. [회귀 테스트](../tests/test_code_checks.py)는 이전 초안 선택과 동점 처리도 확인한다.

### 5. 공급처와 품목의 식별 정보로 이력을 찾는다

문장이 비슷해도 다른 공급처의 통지라면 잘못된 근거가 된다. [메타데이터 기반 검색](history_retrieval.md#한국어)은 문서 헤더로 대상을 확인하고, 예외 조건과 날짜를 읽을 수 있게 문서 전체를 전달한다. 기본 조회 기간은 12개월이며 범위별로 최근 5건까지 선택한다. 유사한 공급처명은 담당자에게 알리고 자동으로 합치지 않는다.

헤더 오류나 기간·건수 제한으로 필요한 문서가 빠질 수 있다. 담당자가 조회 안내를 보고 원본을 정리해야 한다. [검색 테스트](../tests/test_history_retrieval.py)는 유사 이름, 기간 경계, 제외 건수 등을 다룬다.

### 6. 재작성이 필요한 오류와 경고를 구분한다

문체 문제까지 항상 재작성하면 맞았던 수치도 바뀔 수 있다. 근거 없는 변경이나 Critical 품목의 대응 누락은 차단한다. 요약 분량 초과(C8)와 사실 항목에 섞인 분석자의 의견(J8)은 경고로 남긴다. 경고만 있으면 재작성하지 않는다.

[검증 처리 테스트](../tests/test_code_checks.py)는 판정 이후의 동작을 확인한다. Judge가 오류를 놓치거나 표현을 과도하게 해석할 위험은 [별도 선정 평가](model_selection_for_portfolio.md#analysis-judge-results)에서 다뤘다.

### 7. 지시문은 전체 재작성 부담까지 보고 선택한다

완성형 예시는 표현을 고정시킬 수 있고, 짧은 예시는 모호함을 줄일 수도 있다. 같은 공급처 26곳에서 작성 지시 통합과 질문 한 문장 수정의 효과를 비교했다.

| 지표 | 기존안 | 지시 통합 | 질문 한 문장 수정 |
|---|---:|---:|---:|
| 지시문 단어 수 | 2,298 | 2,080 | 2,296 |
| 최초 통과 | 23건 | 20건 | 22건 |
| 재작성 | 3회 | 6회 | 5회 |
| 최종 차단 실패 잔존 | 0건 | 0건 | 0건 |
| 변경 수량 검산 일치 | 24/24 | 24/24 | 24/24 |

통합안의 초안 입력은 건당 290토큰 줄었지만 재작성은 늘었다. 질문 수정안은 반복된 서류 문제가 있던 세 곳 모두에서 납기·수량에 미치는 영향까지 직접 물었다. 기존안은 세 곳에서 점검 절차 위주로 물었다. 부분 개선이 전체 재작성 부담 감소로 이어지지 않아 기존안을 유지했다. Judge가 통과시킨 질문도 업무 목적을 충족하는지 별도로 읽어야 한다.

**해석 범위**. 위 24·31번은 이 개발 실험에서 나왔다. 수량 변경 이력이 있는 공급처 22곳과 대조용 4곳에서 기존 기록과 신규 실행을 비교했다. `analysis-v2.2` 기준으로 `gpt-6.2-sol`과 `claude-haiku-5-5`를 모두 medium으로 사용했다. 후보 설계 시 앞선 결과를 참고했으므로 독립 평가나 운영 정확도 추정에 사용할 수 없다. [저장소의 작성 모델](../services/agents.py)과 [Judge 기본 설정](../config.py)은 별도로 관리한다.

<a id="j2a-ko"></a>

#### 질문이 없어도 실질적인 대응이 있는 경우

05번의 과거 통관 보류는 해제됐지만 공급처의 재발 방지 대책은 아직 확인되지 않았다. 작성본은 구매팀과 포워더가 출하 전 송장과 포장 명세를 대조하고 오류를 바로잡도록 했다. 최초 판정은 납기 영향에 대한 질문이 빠졌다는 이유로 반려했다. 같은 초안을 같은 기준으로 두 번 더 판정했을 때는 모두 통과했다.

`analysis-v2.3`부터 작성과 J2a 모두 이번 발주에 영향을 줄 수 있는 미해결 문제마다 질문·변경안·조치 중 하나로 대응할 수 있도록 했다. 영향받는 품목이 불분명하면 범위를 확인할 절차가 필요하다. 대응이 없는 경우는 여전히 재작성 대상이다. 운영용 J2a는 119단어에서 55단어로 줄었다. 작성은 GPT-6.2 Sol, 검증은 Claude Haiku 5.5를 사용했고 두 모델 모두 medium으로 설정했다.

| 고정 초안 유형 | 기존 J2a 통과 | 개정 J2a 통과 |
|---|---:|---:|
| 원본 5개 | 10/10 | 10/10 |
| 해당 질문만 삭제하고 예방 조치 유지 2개 | 0/4 | 4/4 |
| 해당 위험에 대한 대응 제거 3개 | 0/6 | 0/6 |

개발용 공급처 5곳의 초안 10개를 고정하고 전체 검증 프롬프트 중 J2a 문구만 바꿨다. 각 초안을 기준별로 두 번씩 판정했으므로 표의 분모는 반복을 포함한 판정 횟수다. 05·24번에서 출하 전 검증 조치를 남기고 해당 질문만 삭제한 경우와, 이력과 사실은 남기되 대응을 지운 경우를 구분했다.

별도로 선별한 8곳에서 작성부터 확인했을 때 전체 필수 기준을 처음에 통과한 초안은 변경 전후 모두 6건이었다. 구체적인 예방 조치를 적절한 대응으로 인정할 수 있게 됐다. 전체 재작성 감소 효과는 확인되지 않았다. 종전 평가에서 질문 누락만으로 결함을 설정한 문항은 [개정 기준](eval_rubric.md)으로 재사용하기 전에 정답을 다시 검토해야 한다.

<a id="order-timing-ko"></a>

### 8. 발주와 대외 발송은 사람이 결정한다

분석에 검토할 부분이 남아도 구매요청서와 이메일 초안이 생성될 수 있다. `ready`는 적용된 차단 검사를 모두 통과했다는 뜻이다. 이 시스템은 지출을 승인하거나 발주를 실행하거나 공급처에 이메일을 발송하지 않는다.

구매 담당자가 가정과 미해결 사항을 확인하고 필요한 결재를 거쳐야 한다. 시스템 차원에서 승인 없이는 진행할 수 없게 하려면 별도 결재 통제가 필요하다. [출력 예시](../dev/README.md)와 [결과 전달 테스트](../tests/test_pipeline_api.py)에서 담당자가 받는 문서를 확인할 수 있다.

#### 발주 기한이 지났는데 승인이 남아 있다면

**설계 결정**. [J6 실행 가능성 검사](eval_rubric.md#severity)는 재작성 대상인 필수 검사로 유지한다. 기록에 명시된 조건과 발주 기한을 함께 지킬 수 있는지 검토한다. 구매 담당자는 보고서를 받은 시점의 상황을 확인하고 필요한 상급 보고와 결재를 거쳐 실행안을 정한다.

| 확인할 문제 | 담당과 판단 기준 |
|---|---|
| 아직 승인되지 않은 수량을 이미 승인받았다고 전제했는가? | J5가 질문과 조치의 전제를 이력과 대조한다. |
| 필수 승인 전에 발주를 확정하거나, 병행 가능한 회신을 기다리느라 발주를 늦추거나, 긴급 품목의 재고 공백을 방치하는가? | J6가 조치 순서와 실행 가능성을 검토한다. 공백에 대응할 수 있는 합리적인 대안을 허용한다. |
| 재무팀이 오늘 결정할 수 있는가? 어렵다면 누구에게 긴급 보고하고 어떤 대안을 택할 것인가? | 구매 담당자가 현재 상황과 권한을 확인한다. 필요하면 상급자에게 보고하고, 필수 결재를 받은 뒤 발주를 확정한다. |

**31번 사례**. 기본 6,760상자와 다른 품목의 연계 구매를 조건으로 한 8,840상자 중 어느 쪽을 택하든 재무 승인이 필요했다. 한 초안은 기본 수량을 이미 승인받은 것으로 전제해 J5에서 반려됐다. 수정본은 당일 재무팀에 결정을 요청하고 승인 후 발주하도록 했다. 당일 결정을 요청할 수 있어도 실제 회신 시각까지 보장할 수는 없다.

**14번 사례**. 이미 발주 기한이 지난 품목이었다. 공급처는 다른 품목을 900상자 함께 사면 6,500상자를 공급하고, 그렇지 않으면 기본 4,680상자를 배정하는 조건을 제시했다. 공급처에 회신하기 전 세 부서의 확인이 필요했다. 초안에 당일 발주와 조건부 증량, 기본량 대안이 함께 적혀 있었다. 같은 초안을 세 번 평가하자 J6는 두 번 반려하고 한 번 통과시켰다. 기본량까지 당장 확정할 수 있는지를 두고 해석이 갈렸다.

Haiku 5.5 medium으로 공통 지시와 J3a·J6를 함께 상세화한 개발 실험에서 두 기준 모두 두 회차에 걸쳐 심어 둔 오류를 34회 중 34회 검출했다. 반면 원본 10건 중 문서 전체의 통과 여부가 회차에 따라 바뀐 건은 기존안 1건, 상세안 6건이었다. 선별한 자료이며 J6만의 효과를 분리할 수 없다. 이 결과로는 상급 보고와 승인 절차를 한 가지 순서로 더 세세하게 지정할 근거가 부족했다.

**운영 한계**. 구매 담당자는 생성된 초안을 사용하기 전에 검토한다. 파이프라인은 문서 생성 중간에 멈춰 결재를 받지 않는다. 보고서 수령 후 결정이 달라지면 담당자는 발주요청서와 공급처 이메일의 수량·조건이 최신 결정과 일치하는지 각각 확인해야 한다. 향후 발주 실행이나 외부 발송까지 자동화하려면 실제 승인 상태를 조회하고 실행 직전에 필수 조건 충족 여부를 강제하는 통제가 필요하다.

<a id="purchase-conditions-ko"></a>

### 9. 수량은 필드로 관리하고 거래 조건은 근거와 함께 서술한다

**필요 수량이 맞아도 공급 조건과 승인은 미결일 수 있다.** 개발 사례 31번에서 영국 판매 전망은 주당 340상자였다. 라면 26주분은 **8,840상자**였다. 공급처는 같은 주문에 감잎차 **1,100상자**를 포함해야 이 수량을 공급하겠다고 했다. 구매팀은 연계 구매 조건의 면제를 요청할 수 있었다. 면제가 어렵다면 묶음 구매 승인을 추진하거나 기본 **6,760상자**를 선택할 수 있었다. 어느 쪽을 선택하든 재무팀의 승인이 필요했다.

| 전달할 정보 | 구현과 검증 |
|---|---|
| 어떤 품목을 얼마나, 어떤 계산으로 제안했는가 | 품목 코드, 기존·제안 수량, 산식, 근거 사실 번호를 필드로 관리한다. 코드가 산식을 검산하고 품목표를 조립한다. |
| 어떤 조건이 적용되며 무엇이 미결인가 | 발견 사실, 변경 사유, 질문과 조치에 조건을 서술한다. 근거 참조를 따라 제안의 출처를 확인할 수 있다. |
| 결재권자가 무엇을 결정해야 하는가 | 발주 대상 밖의 품목도 연계 구매의 근거로 설명할 수 있다. P1a는 조건과 확정 여부, P1b는 수치, P1c는 출처를 검사한다. |
| 공급처에 무엇을 확인할 것인가 | 이메일에는 제안 수량과 공급처용 질문을 전달한다. 내부 질문은 제외하며 대상 외 품목을 언급하거나 발주를 약속하지 않도록 검사한다. |

**조건을 별도 필드로 세분하지 않은 이유**. 조건부 여부만 표시하면 연계 구매를 면제받을 수 있는지, 기본량을 선택해도 어떤 승인이 필요한지 알기 어렵다. 반대로 조건의 종류와 조합을 모두 정하면 개발 사례에서 보지 못한 거래 조건까지 정해진 분류에 맞춰야 한다. 현재 응답 형식을 유지하고, 조건의 의미는 문맥과 함께 검토한다.

앞서 [Judge](../services/quality_checks.py#L747)의 판정마다 수정 지시 목록을 추가한 실험에서 검사 12개를 한 번에 요청하자 API가 출력 스키마의 복잡도 제한으로 요청을 거부했다. [분석 작성 모델](../services/agents.py#L222)은 응답 텍스트에서 JSON을 읽는다. 이 실험으로 분석 응답에 조건 필드를 추가하면 같은 오류가 발생한다고 단정할 수 없다.

개발용 발주요청서 한 건에서 연계 구매 조건과 대안 수량이 사유란에 보존된 것을 확인했다. [입력 전달 테스트](../tests/test_purchase_request.py)는 관련 근거가 작성 모델에 전달되는지 확인한다. 최종 문장에서 조건이 늘 보존된다는 보장은 없다. 담당자는 사용 전에 표의 제안 수량과 본문의 조건을 대조해야 한다.

**재검토 시점**. 같은 중요 조건이 반복해서 빠지거나 코드가 그 조건에 따라 동작해야 할 때 전용 필드를 검토한다. 출처가 명확하고 검증 규칙을 정할 수 있는 조건부터 시작한다. 실제 발주를 자동화한다면 [8번 결정](#order-timing-ko)에서 설명한 대로 승인 권한이 있는 시스템의 기록을 확인해야 한다. [문서별 입력과 검증](pipeline_io_and_checks.md#conditional-quantities-ko) · [English](#purchase-conditions)
