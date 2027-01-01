# Fine-tuning Gemma 4 12B for purchasing analysis

[한국어](#한국어) · [Serving benchmark](serving_gemma4_vllm.md) · [Selected models](model_selection.md)

Can a self-hosted writer use supplier records to adjust an order deadline and ask for early
delivery when stock may run out? I tested Gemma on both tasks. It asked about early supply
more often after fine-tuning, but errors in dates and disclosure of internal information
kept it from replacing the API writer.

## Base model selection

I scored the first analysis from each model on the same 25 synthetic cases. A report had
to pass every required check. The API reference also provided the training targets.

| Model | Reports passing all required checks |
|---|---:|
| GPT-6.1 Sol (API reference for this experiment) | 24/25 |
| **Gemma 4 12B** | **14/25** |
| Qwen3.5-9B | 8/25 |
| Gemma 4 E4B | 3/25 |
| Ministral 3 14B | 0/25 |
| Ministral 3 8B | 0/25 |

Gemma 4 12B had the highest pass rate among the open-weight models. It rarely adjusted
lead times after identifying a delay. I targeted the connection between the evidence,
the revised schedule and the action needed to prevent a stockout.

## Training data

- **Coverage.** I built nine synthetic scenarios for each of 13 situations, including
  supplier-wide delays, product quality issues, ambiguous market scope, absent history
  and missing stock values. The evaluation cases used different suppliers and products.
- **Filtering.** Of 117 scenarios, 116 returned a usable teacher response. Code and a
  Claude Haiku 5.5 judge at high effort checked each first draft. The 98 responses that
  passed every required check supplied 85 training examples and 13 validation examples.
- **Separation.** The 25 cases used for the base model comparison stayed outside training
  and checkpoint selection. They measure performance on the same benchmark before and
  after tuning. The [independent pipeline evaluation](model_selection.md#independent-check)
  uses a separate supplier set.

Each training example was one chat exchange. The target contained the structured report,
without the teacher's private reasoning, judge feedback or scores.

| Message | Content |
|---|---|
| System | Analysis instructions used for the experiment |
| User | Supplier, snapshot date, computed stock figures and numbered source documents |
| Assistant | Findings linked to sources, proposed changes and revised figures, questions, actions and summary |

I used Gemma's chat template with thinking disabled in both training and serving.
A typical example contained about 4,800 input tokens and 2,000 answer tokens.
Only assistant tokens contributed to the training loss.

## QLoRA configuration and results

I trained the 4-bit base model on a single RTX 5090 with rank-16 LoRA adapters on attention
and MLP layers. Each run used three epochs and a learning rate of 2 × 10⁻⁴. I used two seeds
per nested training set and selected each checkpoint by minimum validation loss.

| Training examples | Mean validation loss | Reports passing out of 25, seeds 1 and 2 | Mean pass rate |
|---|---:|---:|---:|
| Untuned | — | 14 (baseline) | 56% |
| 25 | 0.452 | 5 and 6 | 22% |
| 50 | 0.396 | 10 and 8 | 36% |
| 85 | 0.328 | 3 and 6 | 18% |

Increasing the training set from 50 to 85 reduced validation loss while the mean report
pass rate fell from 36% to 18%. Loss averages prediction error across tokens. A single
wrong date can have little effect on that average and still invalidate a purchase plan.

## What changed in the reports

**Order timing.** In one case Gemma extended the lead time from 18 to 24 weeks to allow for
a strike. It advanced the order deadline by only three weeks. Keeping the same arrival date
required ordering six weeks earlier.

**Early supply.** Across 18 cases at risk of running out, the untuned model made two early
or split delivery enquiries. The two runs trained on 85 examples produced 19 and 21.
Of these 40 questions, 35 disclosed the expected length of the buyer's stock gap.
In the 85 training reports, wording about bridging a gap appeared in 53 of 256 internal
actions and none of the 136 supplier questions.

The experiment checked supplier questions inside the analysis report for disclosures.
In the [deployed review design](eval_rubric.md), the internal analysis may explain why
a question matters. E1 checks what would actually appear in the supplier email.
No email was sent in this experiment.

The repeated deadline errors and disclosure risk led me to retain an API writer.

---

# 한국어

## 구매 분석 모델 파인튜닝

공급 지연을 반영해 발주 일정을 조정하고, 품절이 예상될 때 공급업체에 조기 납품을 문의하도록
Gemma 4 12B를 학습했습니다. 학습 후 납품 문의는 늘었지만 발주 기한 계산 오류와 내부 정보 노출
문제가 남아 분석에는 API 모델을 유지했습니다.

### 대상 모델 선정

같은 사례 25건의 최초 분석보고서를 평가했습니다. 실험의 비교 기준이자 학습용 답변을 작성한
GPT-6.1 Sol은 24건에서 필수 검사를 모두 통과했습니다. 오픈웨이트 모델 중에는 Gemma 4 12B가
14건으로 가장 많았고 Qwen3.5-9B 8건, Gemma 4 E4B 3건, Ministral 3 14B와 8B 각 0건이었습니다.
Gemma 4 12B는 공급 지연을 발견해도 조달 기간을 조정하는 경우가 드물었습니다.

### 학습 데이터와 실험 조건

공급업체 전체의 납기 지연, 품질 문제, 수요 변화의 적용 지역이 불명확한 경우 등 13개 유형별로
합성 사례를 9건씩 만들었습니다. 117건 중 답변을 확보한 116건에 코드 검사와 Claude Haiku 5.5의
검증을 적용했습니다. 첫 답변에서 필수 검사를 통과한 98건을 학습용 85건과 검증용 13건으로 나눴습니다.
모델 비교에 사용한 25건은 학습과 체크포인트 선택에서 제외했습니다.

학습 사례 한 건은 분석 지시, 품목별 재고와 번호를 붙인 이력 문서, 근거와 발주 제안을 담은 분석
응답으로 구성했습니다. 판정 결과와 피드백은 제외하고 응답 토큰에만 손실을 계산했습니다.

RTX 5090 한 장에서 4비트 기반 모델의 어텐션과 MLP에 LoRA 어댑터를 적용했습니다.
랭크 16, 학습률 2 × 10⁻⁴, 3에포크로 학습하고 검증 손실이 가장 낮은 체크포인트를 선택했습니다.
학습 데이터 규모별로 시드를 바꿔 두 번씩 평가했습니다.

| 학습 데이터 | 평균 검증 손실 | 필수 검사 통과 건수 (각 25건) | 평균 필수 검사 통과율 |
|---|---:|---:|---:|
| 학습 전 | — | 14건 | 56% |
| 25건 | 0.452 | 5건, 6건 | 22% |
| 50건 | 0.396 | 10건, 8건 | 36% |
| 85건 | 0.328 | 3건, 6건 | 18% |

학습 데이터를 50건에서 85건으로 늘리자 검증 손실은 낮아졌지만 평균 필수 검사 통과율은
36%에서 18%로 떨어졌습니다. 발주일 하나를 잘못 써도 전체 토큰에 걸쳐 평균을 낸 검증 손실에는
영향이 작을 수 있습니다. 구매 업무에서는 그 날짜 하나로 발주 기한을 놓칠 수 있습니다.

### 학습 후 달라진 판단과 남은 오류

- **발주 일정** — 공장 파업을 반영해 조달 기간을 18주에서 24주로 늘렸지만 발주 기한은 3주만
  앞당겼습니다. 입고일을 지키려면 6주 앞당겨야 했습니다.
- **조기 납품 문의** — 품절이 예상된 18건에서 공급업체에 조기·분할 납품을 문의한 횟수가 학습 전 2회에서
  85건 학습 후 각각 19회와 21회로 늘었습니다. 다만 질문 40개 중 35개에 재고가 몇 주간 부족할지까지
  적었습니다. 학습용 보고서 85건에서는 재고 공백을 메운다는 표현이 내부 조치 256개 중 53개에 있었고,
  공급업체 질문 136개에는 없었습니다.

이 실험에서는 분석보고서의 공급업체 질문에 내부 사정이 포함됐는지 검사했습니다.
[현행 검증 기준](eval_rubric.md)은 내부 보고서에서 질문의 배경을 설명할 수 있도록 하고,
공급업체용 이메일에 내부 정보가 드러나는지 E1에서 검사합니다. 실험 중 이메일을 발송한 사례는 없습니다.
