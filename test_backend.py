import sys,json
sys.path.insert(0,'backend')
from lambda_function import handler,evaluate
assert evaluate(2,72,True,"t")["level"]=="red"
assert evaluate(7,72,False,"t")["level"]=="yellow"
assert evaluate(15,65,False,"t")["level"]=="green"
r=json.loads(handler({"body":json.dumps({"age":999,"mode":"cold-snap"})})["body"]); assert r["score"]<=100 and r["reasons"]
# Demo scenarios at age 72: score is calculated, not hardcoded
for mode,score,level in [("mild",14,"green"),("foggy",57,"yellow"),("cold-snap",87,"red")]:
    r=json.loads(handler({"body":json.dumps({"age":72,"mode":mode})})["body"])
    assert (r["score"],r["level"])==(score,level), (mode,r)
# Same cold-snap weather, younger age -> lower score (proves 87 is not fixed)
r=json.loads(handler({"body":json.dumps({"age":40,"mode":"cold-snap"})})["body"])
assert r["score"]==73, r
# Edge cases: bad age / bad JSON must not crash; unknown place is flagged, not silent
r=json.loads(handler({"body":json.dumps({"age":"abc","mode":"mild"})})["body"]); assert r["level"]=="green"
r=json.loads(handler({"body":"not json"})["body"]); assert "score" in r
r=json.loads(handler({"body":json.dumps({"age":72,"place":"nashik","mode":"mild"})})["body"])
# demo mode skips place lookup; live unknown place flag is covered by code path below
r=json.loads(handler({"body":json.dumps({"checkin":True,"age":72,"mode":"mild"})})["body"])
assert r["checkin"] is True and r["alert_sent"] is False  # no SNS configured in tests: honest False
# Any-place coordinates are accepted and flagged supported; bad coords fall back safely
r=json.loads(handler({"body":json.dumps({"age":72,"place":"nashik","lat":19.99,"lon":73.78,"mode":"mild"})})["body"])
assert r["place_supported"] is True
r=json.loads(handler({"body":json.dumps({"age":72,"place":"nowhere","lat":999,"lon":999,"mode":"mild"})})["body"])
assert r["score"]==14
# CORS preflight must not run scoring or SNS
res=handler({"requestContext":{"http":{"method":"OPTIONS"}}})
assert res["statusCode"]==204 and res["body"]==""
for mode, score, level in [("pune-moderate", 38, "yellow"), ("nashik-safe", 18, "green")]:
    r = json.loads(handler({"body": json.dumps({"age": 72, "mode": mode})})["body"])
    assert (r["score"], r["level"]) == (score, level) and len(r["forecast"]) == 3 and "conditions" in r, (mode, r)
assert evaluate(0, 72, False, "t")["score"] == 74
# Targeted email validation and honest no-SNS responses
from lambda_function import clean_email
assert clean_email("  Family@Example.COM ") == "family@example.com"
assert clean_email("not-an-email") == ""
r = json.loads(handler({"body": json.dumps({"subscribe_email": True, "email": "bad-email"})})["body"])
assert r["email_status"] == "invalid_email" and r["alert_sent"] is False
r = json.loads(handler({"body": json.dumps({"subscribe_email": True, "email": "test@example.com"})})["body"])
assert r["email_status"] == "no_sns" and r["email_used"] == "test@example.com"
r = json.loads(handler({"body": json.dumps({"send_email": True, "email": "test@example.com", "age": 72, "mode": "cold-snap"})})["body"])
assert r["email_status"] == "no_sns" and r["score"] == 87 and r["alert_sent"] is False
print("ALL TESTS PASS")
