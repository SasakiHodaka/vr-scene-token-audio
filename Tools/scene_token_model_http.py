"""Use a configured chat-completions provider as the bounded support model command."""
import argparse
import math
import os
import sys
from time import perf_counter_ns
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from unity_observation_pipeline import encode, load_json
from scene_token_groq_quota import GroqQuota


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-120b"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_endpoint(url):
    endpoint = urlsplit(url)
    if (not endpoint.hostname or endpoint.username or endpoint.password or endpoint.fragment
        or (endpoint.scheme != "https" and
            (endpoint.scheme != "http" or endpoint.hostname not in ("127.0.0.1", "::1", "localhost")))):
        raise ValueError("Use an HTTPS endpoint or a local loopback endpoint")


def provider_options(url, model, token, *, groq_free_ledger=None, groq_wait=False, ollama=False):
    validate_endpoint(url)
    endpoint = urlsplit(url)
    if groq_wait and groq_free_ledger is None:
        raise ValueError("--groq-wait requires the Groq Free ledger")
    if groq_free_ledger is not None and ollama:
        raise ValueError("Choose either Groq Free or local Ollama")
    if groq_free_ledger is not None:
        if url != GROQ_URL or model != GROQ_MODEL:
            raise ValueError("The Groq Free ledger is only for the configured Groq GPT-OSS-120B endpoint")
        token = token.strip() if token is not None else None
        if not token:
            raise ValueError("SCENE_TOKEN_MODEL_API_KEY is required for Groq")
        if not token.isascii() or any(not 33 <= ord(character) <= 126 for character in token):
            raise ValueError("The Groq API key contains characters invalid in an Authorization header")
        return {"token": token, "quota": GroqQuota(groq_free_ledger, wait=groq_wait)}
    if endpoint.hostname == "api.groq.com":
        raise ValueError("Groq requires --groq-free-ledger after confirming the Free plan")
    if ollama:
        if endpoint.hostname not in {"127.0.0.1", "::1", "localhost"} or endpoint.path != "/v1/chat/completions":
            raise ValueError("Ollama requires a loopback /v1/chat/completions endpoint")
        return {"token": None, "ollama": True}
    return {"token": token}


