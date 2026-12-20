import json, urllib.request, os, re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

def clean_email(raw):
    if not raw or not isinstance(raw, str):
        return ""
    e = raw.strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e):
        return ""
    return e

def list_all_subs(sns, topic_arn):
    subs = []
    kwargs = {"TopicArn": topic_arn}
    while True:
        resp = sns.list_subscriptions_by_topic(**kwargs)
        subs.extend(resp.get("Subscriptions") or [])
        token = resp.get("NextToken")
        if not token:
            break
        kwargs["NextToken"] = token
    return subs

def scoped_policy(endpoint):
    return json.dumps({"target_email": [endpoint.strip().lower(), "broadcast"]})

def ensure_filter_policies(sns, subs):
    for s in subs:
        if s.get("Protocol") != "email":
            continue
        arn = s.get("SubscriptionArn") or ""
        ep = (s.get("Endpoint") or "").strip().lower()
        if not arn.startswith("arn:aws:sns:") or not ep:
            continue
        want = scoped_policy(ep)
        try:
            attrs = sns.get_subscription_attributes(SubscriptionArn=arn).get("Attributes") or {}
            cur_raw = attrs.get("FilterPolicy") or ""
            cur_ok = False
            if cur_raw:
                try:
                    cur = json.loads(cur_raw)
                    cur_ok = set(cur.get("target_email") or []) == {ep, "broadcast"}
                except Exception:
                    cur_ok = False
            if not cur_ok:
                sns.set_subscription_attributes(
                    SubscriptionArn=arn,
                    AttributeName="FilterPolicy",
                    AttributeValue=want,
                )
        except Exception:
            pass

def ensure_email_subscription(sns, topic_arn, target_email):
    subs = list_all_subs(sns, topic_arn)
    match = next(
        (s for s in subs if s.get("Protocol") == "email"
         and (s.get("Endpoint") or "").strip().lower() == target_email),
        None,
    )
    if not match:
        sns.subscribe(
            TopicArn=topic_arn,
            Protocol="email",
            Endpoint=target_email,
            Attributes={
                "FilterPolicy": scoped_policy(target_email),
                "FilterPolicyScope": "MessageAttributes",
            },
        )
        return "confirmation_sent", subs
    arn = match.get("SubscriptionArn") or ""
    if arn == "PendingConfirmation" or not arn.startswith("arn:aws:sns:"):
        return "pending_confirmation", subs
    return "confirmed", subs

def send_sns_message(topic_arn, subject, message, target_email=""):
    import boto3
    sns = boto3.client("sns")
    if target_email:
        status, subs = ensure_email_subscription(sns, topic_arn, target_email)
        if status != "confirmed":
            return False, status
        ensure_filter_policies(sns, subs)
        attr_val = target_email
    else:
        attr_val = "broadcast"
    sns.publish(
        TopicArn=topic_arn,
        Subject=subject[:100],
        Message=message,
        MessageAttributes={
            "target_email": {"DataType": "String", "StringValue": attr_val}
        },
    )
    return True, "sent"

PLACES = {
    "shirpur": (21.35, 74.88),
    "dhule": (20.90, 74.78),
    "pune": (18.52, 73.86),
    "delhi": (28.61, 77.21),
    "nashik": (19.99, 73.78),
}

DEMO = {
    "mild": (12.0, False, [12, 11, 13], {"temp": 13, "wind": 9, "humidity": 62, "sunrise": "07:02"}),
    "foggy": (7.0, True, [7, 6, 9], {"temp": 8, "wind": 5, "humidity": 94, "sunrise": "07:02"}),
    "cold-snap": (2.0, True, [2, 3, 6], {"temp": 3, "wind": 5, "humidity": 94, "sunrise": "07:02"}),
    "pune-moderate": (6.0, False, [6, 7, 10], {"temp": 7, "wind": 5, "humidity": 62, "sunrise": "07:02"}),
    "nashik-safe": (9.3, False, [9.3, 10, 12], {"temp": 10.3, "wind": 5, "humidity": 62, "sunrise": "07:02"}),
}

def evaluate(tmin, age, fog, source):
    reasons = []
    s = 0
    p = max(0, round((10 - tmin) * 6))
    s += p
    reasons.append(f"Min temp {tmin}°C (+{p})")
    p = max(0, round((age - 60) * 1.2))
    s += p
    reasons.append(f"Age {age} (+{p})")
    if fog:
        s += 25
        reasons.append("Dense fog (+25)")
    s = min(100, s)
    level = "red" if s >= 65 else "yellow" if s >= 30 else "green"
    advice = {
        "red": "Aaj ghar par raho. Bahut thand aur kohra hai, garam kapde pehno, dawai time par lo.",
        "yellow": "Savdhaan. Dhoop nikalne ke baad bahar jao, garam kapde zaroor pehno.",
        "green": "Aaj bahar ja sakte ho. Halki garam jacket pehen lo.",
    }[level]
    return {"score": s, "level": level, "reasons": reasons, "advice_hi": advice,
            "tmin": tmin, "fog": fog, "source": source}

