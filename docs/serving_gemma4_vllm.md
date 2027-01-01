# FP8 serving with vLLM on a single GPU

The analysis writer reads inventory figures and supplier records. To assess whether that step
could run in-house, I compared BF16 and FP8 serving of the same untuned Gemma 4 12B model on an
RTX 5090. The benchmark covers generation on the GPU. It excludes retrieval, review and rewrites.

| Measure | BF16 | FP8 |
|---|---:|---:|
| Memory for weights and runtime | 23.9 GiB | 13.3 GiB |
| Output tokens per second at 16 concurrent requests | 453.5 | 834.5 |
| Reports passing every required check out of 25 | 14 and 15 | 13 |

FP8 reduced memory use by **44%**. At 16 concurrent requests the server produced **1.84×**
as many output tokens per second. The [fine-tuning study](sft_gemma4.md) examines whether
Gemma could also meet the purchasing requirements.

## Serving configuration

| Setting | Value |
|---|---|
| Model | `google/gemma-4-12B-it`, highest pass rate among five untuned open-weight models on these cases |
| Engine | vLLM `v0.31.0` (Docker image `vllm/vllm-openai:v0.31.0`), OpenAI-compatible API |
| GPU | NVIDIA RTX 5090, 32 GB (Windows holds about 1.6 GB) |
| Variants | **BF16** (`--dtype bfloat16`); **FP8** (the same, plus `--quantization fp8`: weights quantized to fp8 when loaded) |
| Server flags | `--max-model-len 16384 --gpu-memory-utilization 0.92 --seed 0` |
| Decoding | temperature 0, thinking off (`enable_thinking: false`) |

## Evaluation inputs

The 25 cases covered 53 items (23 Critical, 13 High, 10 Medium and 7 Low). The scenarios
included missing stock values, absent history, ambiguous attribution and disruptions
affecting either one item or the entire supplier. None of the cases was used for training.

Each request contained the analysis instructions, the inventory date, the supplier,
item-level stock calculations and numbered history documents. Inputs averaged about
4,400 tokens. Both precisions received the same requests.

## Quality measurement

Each run scored the first response for each case. Code checked the output structure, item
identifiers, references and recalculated dates and figures. A Claude Haiku 5.5 judge at high
effort assessed evidence, proposed changes and whether supplier questions disclosed internal
details. A report passed only if all required checks passed under the experiment's rubric.

The two BF16 runs processed one and six cases at a time respectively. FP8 processed six
at a time. The quality comparison used the same prompt and cases for both precisions.

## Speed and memory measurement

- **Memory** comes from vLLM's startup report for weights and runtime.
- **Throughput** measures total output tokens per second across concurrent requests.
  - One warm-up request preceded measurements at 1, 2, 4, 8 and 16 concurrent requests.
  - I sent 8 requests at each of levels 1, 2 and 4, then 16 at level 8 and 32 at level 16.
  - Each response had a limit of 1,500 tokens at temperature 0.
  - Latencies are the median and 95th percentile of individual requests.

## Results

Weights and runtime occupied approximately 25.7 GB at BF16 and 14.3 GB at FP8.

### Throughput and latency

| Concurrent requests | BF16 tok/s | FP8 tok/s | FP8 ÷ BF16 | BF16 p50 / p95 | FP8 p50 / p95 |
|---|---|---|---|---|---|
| 1 | 52.8 | 82.8 | 1.57× | 9.1 / 12.8 s | 5.8 / 7.6 s |
| 2 | 94.3 | 141.6 | 1.50× | 9.3 / 13.0 s | 5.9 / 7.7 s |
| 4 | 146.0 | 227.1 | 1.56× | 9.0 / 12.9 s | 6.1 / 7.9 s |
| 8 | 315.4 | 514.9 | 1.63× | 12.0 / 19.5 s | 7.9 / 12.0 s |
| 16 | 453.5 | 834.5 | 1.84× | 16.1 / 22.2 s | 8.6 / 14.2 s |

At 16 concurrent requests, total throughput was 8.6× the single-request rate for BF16
and 10.1× for FP8. Median latency increased from 9.1 to 16.1 seconds for BF16 and from
5.8 to 8.6 seconds for FP8.

### Report quality

The two BF16 runs passed 14 and 15 of 25 cases. FP8 passed 13. In five FP8 cases the
writer proposed a change without making clear that its size was an estimate requiring
confirmation. For example, a report assumed a 22-week lead time during an unresolved strike.

These measurements support using FP8 to reduce the GPU footprint on the tested hardware.
The purchasing decision also depends on reliable deadlines and appropriate handling of
internal information. The [training and evaluation results](sft_gemma4.md) explain why
I kept an API model for analysis.
