"""Offline exchange of fixed synthetic exercises only. Contains no network client."""
import argparse
import ast
import json
from pathlib import Path

from agent_queue import FIXTURES, fixture, read


def packet(provider, key):
    prompt = ("Fix the Python function. Return just Python source, no markdown.\n" + fixture(key))
    if provider == "gemini":
        return {"contents":[{"role":"user","parts":[{"text":prompt}]}]}
    if provider == "claude":
        return {"messages":[{"role":"user","content":prompt}],"max_tokens":250}
    raise ValueError("Unknown provider")


def score(provider, key, response):
    if provider == "gemini":
        source = response["candidates"][0]["content"]["parts"][0]["text"]
        usage = response.get("usageMetadata", {})
        counts = usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
    elif provider == "claude":
        source = response["content"][0]["text"]
        usage = response.get("usage", {})
        counts = usage.get("input_tokens"), usage.get("output_tokens")
    else:
        raise ValueError("Unknown provider")
    if not isinstance(source,str) or len(source)>2048:
        raise ValueError("Invalid reply")
    passed = ast.dump(ast.parse(source)) == ast.dump(ast.parse(fixture(key,True)))
    return dict(provider=provider, fixture=key, passed=passed, input_tokens=counts[0],
                output_tokens=counts[1], cost=None, provenance="offline import, provider not authenticated")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider",choices=["gemini","claude"])
    parser.add_argument("key",choices=list(FIXTURES))
    parser.add_argument("--response",type=Path)
    args = parser.parse_args()
    if args.response:
        result = score(args.provider,args.key,read(args.response))
        print(json.dumps(result))
        raise SystemExit(int(not result["passed"]))
    print(json.dumps(packet(args.provider,args.key)))
