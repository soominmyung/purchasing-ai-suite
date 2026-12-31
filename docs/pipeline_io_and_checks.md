# 구매 파이프라인의 입출력과 품질 검사

이 시스템은 공급처별 재고와 이력을 분석한 뒤 구매 분석보고서, 발주요청서, 공급처 이메일 초안을 구성합니다. 분석 모델이 내놓는 결과는 품목 코드와 근거 번호가 별도로 담긴 JSON입니다. 코드와 검사 모델이 이 결과를 검사한 뒤, 코드가 표와 문장을 조립해 Word 파일을 만듭니다.

아래의 입력·응답 예시는 합성 데이터로 실행한 Sandori Foods 사례를 사용합니다. 길이를 줄이기 위해 JSON 예시에는 확인할 필드와 일부 항목만 발췌했습니다. 코드가 만드는 입력은 사례 CSV와 이력, 실행 기록에 저장된 분석 결과로 재구성했습니다. [사례 입력](../dev/cases/sandori_foods.json) · [실행 기록](../dev/runs/2026-12-31_113647_sandori-current/record.json)

[설계 의사결정과 한계](design_decisions.md#한국어)에서는 기간이 명확하지 않은 지연에 대해 복수의 추정을 허용하는 이유와 검증 범위를 설명합니다. [24번 사례](design_decisions.md#24번-사례에서-달라진-구매-결정)에서 조달 기간 가정에 따라 발주일·재고 공백·정규 발주량이 달라지는 과정을 비교할 수 있습니다.

이 사례는 4월 5일 재고 스냅샷(`snapshot_date`)을 4월 6일(`planning_date`)에 검토합니다. 품절 예정일은 그대로 두고 실행일 기준으로 남은 일수(`days_to_stockout`)를 계산합니다. 10주분의 재고가 있던 만두는 69일이 남아, 기본 조달 기간 18주에도 8.1주의 공백이 생깁니다. [날짜별 계산 기준](stock_figures.md#한국어)

## CSV에서 Word까지

```text
재고 CSV
  → 코드가 유효한 행을 공급처별로 묶고 재고 수치·날짜를 계산
  → 조회한 이력 원문과 함께 분석 모델에 JSON으로 전달
  → 분석 응답 JSON을 코드와 분석 Judge가 검사
  → 코드가 분석보고서를 조립
  → 발주 대상이 있으면 발주요청서와 이메일을 병렬로 작성·검사
  → Word 초안과 검토 메모를 구성
```

CSV에서 `ItemCode`는 품목의 식별자, `ItemName`은 품목명, `SupplierName`은 공급처명입니다. `SnapshotDate`와 `AvailableStock`, `WksToOOS`를 바탕으로 기본 조달 기간 18주 기준의 위험도, 재고 공백, 권장 수량, 최종 발주일과 요청 납기를 계산합니다. 분석 입력에는 이 전처리를 마친 **한 공급처의 품목 목록**이 들어갑니다. 코드가 이 공급처와 품목들의 이력을 조회하고, 선택한 문서 원문을 같은 JSON에 담습니다. [CSV 전처리](../utils/csv_utils.py#L143) · [품목 묶음과 수치 계산](../services/item_grouping.py#L396) · [분석 입력 조립](../services/agents.py#L446)

분석 후 조달 기간을 반영한 위험도가 Critical, High 또는 Medium인 품목이 발주 대상입니다. 대상이 있으면 두 작성 모델은 각각 선택된 분석 결과와 코드가 준비한 데이터를 사용합니다. Word 분석보고서의 품목표, 발주요청서의 품목표·출처·결재란, 이메일의 인사·목적·품목 목록·맺음말·서명은 코드가 조립합니다. [발주 대상 선택](../services/documents.py#L86) · [문서 생성 그래프](../services/agents.py#L890)

## 각 모델 호출의 입력과 응답

`system` 메시지는 모델의 역할과 작성·검사 지시를 담습니다. `user` 메시지는 처리할 데이터입니다. 작성 모델에는 프롬프트로 JSON을 요구하고 코드가 응답 텍스트에서 JSON을 읽습니다. 분석·발주요청서의 Haiku Judge는 검사 ID별 JSON 스키마를 적용합니다. 이메일의 Luna Judge는 JSON 객체 모드로 답하고 코드는 각 ID의 판정을 읽습니다. [Luna Judge 호출](../services/quality_checks.py#L735) [작성 호출](../services/agents.py#L233) · [Haiku Judge 호출](../services/quality_checks.py#L749)

| 호출 | 어떤 형태로 무엇을 보냄 | 어떤 형태로 받고 어떻게 사용함 |
|---|---|---|
| 구매 분석 | `system`에 분석 프롬프트, `user`에 `snapshot_date`·`planning_date`·`supplier`·`items`·`history`를 담은 JSON 1개 | 분석 JSON을 파싱해 품목 코드, 근거 번호, 변경 제안, 질문, 조치, 요약을 읽고 검사를 실행 |
| 분석 재작성 | 기존 분석 `system` 지시와 원래 `user` 입력 JSON, `assistant` 메시지로 직전 분석 JSON, 새 `user` 메시지로 실패 항목과 사유 | 같은 구조의 전체 분석 JSON을 다시 받음. 파싱할 수 없는 재작성 응답의 경우 직전 분석을 유지 |
| 분석 Judge | `system`에 공통 판정 지시, `user`에 `INPUTS`·`AI OUTPUT`·`CHECKS`로 구획한 텍스트 | 적용 검사 ID별 근거·참/거짓·실패 메모를 담은 JSON을 읽어 코드 검사 결과와 합침 |
| 발주요청서 작성 | `system`에 발주요청서 프롬프트, `user`에 공급처, 주문 품목과 수치, 인용 가능한 확인 사실, 변경·조치를 담은 JSON | `purpose`와 `justification`을 담은 JSON을 파싱해 Word의 Purpose와 Justification 항목에 사용 |
| 발주요청서 재작성 | 작성 때와 같은 `system` 지시와 `user` 입력 JSON, `assistant` 메시지로 직전 응답 JSON, 새 `user` 메시지로 실패 항목과 사유 | 같은 구조의 전체 JSON을 다시 받아 문서에 넣고 검사를 다시 실행. 파싱할 수 없는 응답이면 직전 응답을 유지 |
| 발주요청서 Judge | 공통 판정 지시와 `INPUT GIVEN TO THE WRITER`·`HOW TO READ THE INPUT`·`TEXT WRITTEN`·`CHECKS`로 구획한 텍스트 | P1a–c 판정 JSON을 받아 P2·P3 코드 결과와 합침. 차단 항목의 실패 메모는 재작성 사유로 사용 |
| 이메일 작성 | `system`에 이메일 프롬프트, `user`에 재고 기준일, 공급처, 주문 품목·수량·납기와 확인할 사항 등을 담은 JSON | `requests` 문단을 담은 JSON의 응답 텍스트를 보관하고, 검사와 문서 조립 시 `requests`를 읽음 |
| 이메일 재작성 | 이메일 프롬프트에 내부 정보 보호 지시를 추가. `user`에 작성 때와 같은 JSON 뒤에 차단 항목 실패 사유와 재작성 요청을 붙인 한 메시지 | 새 `requests` JSON을 받아 이메일 검사를 다시 실행 |
| 이메일 Judge | 코드가 먼저 구매사 내부 용어, 주문 외 품목명·코드, 입력에 없는 숫자를 검사. 날짜와 품목의 연결은 E2에서 확인. 여기서 통과하면 공통 판정 지시와 `INPUT GIVEN TO THE WRITER`·`REQUESTS WRITTEN`·`CHECKS`로 구획한 텍스트를 보냄 | E1–E7 판정 JSON을 한 번에 받음. 차단 항목(E5를 제외한 여섯 항목)의 실패 메모는 재작성 사유로, 검토 항목 E5의 실패는 최종 문의 문단의 검토 메모에 사용 |

작성·재작성 호출에서는 입력을 조립하는 코드, 프롬프트에 명시된 요구, 응답을 처리하는 코드가 각각 관여합니다. 다음 절에서 이 세 위치를 실제 필드 이름으로 연결합니다. [분석 재작성](../services/agents.py#L474) · [이메일 작성·검사](../services/agents.py#L688) · [판정 프롬프트](../services/quality_checks.py#L673)

### 구매 분석의 입력

원본 재고 CSV의 Sandori Pork Dumpling 1kg 행은 다음과 같습니다. [입력 CSV](../dev/cases/sandori_foods.json#L4)

```csv
ItemCode,ItemName,SupplierName,AvailableStock,WksToOOS
610001,Sandori Pork Dumpling 1kg,Sandori Foods,500,10
```

코드는 행을 공급처별로 묶고 품목별 재고 지표를 계산합니다. 분석 모델에게 보내는 `items`에는 품목 코드·품목명, 가용 재고, 소진까지 남은 주수, 기본 위험도·재고 공백, 권장 수량, 권장 발주·납기와 시급도 문구가 들어갑니다. `history`에는 문서 번호, 문서가 적용되는 공급처와 품목명·코드, 작성일, 원문이 들어갑니다. 모델은 문서 번호를 인용하고 코드는 그 번호를 원본 출처에 연결합니다. [분석 프롬프트의 INPUT](../prompts/analysis.md#L20) · [이력 필드 구성](../services/agents.py#L161)

```json
{
  "snapshot_date": "2025-04-05",
  "planning_date": "2025-04-06",
  "supplier": "Sandori Foods",
  "items": [
    {
      "item_code": "610001",
      "item_name": "Sandori Pork Dumpling 1kg",
      "risk_level": "Critical",
      "available_stock": 500,
      "wks_to_oos": 10,
      "expected_stockout_weeks": 8.1,
      "suggested_quantity": 1300,
      "days_to_stockout": 69,
      "recommended_latest_po_date": "2025-04-06",
      "recommended_latest_delivery_date": "2025-06-14",
      "recommended_latest_po_timing": "overdue",
      "recommended_latest_delivery_timing": "within 10 weeks"
    }
  ],
  "history": [
    {
      "id": 1,
      "supplier": "Sandori Foods",
      "items": [],
      "item_codes": [],
      "date": "2025-03-12",
      "text": "Sandori Foods announced that from 1 April 2025 lead times for all products are four weeks longer while a main packaging line is refitted; the supplier expects this to last until the end of 2025."
    }
  ]
}
```

문서 1의 `items`·`item_codes`가 빈 배열이고 `supplier`가 Sandori Foods이므로 그 문서는 공급처 전체에 적용됩니다. 이처럼 **문서의 적용 대상**이 원문과 함께 입력으로 들어갑니다. [이력 적용 범위 지시](../prompts/analysis.md#L82)

### 이력 조회 범위와 문서 번호

한 공급처를 분석할 때, 코드는 문서 헤더의 `Supplier:`가 현재 공급처와 일치하는 문서만 후보로 조회합니다(`Supplier:` 헤더가 없는 문서는 저장 시 거부하며, 다른 공급처 문서는 조회 대상에 포함되지 않습니다). 날짜 범위는 시작일 초과부터 재고 기준일 이하까지입니다. 시작일은 기본 12개월 전으로, 일자는 재고 기준일의 일자를 최대 28일로 제한해 계산합니다. 날짜 필터와 정렬에는 문서 날짜를 쓰고, 날짜를 읽을 수 없는 문서는 저장일을 씁니다. 이때 모델 입력의 문서 `date`는 빈 문자열로 남습니다. [조회 날짜와 범위 계산](../services/vector_store.py#L363) · [조회 기본값](../config.py#L45) · [모델 입력의 문서 필드](../services/agents.py#L161)

공급처명이 다르게 적힌 문서는 조회되지 않습니다. 예를 들어 재고 CSV의 공급처가 Sandori Foods인데 문서 헤더가 `Supplier: Sandori Foods Ltd`이면 다른 공급처로 봅니다. 다른 공급처의 이력이 분석에 섞이지 않도록, 대소문자·공백·구두점만 무시하고 나머지는 완전히 같은 이름만 인정하기 때문입니다. 대신 조회 기간 안에 비슷한 이름으로 저장된 문서가 있으면, 몇 건이 어떤 이름으로 저장되어 있는지를 분석보고서 첫머리의 Data Issues Requiring Attention에 적어 담당자가 헤더를 고칠 수 있게 합니다. 찾은 문서가 있든 없든 확인하므로, 최근 문서 5건 중 3건만 이름이 다르게 적힌 경우도 드러납니다. 비슷한 이름은 회사 형태를 나타내는 말(Ltd, Co., 주식회사 등)과 and/&, 악센트를 빼면 같은 이름, 한쪽이 다른 쪽에 포함되는 이름, 한두 글자만 다른 이름입니다. 이 안내는 보고서에만 들어가고 모델에 보내는 입력에는 들어가지 않습니다. [비슷한 이름 판단](../services/vector_store.py#L285) · [비슷한 이름의 문서 집계](../services/vector_store.py#L317) · [보고서 안내 문장](../services/agents.py#L143)

공유폴더의 문서는 매일 밤 11시, 재고 스냅샷을 찍는 시각에 저장소와 동기화합니다. 낮에 넣은 문서는 그날 밤 실행부터 조회됩니다. 실행할 때마다 파일별 결과(추가·교체·삭제, 실패와 사유, PDF가 아니어서 읽지 않은 파일, 저장된 문서에 남아 있는 경고)를 연도별 CSV에 한 행씩 남깁니다. 문서가 저장소에 들어오는 과정과 조회되지 않는 경우 전체는 [이력 조회 문서](history_retrieval.md#한국어)에 정리했습니다.

| 조회 범위 | 5건을 적용하는 단위 | 예시 |
|---|---|---|
| 현재 공급처 일반 | 공급처당 한 번 | Sandori Foods 전체에 관한 이력과, Sandori Foods의 품목 중 이번 분석 목록에 없는 품목 이력 |
| 현재 공급처의 특정 품목 | 분석 대상 품목마다 한 번 | Sandori Foods가 공급한 Sandori Pork Dumpling 1kg 이력 최대 5건, Sandori Foods가 공급한 Sandori Gochujang 1kg 이력 최대 5건 |

따라서 품목이 하나인 공급처에는 최대 `5 + 5 = 10건`을 보낼 수 있습니다. 분석 대상이 두 품목이면 최대 15건이며, 일반식은 `5 × (1 + 분석 품목 수)`입니다. 각 범위에서 날짜가 최신인 5건을 먼저 고른 뒤, 여러 범위에 잡힌 같은 문서는 한 번만 남깁니다. 범위에 들어온 문서 수나 중복 여부에 따라 실제 전달 건수는 달라집니다. [범위별 선택과 중복 제거](../services/vector_store.py#L401)

선택을 마치면 **합친 문서 전체를 날짜 최신순으로 정렬**합니다. 날짜가 같은 문서들은 합친 목록의 상대 순서를 유지합니다. 그 목록을 분석 모델에 보낼 단일 JSON의 `history` 배열에 넣고, 앞에서부터 `id: 1`, `id: 2`처럼 번호를 붙입니다. 예를 들어 3월 20일 공급처 전체 이력과 3월 12일 해당 공급처의 특정 품목 이력이 선택되면 날짜순으로 각각 1·2번이 됩니다. 공급처 이력과 품목 이력이 한 배열 안에서 섞일 수 있습니다. 첫 번째 문서에서 확인한 사실은 응답의 `basis.documents: [1]`로 인용하고, 코드가 같은 순서의 출처 목록을 사용해 이를 Word 보고서의 원문에 연결합니다. [정렬과 반환](../services/vector_store.py#L411) · [모델에 전달할 ID 부여](../services/agents.py#L161) · [판정 프롬프트의 문서 번호](../services/quality_checks.py#L588)

이 문서의 Sandori Foods 예시는 사례 파일로 실행한 것입니다. 이 실행은 사례 파일의 `history` 배열을 그대로 공급하므로, 배열에 놓인 조달 기간 공지·수출 서류 보류 이력·신규 입점 문서가 차례로 1·2·3번입니다. 운영에서 조회한 목록의 날짜순 번호와 비교할 때는 사례 파일의 원래 배열 순서를 기준으로 봅니다. [개발 사례 전달](../scripts/run_dev_case.py#L70) · [개발 이력 입력 처리](../services/agents.py#L197) · [실제 사례 배열](../dev/cases/sandori_foods.json)

### 구매 분석의 응답과 C2 검사 위치

분석 프롬프트는 아래 필드만 지정된 순서로 담은 JSON을 요구합니다. 재고에서 나온 사실은 모델 응답의 `stock_findings`에 따로 들어오고, 파싱 직후 코드가 `findings`와 합칩니다. `references`는 코드가 붙이는 문서 출처입니다. [분석 프롬프트의 OUTPUT](../prompts/analysis.md#L106) · [응답을 코드에서 쓰는 형태로 변환](../services/agents.py#L207)

| 응답 필드 | 값과 코드에서 쓰는 위치 |
|---|---|
| `findings` | 이력에서 확인한 사실 목록. 항목마다 `id`, 관련 품목 코드 배열 `items`, 사실 문장 `text`, 근거 출처 `basis` |
| `supplier_lead_time` | 공급처 전체 조달 기간 제안 객체 또는 `null`. 기간, 사유, 인용한 사실 번호 |
| `lead_time_changes` | 품목별 조달 기간 변경 배열. 관련 품목 코드 배열, 최종 기간, 사유, 인용한 사실 번호 |
| `quantity_changes` | 품목별 수량 변경 배열. `item_code`, 기존 수량, 배율, 제안 수량, 올림 전 총수량 산식 `calculation`, 산정 이유 `reason`, 인용한 사실 번호. 변경 없는 품목에는 산식을 요구하지 않음 |
| `figures_after_changes` | 조달 기간 변경 품목별로 모델이 계산한 조달 기간, 위험도, 공백, 최종 발주일. C10에서 코드 계산값과 대조 |
| `stock_findings` | 재고 수치에서 나온 사실 배열. `basis.stock`을 `true`로 표시하고 문서 번호 배열은 비워 둠 |
| `critical_questions` | 확인 질문 배열. 질문 문장 `question`, 답할 주체 `ask`, 관련 품목 코드 배열 `items`, 인용한 사실 번호 `findings` |
| `recommended_actions` | 후속 조치 배열. 조치 문장 `action`, 관련 품목 코드 배열 `items`, 인용한 사실 번호 `findings` |
| `summary` | 가장 긴급한 내용부터 적은 요약 문자열 |

Sandori Foods 실행의 **AI 분석 응답 → 첫 번째 확인 질문**에 아래 객체가 들어 있습니다. C2는 이 객체의 `items`에서 `610001`과 `610002`를 읽고, 같은 공급처에 대해 전처리된 입력 품목 목록의 `item_code`에 두 값이 있는지 확인합니다. 이 목록의 코드는 재고 CSV의 `ItemCode` 열에서 가져옵니다. 두 코드 모두 있어 C2를 통과했습니다. C2의 대상은 분석 응답의 지정 코드 칸입니다. `figures_after_changes`의 코드와 값은 C10에서 다룹니다. [첫 번째 확인 질문](../dev/runs/2026-12-31_113647_sandori-current/record.json#L310) · [C2 구현](../services/quality_checks.py#L294)

```json
{
  "question": "What quantities can Sandori Foods commit to deliver early, with an initial delivery by 14 June 2025 for Sandori Pork Dumpling 1kg and by 23 August 2025 for Sandori Gochujang 1kg? What are the dates for any further interim deliveries before planned regular arrival on 7 September 2025?",
  "ask": "supplier",
  "items": [
    "610001",
    "610002"
  ],
  "findings": [
    4,
    5
  ]
}
```

같은 응답에서 Sandori Pork Dumpling 1kg의 변경 후 수치는 `{"item_code":"610001","new_lead_time_weeks":22,"new_risk_level":"Critical","new_gap_weeks":12.1,"new_latest_po_date":"2025-04-06"}`입니다. 코드는 품목별 조달 기간 제안을 적용해 재계산한 값으로 C6·C7·C10을 검사하고 Word 표를 구성합니다. 재고 수치를 인용한 분석 문장의 정확성은 J4로 확인합니다. [변경 후 수치 계산](../services/documents.py#L131) · [C6–C10 구현](../services/quality_checks.py#L403)

### 발주요청서의 입력과 응답

코드는 분석에서 발주 대상의 수치와 관련 사실을 추립니다. `snapshot_date`는 재고 기준일이고 `items`에는 가용 재고 `available_stock`, 소진까지 남은 주수, 위험도, 조달 기간, 공백, 수량과 일정이 들어갑니다. `changes`는 변경 전후 값과 사유, `actions`는 권고 조치입니다. `findings`에는 연계 구매로 필요한 다른 품목의 사실도 포함합니다. 코드가 분석 내부의 F 번호를 원문 번호로 변환해 사실·변경·조치에 `source_document_ids`를 붙입니다. 조치와 변경의 연결 문서는 선택 후보입니다. [입력 조립](../services/documents.py#L584)

예를 들어 작성 모델의 `items`에 들어가는 Sandori Pork Dumpling 1kg의 일부는 아래와 같습니다. 분석 입력의 재고 공백은 8.1주였고, 여기서는 변경된 22주 기준 12.1주가 들어갑니다.

```json
{
  "item_name": "Sandori Pork Dumpling 1kg",
  "item_code": "610001",
  "available_stock": 500,
  "risk_level": "Critical",
  "weeks_to_stockout": 10,
  "lead_time_weeks": 22,
  "expected_stockout_weeks": 12.1,
  "requested_quantity": 1300,
  "order_by": "2025-04-06",
  "order_by_timing": "overdue",
  "deliver_by": "2025-06-14"
}
```

작성자는 `purpose`를 100단어 이내로, `justification`을 소제목 포함 700단어 미만으로 작성합니다. 소항목마다 `heading`, `text`와 원문 번호 배열 `source_document_ids`를 반환합니다. 재고와 계산 결과, 조치 자체만 있으면 빈 배열을 씁니다. 영업팀 전망이나 공급사 통지 등 문서에서 가져온 사유를 함께 썼다면 그 부분의 출처를 선택합니다. 코드는 품목표에 재고 기준일을 한 번 안내하고 각 항목 끝에 같은 문서를 한 번만 표시합니다. 다른 항목에서 같은 문서를 쓰면 같은 번호를 다시 붙입니다. 표시 번호는 요청서에 처음 나온 순서로 부여합니다. 차단 실패 시 최대 두 번 재작성합니다. [프롬프트](../prompts/approval_request.md) · [검토 기록](purchase_request_review_2026-12-28.md)

Sandori Foods 응답에서 목적과 첫 소항목의 첫 문장을 발췌했습니다. 포장 설비 공사로 인한 납기 연장의 근거는 첫 번째 공급처 공지입니다.

```json
{
  "purpose": "Approval is requested to purchase the four listed products from Sandori Foods.",
  "justification": [
    {
      "heading": "Lead times and order dates",
      "text": "Sandori Foods announced a four-week extension to lead times from 1 April 2025 while it refits a main packaging line.",
      "source_document_ids": [
        1
      ]
    }
  ]
}
```

### 이메일의 입력과 응답

이메일 초안·재작성과 Judge는 동일한 입력을 사용합니다. 세 단계 모두 `planning_date`를 오늘로 사용합니다. `snapshot_date`는 재고 기준일입니다. 코드가 메일에 넣는 표에는 품목별 요청 납기만 표시하며, 재고를 검토한 사실은 내부 정보로 유지합니다.

분석 JSON에서 `ask: "supplier"`인 질문을 가져와 납기 변경 반영 후의 문의 대상과 대조합니다. 대상 밖 품목에만 연결된 질문은 제외합니다. 여러 품목이 섞여 있으면 연계 구매 조건을 보존하기 위해 질문 원문을 유지하고 `applies_to`에 이번 문의 대상의 이름만 담습니다. 공급처 공통 질문은 `"supplier"`로 표시합니다. 품목 연결이 누락됐거나 대상을 식별할 수 없다면 `null`로 남깁니다. 작성자는 내부 사정과 대상 밖 품목을 밝히지 않고 이번 거래에 필요한 조건을 묻습니다.

주문 품목 정보는 이름·수량·요청 납기로 구성합니다. 재계산 후 Critical인 발주 대상 품목명은 `ask_earliest_dispatch`에, 같은 공급처에서 주문 대상 밖의 품목명은 `other_items`에 넣습니다. 재고량·재고 위험도·내부 질문을 담는 필드는 작성 입력에서 제외됩니다. 공급처용으로 표시된 질문 문장 안에 내부 표현이 들어갈 수 있고 과거 문제를 다루는 질문도 있어, 작성 지시와 이메일 검사를 함께 적용합니다. [이메일 입력 조립](../services/documents.py#L847)

```json
{
  "snapshot_date": "2025-04-05",
  "planning_date": "2025-04-06",
  "supplier": "Sandori Foods",
  "items": [
    {
      "item_name": "Sandori Pork Dumpling 1kg",
      "quantity": 1300,
      "requested_delivery_date": "2025-06-14"
    },
    {
      "item_name": "Sandori Gochujang 1kg",
      "quantity": 2600,
      "requested_delivery_date": "2025-08-23"
    },
    {
      "item_name": "Sandori Seasoned Seaweed 40g",
      "quantity": 3243,
      "requested_delivery_date": "2025-09-20"
    },
    {
      "item_name": "Sandori Sesame Oil 320ml",
      "quantity": 2600,
      "requested_delivery_date": "2025-10-18"
    }
  ],
  "points_to_clarify": [
    {
      "applies_to": [
        "Sandori Pork Dumpling 1kg",
        "Sandori Gochujang 1kg"
      ],
      "question": "What quantities can Sandori Foods commit to deliver early, with an initial delivery by 14 June 2025 for Sandori Pork Dumpling 1kg and by 23 August 2025 for Sandori Gochujang 1kg? What are the dates for any further interim deliveries before planned regular arrival on 7 September 2025?"
    }
  ],
  "ask_earliest_dispatch": [
    "Sandori Pork Dumpling 1kg",
    "Sandori Gochujang 1kg"
  ],
  "other_items": [
    "Sandori Dried Kelp 500g"
  ]
}
```

작성 프롬프트는 문의 문단만 `{"requests": "…"}`로 답하라고 지시합니다. [작성 응답 처리](../services/agents.py#L304) 단계에서 추론 블록을 제외합니다. 여러 텍스트 블록은 하나의 유효한 문의 객체로 합쳐질 때만 사용합니다. 비어 있거나 구분이 모호한 블록 응답은 같은 입력으로 한 번 더 요청합니다. 이 호출은 내용 재작성과 별개입니다. 단일 텍스트는 JSON에서 `requests`를 꺼냅니다. 단일 텍스트의 JSON 파싱에 실패하면 응답 원문을 문의 문장으로 보관하고 형식 문제를 기록합니다. 이메일 검사의 대상도 이 문의 문장입니다. [이메일 작성 프롬프트](../prompts/email_draft.md) · [문의 문장 추출](../services/documents.py#L940)

Sandori Foods 실행에서는 첫 초안이 차단 항목을 모두 통과했습니다. 공급처에 만두와 고추장의 조기 납품 가능 수량과 일정을 묻습니다. 과거 서류 보류 건은 분석보고서에서 선적 전 증명서 확인 조치로 다뤘습니다. [실행 기록의 `email_validation`과 `outputs.email_text`](../dev/runs/2026-12-31_113647_sandori-current/record.json)

```json
{
  "requests": "Could you please confirm current availability, lead time and commercial terms for the items listed above, including any conditions that apply? Please indicate what you can commit to, including any alternative terms you can offer.\n\nFor the Sandori Pork Dumpling 1kg and Sandori Gochujang 1kg, what quantities can you commit to delivering early, with an initial delivery by 14 June 2025 for the dumplings and by 23 August 2025 for the gochujang? Please also provide the dates for any further interim deliveries before 7 September 2025, and the earliest possible dispatch date for each of these two items."
}
```

<a id="conditional-quantities-ko"></a>

### 조건부 수량이 발주요청서와 이메일로 전달되는 과정

[31번 연계 구매 사례](design_decisions.md#purchase-conditions-ko)에서 8,840상자는 수요에 근거한 제안 수량입니다. 공급처가 이 수량을 단독으로 공급할지, 회사가 묶음 구매를 승인할지는 아직 정해지지 않았습니다. 두 문서는 각각 분석 결과에서 입력을 받습니다.

| 단계 | 코드가 전달하는 값 | 문맥으로 확인할 내용 |
|---|---|---|
| 분석 | `quantity_changes`의 `original_quantity` 6,760, `proposed_quantity` 8,840, `calculation`과 `findings` 참조 | 증량의 수요 근거, 연계 구매 조건, 면제 협상과 승인 절차를 변경 사유·사실·질문·조치에서 확인합니다. |
| 발주요청서 | `items[].requested_quantity` 8,840과 `changes`의 변경 전후 값, 사유, 관련 사실과 조치 | 결재권자가 1,100상자 연계 구매 조건과 대안 6,760상자를 파악할 수 있어야 합니다. 발주 대상 밖의 상품도 의사결정에 필요한 근거로 설명할 수 있습니다. |
| 공급처 이메일 | `items[].quantity` 8,840과 `points_to_clarify`의 공급처용 질문 | 대상 품목을 단독 공급할 수 있는지 문의할 수 있습니다. 내부 결재 사정과 발주 대상 밖의 상품은 언급하지 않고, 구매를 확약하지 않습니다. |

이 사례에서는 기본 수량과 대안 수량이 우연히 같습니다. 코드가 `original_quantity`를 대안으로 자동 지정하지 않습니다. 대안 수량은 해당 조건과 함께 본문에서 확인해야 합니다. 같은 이유로 공급처용 질문에 대안 수량이 없으면 이메일 작성 모델이 내부 조치에서 그 수량을 찾아낼 수 없습니다.

[분석 응답](../prompts/analysis.md) · [문서별 입력 조립](../services/documents.py) · [발주요청서 입력 테스트](../tests/test_purchase_request.py) · [이메일 입력 테스트](../tests/test_email_checks.py)

## 검사 모델이 받는 판정표와 응답 형식

세 Judge의 공통 `system` 지시는 **항목별로 근거를 먼저 쓰고, 통과 여부를 참·거짓으로 표시하고, 실패 시 구매 담당자용 메모를 한 문장으로 쓰라**는 것입니다. 검사별 `user` 메시지에는 작성 입력, 검사할 응답, 실제 적용하는 검사 문구를 넣습니다. 분석 Judge에는 품목별로 기준 18주에서 계산한 원래 수치와 제안 적용 시 코드로 재계산한 수치를 함께 보여줍니다. J3은 변경 방향·근거를, J4는 문장에 적힌 재고 수치가 그 문장이 뜻하는 시점(변경 전, 변경 후)의 값과 맞는지 봅니다. [공통 판정 지시와 분석 Judge 프롬프트](../services/quality_checks.py#L577)

다음은 **판정 응답의 형태를 보여주는 예시**입니다. E5는 질문 중복과 형식 문제를 확인하는 경고 항목입니다.

```json
{
  "E5": {
    "evidence": "The dispatch question appears twice.",
    "pass": false,
    "note": "The draft asks for the dispatch date twice."
  }
}
```

Haiku에 보내는 스키마에서 검사 ID마다 `evidence`는 문자열이고 `pass`는 참·거짓입니다. 실패 메모 `note`는 문자열로 받을 수 있으며, 정리한 결과에는 실패 판정의 메모만 남깁니다. 검사 ID별 응답에서 판정이 누락되거나 코드가 끝까지 판정을 읽지 못하면 `pass: null`로 기록합니다. 최종 판정에서는 차단 항목이 `true`를 반환해야 통과입니다. [JSON 스키마](../services/quality_checks.py#L757) · [응답 읽기와 재시도](../services/quality_checks.py#L831) · [종합 판정](../services/quality_checks.py#L1104)

**이메일 검사**는 코드가 먼저 내부 용어, 주문 외 품목명·코드, 입력에 없는 숫자를 확인합니다. 코드 검사를 통과하면 작성자와 공유하는 문의 범위, 입력과 작성 문단을 바탕으로 Judge가 E1–E7을 한 번에 판단합니다. E5는 경고로 남기고 나머지 실패 사유는 재작성에 사용합니다. 같은 근거와 메모로 중복 반려한 경우 피드백과 문제 수에는 한 번만 반영하고 원래 항목별 판정은 보존합니다. [검사 순서와 판정 사용](../services/agents.py#L733) · [이메일 Judge 기준](../services/quality_checks.py#L1006)

## 검사 항목별 작성 지시와 확인 방법

표의 가운데 열은 해당 오류를 줄이기 위해 **작성 시점에 실제 적용되는 장치**입니다. 프롬프트로 요구하는 규칙과 코드가 입력을 구성하는 동작을 함께 적었습니다. 오른쪽 열은 실제 출력에서 확인하는 위치입니다. 검사마다 차단·검토 처리와 적용 조건은 [품질 기준표](eval_rubric.md)에 정리되어 있습니다.

### 구매 분석 코드 검사 C1–C10

| 검사 | 작성 시점에 적용한 장치 | 출력에서 확인하는 위치와 기준 |
|---|---|---|
| C1 · 출력 형식 | 분석 프롬프트에 필드 순서, 자료형, JSON 객체 예시를 제시하고 JSON만 요구 | 분석 응답을 파싱한 뒤 필수 최상위 필드의 형과 공급처 조달 기간 객체 또는 `null`을 확인 |
| C2 · 입력 품목 코드 | 입력에 품목명과 코드를 짝지어 제공. 사실·질문·조치·조달 기간 변경은 `items`, 수량 변경은 `item_code`에 관련 코드 기록. 공급처 전체 사항은 빈 배열 | 구조화된 응답의 해당 코드 값을 전처리 후 공급처별 입력 품목 목록과 대조 |
| C3 · 변경 전 주문량 | 수량 변경의 `original_quantity`는 입력 품목의 `suggested_quantity`를 그대로 옮기게 함 | `quantity_changes` 각 항목의 기존 수량과 동일 품목의 입력 권장 수량을 수치로 대조 |
| C4 · 근거 연결 | 문서에 번호·적용 범위를 부여하고, 각 사실에 문서 번호 또는 재고 근거를 기록. 변경·질문·조치에 적용되는 사실 번호를 적어도 하나 인용 | 사실 번호 중복과 인용 번호 존재, 문서 헤더 적용 범위, 판단과 인용 사실에 모두 품목 코드가 있을 때 코드가 겹치는지 확인 |
| C5 · 변경 구조와 산식 | 조달 기간을 주 단위로 쓰고, 품목당 최종 기간은 한 번만 지정. 공급처 공통 변경이 있으면 품목별 최종값을 제시. 수량 변경마다 산식 제출 | 조달 기간과 품목 중복·누락을 확인. 산식을 유리수로 검산하고 마지막에 한 번 올림한 값과 제안 수량이 정확히 일치하는지 확인. 별도 배율 검사의 허용 오차만 1상자 + 기존 수량의 0.05% |
| C6 · Critical 대응 조치 | 변경 후 수치를 바탕으로 재고 공백을 적고, 모든 Critical 품목에 공백을 메울 조치를 제안. 조치에는 사실 번호를 부여 | 변경 반영 후 Critical 품목마다 해당 코드와 같은 품목의 재고 사실 번호가 함께 적힌 조치가 있는지 확인 |
| C7 · 요약의 Critical 품목 | 요약 첫 문장에 모든 Critical 품목명과 가장 긴 공백을 쓰게 함 | 코드가 재계산한 Critical 품목명을 대소문자·기호 등을 정규화해 `summary` 문자열에서 검색. 품목명 앞의 공급업체 이름을 뗀 이름도 인정 |
| C8 · 요약 길이 | 긴급한 내용부터 약 100단어 내로 쓰고 품목별 상세와 조치 목록은 지정 필드에 작성 | `summary`를 공백으로 나눠 100단어 초과 여부 확인 |
| C9 · 변경 전후 표기 | 변경 수치는 제안 필드에 담고, 사유에 변경 전후 수치를 반복할 필요가 없다고 지시. 코드가 문서에 변경값을 표시 | 분석 본문의 화살표로 이은 숫자·날짜 쌍을 제안 필드에서 만든 조달 기간·수량 값의 쌍과 대조 |
| C10 · 변경 후 재계산 | 프롬프트에 위험도, 공백, 최종 발주일 산식 제시. 조달 기간 변경 대상마다 `figures_after_changes`에 계산값 요구 | 같은 품목의 조달 기간·위험도·공백·최종 발주일 네 값을 재계산해 대조. 변경 여부와 관계없이 한 품목의 재고 사실에 계획 발주일과 정규 입고일이 명시된 경우 [인식 가능한 날짜 쌍](../services/arrival_dates.py)을 추가 대조 |

근거. [분석 프롬프트](../prompts/analysis.md) · [C1–C10 구현](../services/quality_checks.py#L263) · [Word 조립과 수치 계산](../services/documents.py#L131)

### 구매 분석 Judge J1a–J8

| 검사 | 작성 시점에 적용한 장치 | Judge가 읽는 기준 |
|---|---|---|
| J1a · 원문 충실성 | 이력 원문과 작성 시점 제공 | 없는 사건과 원문 왜곡을 함께 본다. 수치·날짜·판매 경로·불확실성·계획과 완료를 구분하고, 납기 연장 안내를 납품 거절 조건으로 바꾸면 실패한다. |
| J1b · 실제 인용 근거 | 사실마다 재고 근거와 근거 문서 번호 구분 | 해당 사실에 연결한 문서가 내용을 뒷받침해야 한다. 다른 문서에만 근거가 있으면 실패한다. 재고 사실에는 문서 번호가 필요 없다. |
| J1c · 사건의 대상 | 공급처와 품목 정보를 원문에 표시 | 요약을 포함한 본문의 사건 대상이 문서의 적용 범위와 일치해야 한다. |
| J2a · 공급처 공통 문제 | 이번 주문의 일정이나 수량에 영향을 줄 수 있는 미해결 문제마다 질문·변경안·조치 중 하나로 대응 | 각 대응이 해당 위험을 실제로 다루는지 확인한다. 영향받는 품목이 불분명하면 범위를 확인할 절차가 필요하다. |
| J2b · 품목별 문제 | 확인 질문·변경·조치에 관련 사실 연결 | 품목 문제를 다뤘는지 확인한다. 한정 수요에 수량을 그대로 두더라도 질문이나 조치가 필요하다. |
| J3a · 변경 필요성과 방향 | 기존 수치와 예정 입고일 제공 | 대상 시장과 적용 기간을 확인한다. 입고 전에 끝나는 성수기만으로 정기 물량을 늘리면 실패한다. |
| J3b · 변경 규모 | 수량 산식과 산정 이유를 구분 | 방향이 타당한 변경에 한해 변수의 출처, 방법과 적용 기간을 검토한다. 근거 없는 배율이나 결론에서 역산한 식은 반려한다. 지연을 중복 합산하지 않고 수요 증가 기간 중 입고 후 26주에 해당하는 부분을 반영한다. 입고 전 수요는 최대 2주까지 판단 여지를 둔다. |
| J3c · 일부 품목 누락 | 품목별 변경안과 근거 제출 | 하나의 사유로 여러 품목을 변경해야 하는데 일부만 바꿨다면 나머지를 유지할 근거가 있어야 한다. |
| J4 · 재고 수치와 시간 관계 | 품목별 `original`과 `proposed`에 기존 수치와 제안 적용 시 수치를 구분. `proposed.regular_arrival_date`는 계획 발주일에 조달 기간을 더한 정규 입고일 | 공백은 소진일부터 정규 입고일까지다. 소진 전에 임시 공급을 확보하는 조치는 타당하다. |
| J5 · 질문과 조치의 근거 | 질문·조치마다 관련 사실 번호 인용 | 전제가 입력과 일치하고 인용 사실이 질문이나 조치의 이유를 뒷받침해야 한다. 해결된 문제는 종결 확인과 재발 가정을 구분한다. |
| J6 · 실행 가능성 | 조치를 발주 전·동시·후로 구분 | 발주 기한을 지킬 수 있고 Critical 품목의 공백에 실제 대응할 수 있어야 한다. 단순한 시점 오기는 J4에서 다룬다. |
| J8 · 사실과 평가 구분 | 발견 사실과 판단을 다른 필드에 작성 | 발견 사실에 분석자의 평가나 권고가 섞이면 경고한다. 출처를 명시한 원문의 평가나 계산된 위험도는 허용한다. |

`analysis-v2.4`에서는 코드가 Judge 입력을 조립합니다. 분석 모델의 응답 형식은 그대로입니다. `proposed`는 제안이 타당한지 판단하기 위한 가정이며 J3에서 제안을 별도로 평가합니다. C10은 발주일이 확인되는 일부 영문 표현만 검산합니다. 질문, 복수 품목, 다른 발주 시점 등 문맥 해석이 필요한 경우까지 포함해 J4는 전체 문서를 검토합니다.

J1a와 J4는 항상 적용합니다. 이력 문서가 있으면 J1c, 발견 사실도 있으면 J1b를 적용합니다. J2a와 J2b는 각각 공급처와 품목이 표시된 문서가 있을 때 활성화합니다. 미사용 문서 번호는 누락을 찾는 단서로 쓰며, 이미 인용된 문서의 다른 사안도 확인합니다. 평가용 라벨을 명시한 경우에만 라벨로 적용 여부를 정합니다.

J3a·J3b는 변경안이 있을 때, J3c는 조달 기간 변경이나 여러 품목에 적용될 수 있는 문서에 근거한 수량 변경이 있을 때 검사합니다. 질문 또는 조치가 있으면 J5, 조치·Critical 품목·조달 기간 변경 중 하나라도 있으면 J6, 발견 사실이 있으면 J8을 검사합니다.

같은 문제는 한 항목에 배정합니다. 한 항목에 독립된 오류가 여러 개라면 각각의 위치와 근거를 한 개의 `evidence` 문자열에 담습니다. 재작성에는 차단 항목의 사유 전체를 전달하고 초안 선택에는 실패한 차단 항목 수를 사용합니다. [판정 적용 조건과 기준 원문](../services/quality_checks.py) · [평가 방법과 결과](model_selection_for_portfolio.md#analysis-judge-results)

#### 발주 기한과 승인 조건이 충돌할 때

발주 기한이 지났어도 이력에 명시된 필수 승인 조건은 유지됩니다. 예를 들어 결재를 요청하면서 긴급 물량 공급 가능 여부를 알아볼 수 있습니다. 승인 대기 중인 수량을 이미 승인된 것으로 전제한 조치는 J5에서, 발주 확정에 필요한 승인을 건너뛰거나 병행할 수 있는 업무 때문에 발주를 지연시키는 순서는 J6에서 검토합니다. 두 항목 모두 재작성 대상입니다.

구매 담당자는 보고서를 받은 뒤 최신 회신과 사내 권한을 확인해 상급 보고, 결재 요청, 대체 조달 여부를 결정합니다. `ready`는 초안의 검사 결과입니다. 실제 결재 상태를 조회하거나 문서 생성 도중 승인을 받는 단계는 없습니다. [14·31번 사례와 검증 범위](design_decisions.md#order-timing-ko)

### 발주요청서 검사 P1a–P3

작성 모델과 Judge는 [작성 프롬프트의 APPROVAL SCOPE](../prompts/approval_request.md#L37)를 공유합니다. 이번 발주의 비용을 늘리거나 조달 방식을 바꾸는 조치, 발주 전이나 발주 시 필요한 확인을 포함합니다. 한 조치가 여러 주문에 걸치면 이번 발주에 영향을 주는 부분만 반영합니다. 다른 제품의 동시 구매가 이번 발주 수량을 확보하기 위한 조건이라면 그 조건도 포함합니다.

| 검사 | 작성 시점에 적용한 장치 | 출력에서 확인하는 위치와 기준 |
|---|---|---|
| P1a · 충실성과 중립성 | 이번 결재의 조건과 사실, 확실성, 범위와 시점 유지 | `findings`, `changes`, `actions`에서 이번 결재에 필요한 조건과 조치가 요청서에 빠졌는지 확인한다. 요청서에 적힌 조치도 입력과 대조한다. 실행일을 오늘로 본다. 기한이 지난 주문도 오늘 발주할 수 있다. 지난 기한을 오늘이나 미래로 표현하면 반려한다. |
| P1b · 수치 정확성 | 수량·단위·날짜와 품목 대응 유지 | 숫자 자체와 용도, 단위 대조. 같은 값의 표기 차이는 허용 |
| P1c · 문서의 적합성 | 소항목마다 명시한 문서상 사실과 사유의 출처를 확인 | 변경이나 조치에 연결된 문서는 해당 항목에 서술한 사실이나 사유를 뒷받침할 때 인용해야 한다. 그 외에도 관련 근거는 인용할 수 있다. 단순히 예상 판매량을 충당하라는 조치에 판매 전망 문서를 요구하지 않는다. 무관한 인용은 반려하고 입력에 없는 주장은 내용 오류로만 기록한다. |
| P2 · 단어 수 | `purpose`는 100단어 이내, `justification`은 소제목을 포함해 700단어 미만으로 쓰라고 지시 | 코드가 두 값의 단어 수를 공백 기준으로 세어 확인. `justification`은 소제목까지 셈 |
| P3 · 근거 연결 | 작성 모델은 본문에 번호를 쓰지 않고 항목별 `source_document_ids` 배열을 반환 | 코드가 필수 필드, ID 유효성, 원문 연결과 본문 번호 혼입 여부를 검사하고 문서 번호를 자동 부여 |

근거. [발주요청서 프롬프트](../prompts/approval_request.md) · [P1a–P3 검사](../services/quality_checks.py#L964) · [P3 인용 처리](../services/documents.py#L720)

### 공급처 이메일 검사 E1–E8

| 검사 | 작성 시점에 적용한 장치 | 출력에서 확인하는 위치와 기준 |
|---|---|---|
| E1 · 내부 정보 | 분석 질문의 내부 사유를 빼고 필요한 날짜와 공급 가능량만 문의 | 코드가 명시적인 구매사 재고 표현과 내부 용어를 차단하고, Judge가 문맥상 재고·소진·위험·판매 전망·내부 검토 정보의 노출을 판정. 공급처 보유 재고와 조기 배송 문의는 허용 |
| E2 · 사실·수치·조건 | 이력과 품목별 수량·단위·날짜를 입력에 맞게 표현 | Judge가 품목과 목적, 조건과 확정 여부까지 대조. 과거 문제의 과장과 해결 상태 왜곡을 포함. 공급 가능성을 묻는 문장은 공급 확정을 단정한 것으로 보지 않음 |
| E3 · 대상 밖 품목 | 대상 밖 품목을 밝히지 않고 대상 품목의 단독 구매나 조건 면제 가능성을 문의 | 코드가 대상 밖 품목명·코드를 찾고 Judge가 간접 지칭을 확인 |
| E4 · 필요한 답의 누락 | 적용 범위 안의 질문을 합쳐도 필요한 정보는 유지 | 기본 문의 세 가지와 수량·비용·기한 등 개별 확인 사항을 판정. 내부 사정과 과거 배경 자체의 생략은 허용. 대상 밖 언급은 E3, 지정 품목의 조기 공급 요청 자체는 E6에서 판정 |
| E5 · 중복과 형식 | 필요한 정보만 간결한 문단으로 작성 | 질문 중복, 불필요한 품목표 반복, 명백한 형식 문제는 경고. 품목이나 필요한 답이 다르면 중복으로 보지 않음 |
| E6 · 긴급 공급 | `ask_earliest_dispatch`에 지정된 품목마다 가장 빠른 출하나 동등한 조기 공급 가능성을 문의 | 이미 긴급·분할 납품 가능성을 일정과 함께 물었다면 인정. 통상 납기 문의만으로는 부족. 목록이 비어도 별도의 조기 납품 질문은 E4에서 판정 |
| E7 · 구매 확약과 거래 태도 | 발주·조건 수락을 약속하거나 출하를 지시하지 않음 | 구매사 확약, 출하 지시, 비난과 부당한 압박을 차단. 공급처의 확답을 요청하거나 조건별 가능성을 묻는 것은 허용 |
| E8 · 입력에 없는 숫자 | 입력에 근거가 있는 수치만 사용 | 코드가 숫자를 두 날짜 필드 외의 입력과 대조. 기준일이나 실행일에만 등장한 숫자는 문의에 사용할 근거가 되지 않음. 다른 품목에 잘못 연결된 수량이나 날짜 조합 등은 E2에서 확인 |

근거. [이메일 작성 프롬프트](../prompts/email_draft.md) · [코드 검사와 이메일 Judge](../services/agents.py#L733) · [E1–E7 검사 문구와 판정](../services/quality_checks.py#L1006)

## 실패 사유가 다음 단계로 가는 위치

| 결과 | 다음 동작 |
|---|---|
| 분석의 차단 항목 실패 | 실패 항목과 사유를 보내 전체 분석을 재작성합니다. 재작성 횟수는 코드 검사와 Judge 검사가 따로 가지며, 기본값은 각각 최대 2회입니다. 코드 차단 검사에 실패하고 코드 검사 몫의 재작성이 남아 있으면 Judge를 부르지 않고 곧바로 재작성합니다. Judge 차단 검사에 실패하고 Judge 검사 몫의 재작성이 남아 있으면 그 시도의 차단 실패를 모두 보내 재작성합니다. 코드 검사 실패로 재작성을 써도 Judge가 찾은 문제를 고칠 기회는 남습니다. 기회를 모두 사용하면 차단 실패가 가장 적은 응답을 사용하고, 이전 응답을 채택한 경우 다시 검사합니다. |
| 분석의 검토 항목(C8, J8) 실패 | 남은 문제를 Word 검토 메모와 품질 평가보고서에 표시합니다. |
| 발주요청서의 차단 항목(P2를 제외한 전부) 실패 | 실패 항목과 사유를 보내 발주 목적과 사유를 다시 쓰게 합니다. 최대 2회 재작성하며, 이후에도 실패하면 차단 실패가 가장 적은 초안을 사용하고 남은 문제를 초안 상단 메모에 표시합니다. |
| 발주요청서의 검토 항목(P2) 실패 | 남은 문제를 초안 상단 메모에 표시합니다. |
| 이메일의 차단 항목(E5를 제외한 전부) 실패 | 사유를 작성 입력에 붙여 문의 문장을 재작성합니다. 최대 2회 재작성하며, 이후에도 실패하면 문제가 가장 적은 초안을 사용하고 남은 사유를 초안 상단 메모에 표시합니다. |
| 이메일의 검토 항목(E5) 실패 | 최종 문의 문장의 문제를 초안 상단 메모에 표시합니다. |
| Judge 판정 누락 또는 호출 실패 | 미확인 차단 항목이 있으면 검토가 필요합니다. 실제로 실패한 차단 항목만 재작성 사유로 전달합니다. 이메일에서는 최종 초안의 미확인 항목을 상단에 한 번 모아 표시하고 기술적 오류는 검증 기록에 남깁니다. |

프로덕션 실행 기록에는 원본 CSV, 공급처별 품목 데이터와 사용한 이력, 모델 설정, 프롬프트 해시, 분석·문서 출력과 검사 결과가 남습니다. 개발 사례의 실행 기록에는 고정 프롬프트 원문도 있습니다. 각 예시의 결과를 확인할 때 구매 분석은 `outputs.analysis`, 문서 작성 결과는 `outputs.approval` 및 `outputs.email_text`, 검사는 `evaluation`·`approval_check`·`email_validation`·`email_check`를 보면 됩니다. [분석 재작성 제어](../services/agents.py#L503) · [최종 검토 메모](../services/agents.py#L654) · [실행 기록 필드](../services/run_record.py#L116) · [개발 사례 안내](../dev/README.md)
