import httpx
import json
from app.research.signal_delivery import send_research_candidate, telegram_config

ENV = {"IMI_RESEARCH_ALERTS_ENABLED":"true","IMI_TELEGRAM_BOT_TOKEN":"test-token-not-real-1234567890123456789","IMI_TELEGRAM_CHAT_ID":"123456"}
CANDIDATE = {"symbol":"EURUSD","family":"SCALP","timeframe":"M5","snapshot_id":"snap-1","candidate_direction":"BUY","diagnostic_priority_score":0.55}

def test_alert_is_off_by_default():
 assert telegram_config({}) is None
 assert send_research_candidate(CANDIDATE,env={})["status"]=="DISABLED_BY_DEFAULT"

def test_telegram_alert_is_explicitly_research_only_and_never_contains_orders():
 captured={}
 def handler(request):
  captured["url"]=str(request.url)
  captured["payload"]=json.loads(request.content)
  return httpx.Response(200,json={"ok":True,"result":{"message_id":77}})
 client=httpx.Client(transport=httpx.MockTransport(handler))
 result=send_research_candidate(CANDIDATE,env=ENV,client=client)
 assert result["status"]=="DELIVERED_RESEARCH_ALERT"
 assert captured["url"].startswith("https://api.telegram.org/")
 assert "NOT A TRADING SIGNAL" in captured["payload"]["text"]
 assert "not probability" in captured["payload"]["text"].lower()
 assert "order" in captured["payload"]["text"].lower()
 assert "BUY" in captured["payload"]["text"]

def test_no_wait_or_invalid_candidate_is_sent():
 assert send_research_candidate(dict(CANDIDATE,candidate_direction="WAIT"),env=ENV)["status"]=="SKIPPED_NO_DIRECTIONAL_CANDIDATE"

def test_alert_config_requires_both_credentials():
 import pytest
 with pytest.raises(RuntimeError,match="requires bot token"):
  telegram_config({"IMI_RESEARCH_ALERTS_ENABLED":"true"})
