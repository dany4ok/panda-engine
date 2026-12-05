"""Minimal bench for an OpenAI-compatible endpoint.

Measures single-lane raw tok/s + TTFA and 2-lane aggregate tok/s,
reasoning tokens vs content, VRAM. Not a quality harness.
"""
import json, sys, time, urllib.request, concurrent.futures, subprocess

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8081/v1'
MODEL = sys.argv[2] if len(sys.argv) > 2 else 'inkling-2-mini'
MAX_TOKENS = int(sys.argv[3]) if len(sys.argv) > 3 else 256

PROMPTS = [
    "Explain, in 5 short bullets, why mixture-of-experts models can run in little VRAM.",
    "Write a tiny Python function returning the nth Fibonacci number, then a one-line test.",
]

def vram_used_mib():
    try:
        out = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
            timeout=10).decode().strip().splitlines()
        return int(out[0].strip())
    except Exception:
        return None

def one(prompt, max_tokens=MAX_TOKENS):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 1.0, "top_p": 0.95, "top_k": 20,
        "presence_penalty": 0, "frequency_penalty": 0,
        "stream": True,
    }).encode()
    req = urllib.request.Request(BASE + '/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json',
                                          'Accept': 'text/event-stream'})
    t0 = time.time(); t_first = None
    reasoning_chars = content_chars = 0
    usage = None
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode('utf-8', 'ignore').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                obj = json.loads(data)
            except Exception:
                continue
            choices = obj.get('choices') or []
            if choices:
                delta = choices[0].get('delta') or {}
                piece = delta.get('content') or ''
                rc = delta.get('reasoning_content') or ''
                if (piece or rc) and t_first is None:
                    t_first = time.time()
                content_chars += len(piece)
                reasoning_chars += len(rc)
            if obj.get('usage'):
                usage = obj['usage']
    t_end = time.time()
    total = t_end - t0
    ttfa = (t_first - t0) if t_first else None
    gen = (t_end - t_first) if t_first else None
    completion = (usage or {}).get('completion_tokens')
    cdetails = (usage or {}).get('completion_tokens_details') or {}
    reasoning_tokens = cdetails.get('reasoning_tokens')
    out_tokens = completion if completion is not None else max(1, (content_chars + reasoning_chars) // 4)
    tok_s = out_tokens / gen if gen and gen > 0 else None
    return {
        'total_s': round(total, 3),
        'ttfa_s': round(ttfa, 3) if ttfa is not None else None,
        'gen_s': round(gen, 3) if gen is not None else None,
        'out_tokens': out_tokens,
        'raw_tok_s': round(tok_s, 2) if tok_s else None,
        'reasoning_tokens': reasoning_tokens,
        'reasoning_chars': reasoning_chars,
        'content_chars': content_chars,
        'prompt_tokens': (usage or {}).get('prompt_tokens'),
    }

def main():
    v0 = vram_used_mib()
    # warmup
    try:
        one(PROMPTS[0], max_tokens=16)
    except Exception as e:
        print('WARMUP ERROR', e); return 1
    single = [one(p) for p in PROMPTS]
    # 2-lane aggregate
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        pair = list(ex.map(lambda p: one(p), PROMPTS))
    wall = time.time() - t0
    total_out = sum(r['out_tokens'] for r in pair)
    aggregate = total_out / wall if wall > 0 else None
    v1 = vram_used_mib()
    print(json.dumps({
        'base': BASE, 'model': MODEL,
        'vram_before_mib': v0, 'vram_after_mib': v1,
        'single': single,
        'two_lane_wall_s': round(wall, 3),
        'two_lane_aggregate_tok_s': round(aggregate, 2) if aggregate else None,
        'two_lane_total_out': total_out,
        'two_lane_ttfa_s': [r['ttfa_s'] for r in pair],
    }, indent=1))
    return 0

if __name__ == '__main__':
    sys.exit(main())
