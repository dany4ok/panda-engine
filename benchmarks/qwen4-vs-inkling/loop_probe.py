"""Loop probe for an OpenAI-compatible endpoint.

Sends long-form prompts and reports how much of the answer repeats:
the worst 8-word passage repeat count and the share of the answer covered
by passages seen 3+ times. Also prints finish_reason and token usage.
"""
import json, sys, time, urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8081/v1'
MODEL = sys.argv[2] if len(sys.argv) > 2 else 'qwen4-35b-a3b-compact'
MAX_TOKENS = int(sys.argv[3]) if len(sys.argv) > 3 else 1500

PROMPTS = [
    "Scrie o poveste de 500 de cuvinte despre o banana care nu voia sa se coapte.",
    "Explain in detail how mixture-of-experts routing works, with examples, for 600 words.",
    "Write a 400-word product announcement for a local AI engine named Panda, then list 10 features.",
]

def probe(prompt):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
        "stream": True,
    }).encode()
    req = urllib.request.Request(BASE + '/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json',
                                          'Accept': 'text/event-stream'})
    t0 = time.time()
    text = []
    finish = None
    usage = None
    with urllib.request.urlopen(req, timeout=1800) as resp:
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
            for ch in obj.get('choices') or []:
                delta = ch.get('delta') or {}
                text.append(delta.get('content') or '')
                text.append(delta.get('reasoning_content') or '')
                if ch.get('finish_reason'):
                    finish = ch['finish_reason']
            if obj.get('usage'):
                usage = obj['usage']
    answer = ''.join(text)
    words = answer.split()
    counts = {}
    for i in range(len(words) - 7):
        key = ' '.join(words[i:i + 8]).lower()
        counts[key] = counts.get(key, 0) + 1
    worst = max(counts.values()) if counts else 0
    repeated_words = 0
    for key, n in counts.items():
        if n >= 3:
            repeated_words += 8 * (n - 1)
    coverage = repeated_words / max(1, len(words))
    return {
        'prompt': prompt[:60],
        'wall_s': round(time.time() - t0, 2),
        'words': len(words),
        'worst_8word_repeat': worst,
        'repeat_coverage': round(coverage, 3),
        'finish_reason': finish,
        'completion_tokens': (usage or {}).get('completion_tokens'),
        'reasoning_tokens': ((usage or {}).get('completion_tokens_details') or {}).get('reasoning_tokens'),
        'tail': answer[-200:],
    }

for p in PROMPTS:
    print(json.dumps(probe(p), ensure_ascii=False))