def request_json(job, url, model, token=None, *, temperature=None, reasoning_effort=None,
                 max_completion_tokens=None, record_response=None, quota=None, ollama=False):
    validate_endpoint(url)
    hostname = urlsplit(url).hostname
    if hostname == "api.openai.com" and not token:
        raise ValueError("SCENE_TOKEN_MODEL_API_KEY is required for the OpenAI endpoint")
    if quota is not None and (url != GROQ_URL or model != GROQ_MODEL or ollama):
        raise ValueError("Groq Free only allows the configured endpoint and model")
    if hostname == "api.groq.com":
        if quota is None or not token:
            raise ValueError("Groq requires a Free quota ledger and SCENE_TOKEN_MODEL_API_KEY")
        reasoning_effort = reasoning_effort or "low"
        if reasoning_effort not in {"low", "medium", "high"}:
            raise ValueError("Groq GPT-OSS-120B accepts low, medium or high reasoning effort")
        max_completion_tokens = 512 if max_completion_tokens is None else max_completion_tokens
    if ollama:
        provider_options(url, model, None, ollama=True)
        token = None
        if reasoning_effort is not None:
            raise ValueError("Omit reasoning_effort for this Ollama profile")
    headers = {"Content-Type": "application/json"}
    if hostname == "api.groq.com":
        headers["User-Agent"] = "scene-token-research/1.0"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {"model": model, "messages": [
        {"role": "system", "content": job["instruction"]},
        {"role": "user", "content": encode({k: v for k, v in job.items() if k != "instruction"}).decode("utf8")},
    ], "response_format": {"type": "json_object"}}
    if quota is not None:
        body["include_reasoning"] = False
    if temperature is not None:
        if not math.isfinite(temperature) or not 0 <= temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        body["temperature"] = temperature
    if reasoning_effort is not None:
        body["reasoning_effort"] = reasoning_effort
    if max_completion_tokens is not None:
        if type(max_completion_tokens) is not int or max_completion_tokens < 1:
            raise ValueError("max_completion_tokens must be positive")
        body["max_tokens" if ollama else "max_completion_tokens"] = max_completion_tokens
    wire = encode(body)
    reserved = None
    quota_started = perf_counter_ns()
    if quota is not None:
        # Budget a conservative byte-based input estimate plus output and chat framing.
        reserved = quota.reserve(len(wire) + max_completion_tokens + 128)
    request_started = perf_counter_ns()
    try:
        with build_opener(NoRedirect()).open(Request(url, data=wire, headers=headers), timeout=12) as response:
            quota_headers = response.headers
            if quota is not None:
                quota.observe(quota_headers, response.status)
            response_wire = response.read(65537)
            response_received = perf_counter_ns()
            payload = load_json(response_wire)
            request_id = quota_headers.get("x-request-id")
    except HTTPError as error:
        if quota is not None:
            quota.observe(error.headers, error.code)
        if record_response is not None:
            record_response({"http_status": error.code, "retry_after": error.headers.get("Retry-After"),
                             "http_request_body_bytes": len(wire),
                             "quota_wait_ns": request_started - quota_started,
                             "request_elapsed_ns": perf_counter_ns() - request_started,
                             "rate_limits": rate_headers(error.headers)})
        raise
    if reserved is not None:
        quota.record_usage(reserved, (payload.get("usage") or {}).get("total_tokens"))
    choice = payload["choices"][0]
    if record_response is not None:
        record_response({"response_model": payload.get("model"), "request_id": request_id,
                         "http_request_body_bytes": len(wire), "http_response_body_bytes": len(response_wire),
                         "quota_wait_ns": request_started - quota_started,
                         "request_elapsed_ns": response_received - request_started,
                         "system_fingerprint": payload.get("system_fingerprint"),
                         "rate_limits": rate_headers(quota_headers),
                         "finish_reason": choice.get("finish_reason"), "usage": payload.get("usage"),
                         "response_text": choice["message"].get("content")})
    if choice.get("finish_reason") not in (None, "stop") or choice["message"].get("refusal"):
        raise ValueError("Model response was incomplete or refused")
    content = choice["message"].get("content")
    if not isinstance(content, str):
        raise ValueError("Model response did not contain JSON text")
    return load_json(content)


def rate_headers(headers):
    return {key: value for key, value in headers.items() if key.lower().startswith("x-ratelimit-")}


def invoke(job, url, model, token=None, **options):
    reply = request_json(job, url, model, token, **options)
    if not isinstance(reply, dict) or set(reply) != {"action"} or reply["action"] not in job["allowed_actions"]:
        raise ValueError("Provider returned an unsupported action")
    return reply


def probe_json(model):
    response = model({"instruction": "Return exactly the JSON object with one field status whose value is ok."})
    if response != {"status": "ok"}:
        raise ValueError("Model failed the JSON compatibility probe")
    return response


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--probe", action="store_true", help="Send a synthetic JSON request without using stdin")
    parser.add_argument("--groq-free-ledger", help="Share local usage reservations for the confirmed Free account")
    parser.add_argument("--ollama", action="store_true")
    args = parser.parse_args()
    try:
        options = provider_options(args.url, args.model, os.environ.get("SCENE_TOKEN_MODEL_API_KEY"),
                                   groq_free_ledger=args.groq_free_ledger, ollama=args.ollama)
    except ValueError as error:
        parser.error(str(error))
    if args.probe:
        result = probe_json(lambda job: request_json(job, args.url, args.model, **options))
    else:
        result = invoke(load_json(sys.stdin.buffer.read()), args.url, args.model, **options)
    sys.stdout.buffer.write(encode(result))
