# Qwen4 Compact vs Inkling 2 Mini - speed and loop probe

Measured on the same machine (RTX 5070 Ti 16 GB) through the Panda Engine API
`http://127.0.0.1:8081/v1`, one model at a time.

- `bench_compare.py <base> <model> 256` - single-lane tok/s, TTFA, 2-lane aggregate.
- `loop_probe.py <base> <model> 1200` - three long prompts; reports the worst 8-word
  passage repeat and how much of the answer repeats passages seen 3+ times.
- `*_bench.json`, `*_loop.jsonl` - the raw results.

## Speed (256 output tokens)

| Metric | Qwen4 Compact (MTP) | Inkling 2 Mini Q2_K_XL |
|---|---:|---:|
| Single lane tok/s | 116.15 / 130.53 | 164.17 / 123.50 |
| 2-lane aggregate tok/s | 109.22 | 187.23 |
| TTFA (s) | 0.156 / 0.144 | 0.068 / 0.133 |

## Loop probe (3 prompts, 1200 tokens each)

| Model | Worst 8-word repeat | Repeat coverage (story / MoE / announcement) |
|---|---:|---|
| Qwen4 Compact | 3 | 9.3% / 0% / 0% |
| Inkling 2 Mini | 1 | 0% / 0% / 0% |

Inkling's third answer still showed a degenerate numbered-token pattern
("Introducing1 Panda,2 the3 ..."), which the passage metric does not catch.

These are small samples: one run per model, no repetition across runs. Treat the
tok/s numbers as indicative, not a benchmark-grade comparison.
