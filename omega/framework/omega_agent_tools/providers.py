"""Explicit chat-only API adapters; never pretend to replace an agent's tools."""
from __future__ import annotations
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

@dataclass(frozen=True)
class Provider:
    url: str
    key_env: str | None
    default_model: str | None
    policy: str

PROVIDERS = {
    "openrouter": Provider("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", "openrouter/free", "free-model"),
    "gemini": Provider("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY", None, "account-dependent"),
    "groq": Provider("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", None, "account-dependent"),
    "cerebras": Provider("https://api.cerebras.ai/v1/chat/completions", "CEREBRAS_API_KEY", None, "account-dependent"),
    "cloudflare": Provider("https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions", "CLOUDFLARE_API_TOKEN", None, "account-dependent"),
    "ollama": Provider("http://127.0.0.1:11434/v1/chat/completions", None, None, "local"),
    "lmstudio": Provider("http://127.0.0.1:1234/v1/chat/completions", "LM_STUDIO_API_KEY", None, "local"),
}

class ProviderError(ValueError):
    pass

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def model_for(name, model, allow_billable=False):
    if name not in PROVIDERS:
        raise ProviderError("Unknown API")
    spec = PROVIDERS[name]
    model = model or spec.default_model
    if not model or not re.fullmatch(r"(?:@cf/[A-Za-z0-9][A-Za-z0-9_./-]{0,194}|[A-Za-z0-9][A-Za-z0-9_./:@#-]{0,199})", model):
        raise ProviderError("Select a valid model explicitly")
    if name == "cloudflare" and not re.fullmatch(r"@cf/[A-Za-z0-9][A-Za-z0-9_./-]{0,194}", model):
        raise ProviderError("Choose an explicit Workers AI @cf/ model; third-party unified billing is not supported")
    if name == "openrouter" and model != "openrouter/free" and not model.endswith(":free") and not allow_billable:
        raise ProviderError("Only explicit free OpenRouter models accepted without --allow-billable")
    if spec.policy == "account-dependent" and not allow_billable:
        raise ProviderError("Free quota/account billing cannot be verified; use --allow-billable after checking your plan")
    if spec.policy == "local" and model.lower().endswith(":cloud"):
        raise ProviderError("Cloud model is not supported through the local adapter")
    return model

def endpoint(name, *, required=True):
    spec=PROVIDERS[name]
    if name!="cloudflare":return spec.url
    account=os.environ.get("CLOUDFLARE_ACCOUNT_ID","")
    if not re.fullmatch(r"[0-9a-fA-F]{32}",account):
        if not required:return spec.url
        raise ProviderError("Set CLOUDFLARE_ACCOUNT_ID to the 32-character account ID")
    return spec.url.format(account_id=account)

def catalog():
    return {name: {"policy": spec.policy, "default_model": spec.default_model,
                   "credential_configured": bool(os.environ.get(spec.key_env)) if spec.key_env else None,
                   "endpoint": spec.url,**({"account_id_configured":bool(re.fullmatch(r"[0-9a-fA-F]{32}",os.environ.get("CLOUDFLARE_ACCOUNT_ID","")))} if name=="cloudflare" else {})} for name, spec in PROVIDERS.items()}

def query(name, model, task, *, timeout=90, max_tokens=1024, allow_billable=False, opener=None):
    model = model_for(name, model, allow_billable)
    if not task.strip() or len(task.encode("utf-8")) > 24000 or not 1 <= timeout <= 600 or not 1 <= max_tokens <= 8192:
        raise ProviderError("Invalid prompt, timeout, or token ceiling")
    spec = PROVIDERS[name]
    token = os.environ.get(spec.key_env) if spec.key_env else None
    if spec.policy != "local" and not token:
        raise ProviderError(f"Set {spec.key_env}; no credential value is logged")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps({"model":model, "messages":[
        {"role":"system","content":"You are a chat-only advisory assistant. You have no workspace tools; identify missing information and do not claim you executed changes."},
        {"role":"user","content":task}], "max_tokens":max_tokens, "stream":False}).encode()
    req = urllib.request.Request(endpoint(name), body, headers, method="POST")
    # No redirects; avoid routing local requests/credentials through environment proxies.
    opener = opener or urllib.request.build_opener(_NoRedirect(), urllib.request.ProxyHandler({}))
    start = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as response:
            data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ProviderError("API response too large")
        result = json.loads(data)
        choice = result["choices"][0]
        text = choice["message"]["content"]
        if choice.get("finish_reason") == "length":
            raise ProviderError("API response reached token ceiling")
        if not isinstance(text,str) or not text.strip():
            raise ProviderError("API returned no text")
        actual = result.get("model")
        usage = result.get("usage")
        usage = {k:v for k,v in usage.items() if k in {"prompt_tokens","completion_tokens","total_tokens"} and isinstance(v,int) and v >= 0} if isinstance(usage,dict) else {}
        return {"provider": name, "requested_model":model, "returned_model":actual if isinstance(actual,str) else None,
                "output":text, "usage":usage, "elapsed_ms":round((time.monotonic()-start)*1000),
                "capability":"advice-only"}
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"API HTTP {exc.code}; no automatic retry or provider switch") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ProviderError("API connection failed or timed out; outcome may be unknown; no automatic retry") from None
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise ProviderError("Unexpected API result envelope") from None


def opencode_config(name,model=None,allow_billable=False):
    """Generate a reviewable OpenCode V2 custom provider fragment, not an install."""
    model=model_for(name,model,allow_billable);spec=PROVIDERS[name]
    alias="omega-"+name
    provider={"name":"OMEGA "+name,"package":"@opencode/ai/providers/openai-compatible",
              "settings":{"baseURL":endpoint(name).removesuffix("/chat/completions")},
              "models":{"selected":{"name":model,"modelID":model}}}
    if spec.key_env:provider["env"]=[spec.key_env]
    return {"$schema":"https://opencode.ai/config.json","model":alias+"/selected",
            "providers":{alias:provider}}
