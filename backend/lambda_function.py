import json, urllib.request, os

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
    if b.get("checkin"):
        r["checkin"] = True
        if os.environ.get("SNS_TOPIC_ARN"):
            try:
                import boto3
                boto3.client("sns").publish(
                    TopicArn=os.environ["SNS_TOPIC_ARN"],
                    Subject="Thand Suraksha: I am fine",
                    Message=f"Parent check-in: I am fine. Place {r['place_used']}, age {age}.")
                r["alert_sent"] = True
            except Exception:
                pass
    if b.get("alert") and os.environ.get("SNS_TOPIC_ARN"):
        try:
            import boto3
            boto3.client("sns").publish(
                TopicArn=os.environ["SNS_TOPIC_ARN"],
                Subject="Thand Suraksha alert",
                Message=f"Risk {r['score']}/100 {r['level']}. {r['advice_hi']}")
            r["alert_sent"] = True
        except Exception:
            pass
    headers["Content-Type"] = "application/json"
    return {"statusCode": 200, "headers": headers, "body": json.dumps(r)}
