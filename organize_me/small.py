"""Lets a small model on this computer write titles and descriptions. This one file is all another computer needs, with Python and Ollama.

    python3 small.py to-describe.jsonl --model NAME          # writes to-describe.NAME.answers.jsonl beside it

It asks only the Ollama on this computer. It can be stopped at any time and goes on where it stopped. The answers go back to `organize_me describe`.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ADDRESS = "http://127.0.0.1:11434/api/chat"
ANSWER = {"type": "object", "required": ["title", "description", "type", "sure"],
          "properties": {"title": {"type": "string"}, "description": {"type": "string"}, "type": {"type": "string"}, "sure": {"type": "boolean"}}}


def ask(model, instructions, item, address=ADDRESS):
    data = json.dumps({"model": model, "stream": False, "think": False, "format": ANSWER, "keep_alive": "30m", "options": {"temperature": 0, "num_predict": 200, "num_ctx": 4096},
                       "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": item}]}).encode()
    request = urllib.request.Request(address, data, {"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=300) as reply:      # no proxy: nothing leaves this computer
        return json.load(reply)


def answer(reply):
    """The model's answer as a dictionary. One that was cut off or is no JSON counts as unsure."""
    try:
        said = json.loads(reply["message"]["content"])
        return {k: said[k] for k in ANSWER["required"]}
    except (ValueError, KeyError, TypeError):
        return {"sure": False}


def main(argv=None, ask=ask):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pack")
    p.add_argument("--model", required=True)
    a = p.parse_args(argv)
    pack = Path(a.pack)
    out = pack.with_name("%s.%s.answers.jsonl" % (pack.stem, re.sub(r"\W+", "-", a.model)))
    with pack.open(encoding="utf-8") as lines:
        head = json.loads(next(lines))
        items = [json.loads(line) for line in lines if line.strip()]
    done = set()
    if out.exists():
        whole = [line for line in out.read_text("utf-8").splitlines(True) if line.endswith("\n")]         # a stop can cut the last line
        out.write_text("".join(whole), "utf-8")
        done = {json.loads(line).get("id") for line in whole}
    left = [i for i in items if i["id"] not in done]
    start, into, written = time.time(), 0, 0
    with out.open("a", encoding="utf-8") as file:
        if not done:
            file.write(json.dumps({"model": a.model, "trial": head["trial"]}) + "\n")
        for n, item in enumerate(left, 1):
            try:
                reply = ask(a.model, head["instructions"], json.dumps(item, ensure_ascii=False))
            except OSError as error:
                print("Ollama did not answer on this computer (%s). Is it running, and has it the model %s?" % (error, a.model), file=sys.stderr)
                return 1
            into, written = into + reply.get("prompt_eval_count", 0), written + reply.get("eval_count", 0)
            file.write(json.dumps({"id": item["id"], **answer(reply)}, ensure_ascii=False) + "\n")
            file.flush()
            if n % 25 == 0 or n == len(left):
                took = time.time() - start
                print("%d of %d done, %.1f seconds each, about %.1f hours left" % (len(items) - len(left) + n, len(items), took / n, (len(left) - n) * took / n / 3600), flush=True)
    if left:
        print("%d tokens in and %d out for each file on average." % (into // len(left), written // len(left)))
    print("The answers are in %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
