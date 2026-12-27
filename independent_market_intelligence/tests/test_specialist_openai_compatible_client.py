import json
import httpx
import pytest
from app.research.specialist_provider_client import SpecialistGatewayConfig, SpecialistGatewayContractError, request_specialist_review

ENV = {
 "IMI_SPECIALIST_GATEWAY_URL":"https://api.openai.com/v1",
 "IMI_SPECIALIST_GATEWAY_TOKEN":"test-key-not-real-0123456789abcdef0123456789",
 "IMI_SPECIALIST_GATEWAY_PROVIDER_ID":"openai",
 "IMI_SPECIALIST_GATEWAY_MODEL_ID":"gpt-4.1-mini",
 "IMI_SPECIALIST_GATEWAY_MODEL_VERSION":"gpt-4.1-mini",
 "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS":"api.openai.com",
 "IMI_APPROVED_SPECIALIST_PROVIDERS":"openai",
 "IMI_EXTERNAL_AI_COST_APPROVED":"true",
 "IMI_SPECIALIST_GATEWAY_PROTOCOL":"openai-compatible",
 "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL":"0.001",
}
MANIFEST = {
 "request_sha256":"a"*64,"snapshot_id":"snap-1","snapshot_sha256":"b"*64,
 "snapshot_timestamp":"2026-12-20T10:00:00+00:00","family":"SCALP","horizon":"SCALP",
 "evidence_refs":[{"kind":"MARKET_SNAPSHOT","reference":"snap-1","sha256":"b"*64}],
 "feature_bundle":{"raw_prices_included":False},
}

def test_openai_compatible_mode_builds_server_owned_contract():
 config=SpecialistGatewayConfig.from_env(ENV)
 captured={}
 def handler(request):
  captured["url"]=str(request.url)
  captured["payload"]=json.loads(request.content)
  return httpx.Response(200,json={"model":"untrusted","choices":[{"message":{"content":json.dumps({
   "assessment":"NEUTRAL","findings":["Features inconclusive."],"dissent":["No raw candles."],
   "assumptions":["Source integrity is operator attested."],"abstain_reason":None})}}]})
 client=httpx.Client(transport=httpx.MockTransport(handler))
 result=request_specialist_review("NEWS",MANIFEST,config=config,client=client)
 assert captured["url"]=="https://api.openai.com/v1/chat/completions"
 assert captured["payload"]["model"]=="gpt-4.1-mini"
 assert captured["payload"]["response_format"]=={"type":"json_object"}
 assert result["provider_id"]=="openai" and result["model_id"]=="gpt-4.1-mini"
 assert result["request_sha256"]==MANIFEST["request_sha256"]
 assert result["confidence"] is None and result["calibration_status"]=="UNCALIBRATED"
 assert result["cost_usd"]==0.001

def test_openai_compatible_mode_rejects_non_json_model_reply():
 config=SpecialistGatewayConfig.from_env(ENV)
 client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,json={"choices":[{"message":{"content":"not-json"}}]})))
 with pytest.raises(SpecialistGatewayContractError,match="must contain JSON"):
  request_specialist_review("NEWS",MANIFEST,config=config,client=client)

def test_openai_compatible_mode_requires_allowlisted_https_provider():
 with pytest.raises(Exception,match="not in"):
  SpecialistGatewayConfig.from_env(dict(ENV,IMI_APPROVED_SPECIALIST_PROVIDERS="other"))
 with pytest.raises(Exception,match="allowlist"):
  SpecialistGatewayConfig.from_env(dict(ENV,IMI_SPECIALIST_GATEWAY_URL="https://attacker.invalid/v1"))


def test_openai_compatible_gateway_retries_bounded_http_429(monkeypatch):
 config=SpecialistGatewayConfig.from_env(ENV)
 import app.research.specialist_provider_client as client_module
 monkeypatch.setattr(client_module.time, "sleep", lambda _seconds: None)
 calls={"count":0}
 def handler(request):
  calls["count"]+=1
  if calls["count"]==1:
   return httpx.Response(429,headers={"Retry-After":"0"},json={"error":"rate limited"})
  return httpx.Response(200,json={"choices":[{"message":{"content":json.dumps({
   "assessment":"NEUTRAL","findings":["Recovered after a transient rate limit."],
   "dissent":[],"assumptions":["Retry is not a quality guarantee."],
   "abstain_reason":None})}}]})
 client=httpx.Client(transport=httpx.MockTransport(handler))
 result=request_specialist_review("NEWS",MANIFEST,config=config,client=client)
 assert calls["count"]==2
 assert result["assessment"]=="NEUTRAL"


def test_openai_compatible_gateway_stops_after_three_http_429_responses(monkeypatch):
 config=SpecialistGatewayConfig.from_env(ENV)
 import app.research.specialist_provider_client as client_module
 monkeypatch.setattr(client_module.time, "sleep", lambda _seconds: None)
 calls={"count":0}
 def handler(request):
  calls["count"]+=1
  return httpx.Response(429,headers={"Retry-After":"0"},json={"error":"rate limited"})
 client=httpx.Client(transport=httpx.MockTransport(handler))
 with pytest.raises(SpecialistGatewayContractError,match="HTTP 429"):
  request_specialist_review("NEWS",MANIFEST,config=config,client=client)
 assert calls["count"]==3