def handler(event, ctx=None):
    method = (event.get("requestContext", {}).get("http", {}).get("method")
              or event.get("httpMethod") or "POST")
    headers = {
        "Access-Control-Allow-Origin": os.environ.get("ALLOWED_ORIGIN", "*"),
        "Access-Control-Allow-Methods": "POST,OPTIONS",
        "Access-Control-Allow-Headers": "content-type",
    }
    if method == "OPTIONS":
        return {"statusCode": 204, "headers": headers, "body": ""}
    try:
        b = json.loads(event.get("body") or "{}")
    except Exception:
        b = {}
    if not isinstance(b, dict):
        b = {}
    try:
        age = max(1, min(120, int(b.get("age") or 70)))
    except Exception:
        age = 70

    mode = b.get("mode")
    place = str(b.get("place") or "shirpur").lower()
    supported = place in PLACES

    if mode in DEMO:
        tmin, fog, fc_mins, conds = DEMO[mode]
        r = evaluate(tmin, age, fog, "demo:" + mode)
        r["forecast"] = [{"tmin": tm, "fog": (mode in ("foggy", "cold-snap") and i < 2)}
                         for i, tm in enumerate(fc_mins)]
        r["conditions"] = conds
    else:
        lat, lon = PLACES.get(place, PLACES["shirpur"])
        if b.get("lat") is not None and b.get("lon") is not None:
            try:
                blat, blon = float(b.get("lat")), float(b.get("lon"))
                if -90 <= blat <= 90 and -180 <= blon <= 180:
                    lat, lon, supported = blat, blon, True
            except Exception:
                pass
        tmin, fog, source = 6.0, False, "cache-fallback"
        d = None
        try:
            u = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                 "&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
                 "&daily=temperature_2m_min,weather_code,sunrise"
                 "&hourly=weather_code,relative_humidity_2m,wind_speed_10m"
                 "&forecast_days=3&timezone=Asia%2FKolkata")
            d = json.load(urllib.request.urlopen(u, timeout=8))
            raw_min = d["daily"]["temperature_2m_min"][0]
            tmin = raw_min if raw_min is not None else 6.0
            h = d["hourly"]
            codes = h.get("weather_code", [])[:12]
            hum = h.get("relative_humidity_2m", [])[:12]
            wind = h.get("wind_speed_10m", [])[:12]
            fog = any(c in (45, 48) for c in codes) or any(
                (hum[i] or 0) >= 88 and (wind[i] or 99) <= 10
                for i in range(min(len(hum), len(wind))))
            source = "live"
        except Exception:
            pass
        r = evaluate(tmin, age, fog, source)
        if d:
            try:
                cur = d.get("current") or {}
                r["conditions"] = {
                    "temp": cur.get("temperature_2m"),
                    "wind": cur.get("wind_speed_10m"),
                    "humidity": cur.get("relative_humidity_2m"),
                    "sunrise": ((d["daily"].get("sunrise") or [""])[0] or "")[11:16],
                }
                r["forecast"] = [
                    {"date": d["daily"]["time"][i],
                     "tmin": d["daily"]["temperature_2m_min"][i]
                             if d["daily"]["temperature_2m_min"][i] is not None else 6.0,
                     "fog": (d["daily"].get("weather_code") or [None] * 3)[i] in (45, 48)}
                    for i in range(min(3, len(d["daily"]["temperature_2m_min"])))]
            except Exception:
                r["forecast"] = []
        else:
            r["forecast"] = []

    r["alert_sent"] = False
    r["place_used"] = place
    r["place_supported"] = supported
    raw_email = b.get("email")
    target_email = clean_email(raw_email)
    if raw_email and not target_email:
        r["email_status"] = "invalid_email"
    elif target_email:
        r["email_used"] = target_email
    topic_arn = os.environ.get("SNS_TOPIC_ARN")

    if b.get("subscribe_email"):
        if not target_email:
            r["email_status"] = "invalid_email"
        elif not topic_arn:
            r["email_status"] = "no_sns"
        else:
            try:
                import boto3
                sns = boto3.client("sns")
                status, subs = ensure_email_subscription(sns, topic_arn, target_email)
                if status == "confirmed":
                    ensure_filter_policies(sns, subs)
                r["email_status"] = status
            except Exception as ex:
                r["email_status"] = "error"
                r["email_error"] = str(ex)[:120]

    if b.get("checkin"):
        r["checkin"] = True
        if raw_email and not target_email:
            r["email_status"] = "invalid_email"
        elif topic_arn:
            try:
                sent, st = send_sns_message(
                    topic_arn,
                    "Thand Suraksha: I am fine",
                    f"Parent check-in: I am fine. Place {r['place_used']}, age {age}.",
                    target_email,
                )
                r["alert_sent"] = sent
                r["email_status"] = st
            except Exception as ex:
                r["email_status"] = "error"
                r["email_error"] = str(ex)[:120]

    if b.get("alert") or b.get("send_email"):
        if raw_email and not target_email:
            r["email_status"] = "invalid_email"
        elif topic_arn:
            note = str(b.get("message") or "").strip()[:300]
            subj = "Thand Suraksha report" if b.get("send_email") else "Thand Suraksha alert"
            msg = f"Place: {r['place_used']}, Age: {age}, Min temp: {r['tmin']}C, Risk: {r['score']}/100 ({r['level'].upper()}).\n{r['advice_hi']}"
            if note:
                msg += f"\nNote: {note}"
            try:
                sent, st = send_sns_message(topic_arn, subj, msg, target_email)
                r["alert_sent"] = sent
                r["email_status"] = st
            except Exception as ex:
                r["email_status"] = "error"
                r["email_error"] = str(ex)[:120]
        elif b.get("send_email"):
            r["email_status"] = "no_sns"

    headers["Content-Type"] = "application/json"
    return {"statusCode": 200, "headers": headers, "body": json.dumps(r)}
