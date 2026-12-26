"""Count visible text in a frozen run. Requires tiktoken only for this script.

python benchmarks/tokens.py run.json

A run identifies commit, model, snapshot, mode (skill or mcp) and turns.
Each turn contains question, calls and answer. Each call contains op, arg
(optional) and shown (exact visible text or a JSON value). Use skill and
setup for initial loads, reference for manual reads, web for web evidence,
and movie for product requests. Include failed calls in chronological order
with failed=true. Omit arg when there was no argument.
Only totals and the run identifiers are printed. Never publish personal traces.
"""
import json
from collections import Counter
from pathlib import Path
import sys


def visible(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def summarize(run, count):
    meta = {k: run[k] for k in ("commit", "model", "snapshot", "mode")}
    if not all(isinstance(v, str) and v.strip() for v in meta.values()):
        raise ValueError("missing run identifier")
    if meta["mode"] not in ("skill", "mcp") or not run["turns"]:
        raise ValueError("invalid mode or empty run")
    required = {"skill", "setup"} if meta["mode"] == "mcp" else {"skill"}
    loaded = set()
    totals = Counter()
    for turn in run["turns"]:
        for field in ("question", "answer"):
            if not isinstance(turn[field], str) or not turn[field].strip():
                raise ValueError(f"missing {field}")
            totals[field] += count(turn[field])
        for call in turn["calls"]:
            op, arg = call["op"], call.get("arg")
            if op == "movie" and isinstance(arg, list) and arg[:1] == ["setup"]:
                op = "setup"
            if op in required:
                if call.get("failed"):
                    group = "setup_error"
                else:
                    group = "reload" if op in loaded else "initial"
                    loaded.add(op)
            elif op in ("reference", "web", "movie"):
                group = op
            else:
                raise ValueError(f"unexpected operation: {op}")
            if "arg" in call:
                totals[group + "_args"] += count(visible(arg))
            shown = call["shown"]
            if group in ("initial", "reload") and visible(shown).strip() in ("", "{}", "[]", "null"):
                raise ValueError("empty setup")
            totals[group] += count(visible(shown))
    if loaded != required:
        raise ValueError("incomplete setup")
    return dict(**meta, turns=len(run["turns"]), tokens=dict(totals), total=sum(totals.values()))


if __name__ == "__main__":
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    trace = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    print(json.dumps(summarize(trace, lambda s: len(enc.encode_ordinary(s))), ensure_ascii=False))
