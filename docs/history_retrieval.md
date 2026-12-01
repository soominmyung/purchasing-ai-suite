# History retrieval: metadata-based RAG

Korean translation: [below](#한국어).

The analysis model reads the company's history documents about one supplier and its items:
delivery notices, quality incidents, demand changes. This page says how a document gets into the
store, which documents an analysis is given, and what happens to a document that is not found.

## Why metadata and not embeddings

- **Which documents apply is a question of identity, not of wording.** An analysis needs the
  documents about this supplier, these items and this period. A similarity search returns texts
  that read alike, and another supplier's customs hold reads much like this supplier's. So a
  document is found by what its header says it is about, and nothing is searched by similarity.
- **Documents are given whole.** A history document is at most two pages, so it is stored and
  passed to the model as one piece. Nothing is cut into chunks, and a citation points to a
  document a person can open.
- **The result can be reproduced and explained.** The same snapshot date and the same store give
  the same documents, and the report lists the documents used and the rule that chose them. No
  embedding is computed, so the text goes to no embedding service.

Chroma holds the documents, used as a document store with metadata filters
([`services/vector_store.py`](../services/vector_store.py)).

## 1. How a document enters the store

A document says what it is about in its first lines:

```
Supplier: Sandori Foods          required
Item: Sandori Seasoned Seaweed 40g     optional; narrows the document to these items
ItemCode: 610003                 optional
Date: 2025-03-20
```

A supplier alone means the supplier as a whole. A document with no `Supplier:` line is refused
rather than guessed at.

Documents come in two ways:

- **The shared folder**, kept in step by [`scripts/sync_history_folder.py`](../scripts/sync_history_folder.py).
  It runs on the server on a schedule, nightly at 23:00, the hour the stock snapshot is taken, so
  that an analysis has the stock and the history as of the same night. It compares each PDF's
  fingerprint (SHA-256) with what the store holds and adds, replaces or removes only what
  changed. How the folder is organised does not matter: the header decides what a document is
  about.
- **Upload through the API**, as PDFs or a ZIP.

The sync is not continuous. A document saved in the folder during the day is in the store from
that night's run.

## 2. Which documents an analysis is given

1. **The supplier.** The header's supplier must be the supplier in the stock CSV. Capitals,
   spacing and punctuation are ignored (`Sandori Foods`, `SANDORI-FOODS`); otherwise the name has
   to be the same.
2. **The period.** Documents dated in the 12 months up to the snapshot date. An undated document
   is placed by the day it was stored.
3. **The most recent in each scope.** The five most recent about the supplier (supplier-wide, or
   about its items that are not in this order), and the five most recent about each item in the
   order, matched on item code or name. A document in several scopes is given once.

The documents are numbered newest first, and the model cites them by number. The window and the
limit are settings (`history_window_months`, `history_docs_per_scope`).

## 3. What is not retrieved, and where that shows

A retrieval that quietly returns less than there is cannot be told from one that found
everything. Each way a document can be left out is therefore made visible to someone.

| Case | What happens | Where it shows |
|---|---|---|
| The supplier is written differently in the header (`Sandori Foods Ltd`, a typing error) | Stored under the name as written; not retrieved for the other name, and not added to its analyses either | When it is stored and on every sync after: the sync log, as a warning on the documents under the less usual spelling (and the upload's response). When an analysis runs: a note in the opening section of the report, saying how many documents in the period are filed under which similar name |
| More than five documents in a scope | The oldest are left out | The report's Referenced Documents section says how many fell in the period and how many were left out |
| The file is not a PDF (a Word file) | Not read | The sync log, as `not read` |
| No `Supplier:` line | Refused | The sync log, as `failed`, with the reason; the upload's response |
| The PDF cannot be read | Skipped; the sync goes on to the next file | The sync log, as `failed` |
| Filed in a folder named after another supplier | Stored under the supplier its header names | The sync log, as a warning, on every sync |
| Saved after the last sync | Not yet in the store | In the store from the next nightly run |

### A similar supplier name is pointed out, never added

Whether `Sandori Foods Ltd` is the supplier `Sandori Foods` cannot be settled from the letters:
it may be the same company written another way, or a separate one. Adding such documents
automatically would sometimes put another supplier's history into an analysis, which is worse
than a document missing: a lead time would be lengthened, or a question sent, over an incident
that was someone else's. One of the blocking checks on the analysis exists for the same reason
(history is not to be attributed to a supplier or item its document does not name).

So retrieval stays exact, and the report says what it passed over. On every analysis, whether or
not other documents were found, the store is checked for supplier names that are like the
supplier's but not the same, and each one with documents in the period is listed:

> History: 3 documents dated in the period searched are filed under a similar supplier name,
> 'Sandori Foods Ltd', and were not used in this analysis. If it is the same supplier as
> 'Sandori Foods', correct the name on their Supplier line so that they are found.

A name counts as similar when it is the same once the words for a company's form (Ltd, Co., Inc,
GmbH, 주식회사) and "and"/"&" and accents are left out; when one name is contained in the other; or
when the two are a letter or two apart. The note is written by code into the report only. It is
not part of anything sent to a model.

The same likeness is checked when a document is stored. Of two similar names, the one with fewer
documents is taken to be the unusual spelling, and each document under it carries a warning that
names the usual one and gives both counts. The person who files documents can so correct a header
before any analysis has missed it.

## 4. The sync log

A scheduled run shows its output to nobody, so every run is recorded in a CSV for the year,
`history_sync_<year>.csv`, one row per file:

| Column | Content |
|---|---|
| `time` | When the sync dealt with the file |
| `path` | The file's path inside the shared folder |
| `result` | `added`, `replaced`, `removed`, `failed`, `not read`, or `warning` for a document already stored that still carries a warning |
| `supplier`, `items`, `date` | The header as it was read |
| `message` | The warning, or the reason for a failure |
| `modified` | When the file was last saved |
| `ip` | The address of the machine that ran the sync |

A file that fails or is not read never enters the store, so the next run finds it again, tries it
again and records it again. A stored document with a warning is recorded again on every run as
well. Each stays in the log every night until someone corrects or removes it.
The log is kept in the run-records folder; `--log-dir` puts it elsewhere, for example in the
shared folder itself, where the people who file the documents can open it.

## 5. Limits

- A name that looks nothing like the supplier's (an abbreviation, a name in another language) is
  not pointed out.
- Matching is by the name written on the document, not by an ERP supplier code. A code can
  change, or a supplier be registered again under a new one, and history filed under the old code
  would then be lost to the new one; the name is the steadier key. The cost is the spelling
  differences above.
- Who saved a file in the shared folder cannot be told from the folder; the log has the file's
  modified time and the sync machine's address.
- The next step, if spelling differences prove frequent, is a list of names confirmed by a person
  as one supplier, applied at retrieval.

---

## 한국어

분석 모델은 한 공급업체와 그 품목에 관한 사내 이력 문서(납기 공지, 품질 사고, 수요 변화)를 읽습니다. 이
문서는 이력 문서가 저장소에 들어오는 방법, 분석 한 건에 어떤 문서가 전달되는지, 찾지 못한 문서는 어떻게
되는지를 설명합니다.

## 임베딩이 아니라 메타데이터로 찾는 이유

- **어떤 문서가 해당하는지는 표현이 아니라 대상의 문제입니다.** 분석에 필요한 것은 이 공급업체, 이 품목,
  이 기간에 관한 문서입니다. 유사도 검색은 비슷하게 읽히는 글을 돌려주는데, 다른 공급업체의 통관 보류는 이
  공급업체의 통관 보류와 거의 똑같이 읽힙니다. 그래서 문서는 헤더에 적힌 대상으로 찾고, 유사도 검색은 하지
  않습니다.
- **문서는 통째로 전달합니다.** 이력 문서는 길어야 두 쪽이라, 한 덩어리로 저장하고 한 덩어리로 모델에
  넘깁니다. 문서를 조각내지 않으므로, 인용 번호는 사람이 열어 볼 수 있는 문서 하나를 가리킵니다.
- **결과를 재현하고 설명할 수 있습니다.** 재고 기준일과 저장소가 같으면 같은 문서가 선택되고, 보고서에는
  사용한 문서와 선택 규칙이 적힙니다. 임베딩을 계산하지 않으므로 문서 원문이 임베딩 서비스로 나가지
  않습니다.

문서는 Chroma에 보관하며, 메타데이터 필터가 있는 문서 저장소로만 사용합니다
([`services/vector_store.py`](../services/vector_store.py)).

## 1. 문서가 저장소에 들어오는 방법

문서는 첫머리의 몇 줄로 자신이 무엇에 관한 것인지 밝힙니다.

```
Supplier: Sandori Foods          필수
Item: Sandori Seasoned Seaweed 40g     선택. 문서의 대상을 이 품목으로 좁힘
ItemCode: 610003                 선택
Date: 2025-03-20
```

공급업체만 적으면 그 공급업체 전체에 관한 문서입니다. `Supplier:` 줄이 없는 문서는 대상을 추측하지 않고
거부합니다.

문서가 들어오는 길은 두 가지입니다.

- **공유폴더.** [`scripts/sync_history_folder.py`](../scripts/sync_history_folder.py)가 저장소를 공유폴더와
  맞춥니다. 서버에서 예약 작업으로 매일 밤 11시에 실행합니다. 재고 스냅샷을 찍는 시각과 같아서, 분석은 같은
  날 밤 기준의 재고와 이력을 사용합니다. PDF마다 지문(SHA-256)을 저장소의 값과 비교해 바뀐 것만 추가·교체·
  삭제합니다. 폴더를 어떻게 나누었는지는 상관없고, 문서의 대상은 헤더가 정합니다.
- **API 업로드.** PDF 또는 ZIP으로 올립니다.

동기화는 실시간이 아닙니다. 낮에 폴더에 넣은 문서는 그날 밤 실행부터 저장소에 들어갑니다.

## 2. 분석 한 건에 전달되는 문서

1. **공급업체.** 헤더의 공급업체가 재고 CSV의 공급업체와 같아야 합니다. 대소문자, 공백, 구두점은 무시하고
   (`Sandori Foods`, `SANDORI-FOODS`), 그 밖에는 이름이 완전히 같아야 합니다.
2. **기간.** 재고 기준일까지 12개월 안의 날짜가 적힌 문서입니다. 날짜가 없는 문서는 저장된 날을 기준으로
   봅니다.
3. **범위별 최신 문서.** 공급업체에 관한 문서(공급업체 전체에 관한 것과, 이번 주문에 없는 그 업체 품목에
   관한 것) 중 최신 5건, 그리고 주문 품목마다 그 품목에 관한 문서 중 최신 5건입니다. 품목은 코드나 이름으로
   맞춥니다. 여러 범위에 걸린 문서는 한 번만 전달합니다.

문서에는 최신순으로 번호를 붙이고, 모델은 그 번호로 인용합니다. 기간과 건수는 설정값입니다
(`history_window_months`, `history_docs_per_scope`).

## 3. 조회되지 않는 문서와, 그 사실이 드러나는 곳

있는 것보다 적게 돌려주고도 아무 표시가 없는 조회는, 전부 찾은 조회와 구별할 수 없습니다. 그래서 문서가
빠질 수 있는 경우마다 누군가에게 보이도록 했습니다.

| 경우 | 처리 | 드러나는 곳 |
|---|---|---|
| 헤더의 공급업체명이 다르게 적힘 (`Sandori Foods Ltd`, 오타) | 적힌 이름 그대로 저장. 다른 이름의 분석에서는 조회하지 않고, 자동으로 추가하지도 않음 | 저장할 때와 그 뒤 동기화마다: 덜 쓰이는 표기로 저장된 문서에 대한 동기화 기록의 경고(업로드 응답에도 표시). 분석할 때: 보고서 첫머리의 안내로, 기간 안의 문서 몇 건이 어떤 비슷한 이름으로 저장되어 있는지 알림 |
| 한 범위에 문서가 5건보다 많음 | 오래된 문서를 제외 | 보고서의 Referenced Documents 구역에 기간 안의 문서 수와 제외한 수를 적음 |
| PDF가 아닌 파일 (Word 파일) | 읽지 않음 | 동기화 기록에 `not read` |
| `Supplier:` 줄이 없음 | 거부 | 동기화 기록에 `failed`와 사유, 업로드 응답 |
| 읽을 수 없는 PDF | 건너뛰고 다음 파일을 계속 처리 | 동기화 기록에 `failed` |
| 다른 공급업체 이름의 폴더에 들어 있음 | 헤더에 적힌 공급업체로 저장 | 동기화할 때마다 동기화 기록에 경고로 남음 |
| 마지막 동기화 이후에 저장됨 | 아직 저장소에 없음 | 다음 밤 실행부터 저장소에 들어감 |

### 비슷한 공급업체명은 알려 주기만 하고 추가하지 않습니다

`Sandori Foods Ltd`가 `Sandori Foods`와 같은 공급업체인지는 글자만으로 확정할 수 없습니다. 같은 회사를
다르게 적은 것일 수도 있고 별개의 회사일 수도 있습니다. 이런 문서를 자동으로 포함하면 다른 공급업체의
이력이 분석에 섞이는 일이 생기고, 그것은 문서 하나가 빠지는 것보다 나쁩니다. 남의 사고를 근거로 조달
기간을 늘리거나 공급처에 질문을 보내게 되기 때문입니다. 분석의 차단 검사 중 하나(이력을 원문이 말하지 않는
공급업체나 품목에 붙이지 않았는가)도 같은 이유로 있습니다.

그래서 조회는 완전 일치로 두고, 건너뛴 문서가 있으면 보고서가 알립니다. 다른 문서를 찾았든 못 찾았든 분석을
할 때마다 저장소에서 공급업체명과 비슷하지만 같지는 않은 이름을 확인하고, 기간 안에 문서가 있는 이름을
하나씩 적습니다.

> History: 3 documents dated in the period searched are filed under a similar supplier name,
> 'Sandori Foods Ltd', and were not used in this analysis. If it is the same supplier as
> 'Sandori Foods', correct the name on their Supplier line so that they are found.

비슷한 이름은 세 가지입니다. 회사 형태를 나타내는 말(Ltd, Co., Inc, GmbH, 주식회사)과 and/&, 악센트를 빼면
같아지는 이름, 한쪽이 다른 쪽에 포함되는 이름, 한두 글자만 다른 이름입니다. 이 안내는 코드가 보고서에만 써
넣으며, 모델에 보내는 내용에는 들어가지 않습니다.

문서를 저장할 때도 같은 기준으로 확인합니다. 비슷한 두 이름 중 문서 수가 적은 쪽을 덜 쓰이는 표기로 보고, 그
표기로 저장된 문서마다 경고를 붙입니다. 경고에는 주로 쓰이는 표기와 양쪽의 문서 수가 적힙니다. 문서를 넣는
사람이 분석에서 빠지기 전에 헤더를 고칠 수 있게 하기 위해서입니다.

## 4. 동기화 기록

예약 실행의 출력은 아무도 보지 못하므로, 실행할 때마다 연도별 CSV `history_sync_<연도>.csv`에 파일마다 한
행씩 남깁니다.

| 열 | 내용 |
|---|---|
| `time` | 동기화가 그 파일을 처리한 시각 |
| `path` | 공유폴더 안에서의 파일 경로 |
| `result` | `added`, `replaced`, `removed`, `failed`, `not read` 중 하나. 이미 저장된 문서에 경고가 남아 있으면 `warning` |
| `supplier`, `items`, `date` | 헤더를 읽은 결과 |
| `message` | 경고 문장 또는 실패 사유 |
| `modified` | 파일이 마지막으로 저장된 시각 |
| `ip` | 동기화를 실행한 컴퓨터의 주소 |

실패했거나 읽지 않은 파일은 저장소에 들어가지 못했으므로, 다음 실행에서 다시 발견되어 다시 시도되고 다시
기록됩니다. 경고가 붙은 채 저장된 문서도 실행할 때마다 다시 기록됩니다. 누군가 고치거나 지울 때까지 매일 밤
기록에 남습니다. 기록은 실행 기록 폴더에 두며,
`--log-dir`로 다른 곳을 지정할 수 있습니다. 공유폴더 자체를 지정하면 문서를 넣는 사람들이 직접 열어 볼 수
있습니다.

## 5. 한계

- 공급업체명과 전혀 닮지 않은 이름(약어, 다른 언어로 적은 이름)은 알려 주지 못합니다.
- ERP의 공급업체 코드가 아니라 문서에 적힌 이름으로 맞춥니다. 코드는 바뀔 수 있고 같은 공급업체가 새
  코드로 다시 등록될 수도 있는데, 그러면 옛 코드로 저장한 이력을 새 코드로는 찾지 못합니다. 이름이 더 오래
  유지되는 열쇠입니다. 그 대가가 위에서 다룬 표기 차이입니다.
- 공유폴더에 파일을 넣은 사람이 누구인지는 폴더만으로 알 수 없습니다. 기록에는 파일의 수정 시각과 동기화를
  실행한 컴퓨터의 주소가 남습니다.
- 표기 차이가 잦다면 다음 단계는, 사람이 같은 공급업체라고 확정한 이름 목록을 두고 조회에 적용하는
  것입니다.
