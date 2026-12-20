# Thand Suraksha — Winter Hacks (Team 4 Daku)

- **Live App (HTTPS):** https://main.d1wsa2zqq2it2z.amplifyapp.com
- **Demo Video:** https://youtu.be/P5wAQ3DgVcE

### Judge 30-Second Test Guide
1. Open **Live App:** https://main.d1wsa2zqq2it2z.amplifyapp.com
2. Tap **Judge Demo Mode** → **Shirpur** (`87/100 RED`: Temp `+48`, Age `+14`, Fog `+25`)
3. Change **Age 72 → 40** → Tap **Check** (drops live to `73/100`)
4. Test **Pune** (`38 YELLOW`) & **Nashik** (`18 GREEN`), then switch to **Live Mode** (demo badge off)
- **AWS Region:** Asia Pacific (Sydney) `ap-southeast-2` — AWS Amplify Hosting (HTTPS), S3 static backup, HTTP API Gateway, Python 3.12 Lambda, Amazon SNS (family alerts & check-in), Monthly Budget Alert

Voice companion for ageing parents in winter. A parent asks in **Marathi, Hindi or English** —
"आज बाहेर जाऊ का?" — and gets one clear decision: 🟢 go out, 🟡 be careful, or 🔴 stay home,
with an explainable cold-risk score and spoken advice. Family can be alerted, and the parent can
send an "I am fine" check-in.

## Why
Elderly parents often step out on cold, foggy mornings without knowing the risk for *their* age.
Weather apps show numbers; Thand Suraksha gives one decision, in their language, by voice.

## How it works
- **Frontend:** single-file HTML/CSS/JavaScript (`frontend/index.html`), Marathi default,
  full Marathi/Hindi/English switching of screen text and spoken advice, How-to-Use tab with steps and an example in all three languages, Day/Night mode, A+ large-text toggle, large buttons for elderly users, subtle snowfall ambience (reduced-motion respected).
- **Voice:** browser Web Speech API (listen + speak). The spoken words are shown on screen.
- **Risk score (explainable, no black box):**
  `score = max(0,(10 - min_temp) x 6) + max(0,(age - 60) x 1.2) + (25 if dense fog)`, capped at 100.
  GREEN < 30, YELLOW 30-64, RED >= 65. Reasons are shown with points, e.g. cold-snap at age 72:
  temperature +48, age +14, fog +25 = **87 RED**. Change the age and the score changes.
- **Weather:** Open-Meteo live forecast for today plus a 3-day cold calendar (today/tomorrow/day after, each with its own risk score) (any place via Open-Meteo geocoding, with quick chips for Shirpur/Dhule/Nashik/Pune/Delhi).
  Dense fog = weather code 45/48, or humidity >= 88% with wind <= 10 km/h in the morning hours.
- **Backend:** Python AWS Lambda (`backend/lambda_function.py`) behind API Gateway.
  Optional Amazon SNS family alert / check-in when `SNS_TOPIC_ARN` is configured.
  Without SNS, the app says so honestly instead of claiming the family was informed.
- **Family safety:** SOS 112 call button, WhatsApp share of the result, last check-in time remembered on the phone, profile (place/age/language/theme/text size) saved locally.
- **Live conditions:** current temperature, wind, humidity and sunrise chips, plus an animated risk dial.
- **Judge demo tour:** one tap runs the cold-snap RED demo and switches to Night mode.
- **Demo modes (labelled, fixed weather inputs):** mild 12C, foggy 7C, cold-snap 2C —
  so judges can see GREEN, YELLOW and RED. The score is still calculated from the inputs.

## Architecture
```
Parent (phone browser, HTTPS)
  -> static frontend (AWS Amplify Hosting)
  -> API Gateway (POST /check)
  -> Lambda (Python): weather + risk score + reasons
  -> Open-Meteo (live weather)
  -> SNS (optional family alert / check-in)
```
The frontend also works standalone (browser-side weather + scoring) if the API URL is not set,
so the demo never depends on one network call.

## Run locally
Open `frontend/index.html` in a browser. For voice input, serve over HTTPS or localhost
(mobile browsers block the microphone on plain HTTP).
Backend tests: `python3 test_backend.py` -> `ALL TESTS PASS`

## Deploy on AWS (credits / free tier)
1. Set a budget alert first (e.g. Rs 500). No EC2, RDS or NAT Gateway.
2. Lambda: Python 3.12, handler `lambda_function.handler`, paste `backend/lambda_function.py`.
   Optional env vars: `SNS_TOPIC_ARN` for family alerts, `ALLOWED_ORIGIN` to restrict CORS to your frontend domain.
3. API Gateway: HTTP API, `POST /check` -> Lambda, CORS allow POST/OPTIONS.
   Add throttling; restrict CORS origin to your frontend domain after deploy.
4. Paste the API URL into `const API = "..."` in `frontend/index.html`.
5. Host the frontend on HTTPS: AWS Amplify Hosting. Plain S3 HTTP blocks the phone mic.
6. SNS (optional): create topic, subscribe family email/phone, confirm the subscription.

## Honest limitations
- Risk score is a heuristic estimate, **not medical advice** (stated in the app).
- Place search uses Open-Meteo geocoding; a place that cannot be found shows an error instead of silently using another town's weather.
- Family alert/check-in needs the SNS deploy; otherwise the app reports it as not sent.
- Voice quality depends on the phone/browser Marathi/Hindi speech support.

## Team
Team 4 Daku — Winter Hacks, 17-20 Dec 2026. [Pranav Chaudhari](https://github.com/Pranav-Chaudhari07) (Leader), [Vansh Ahire](https://github.com/Vansh-Ahire), [Pratik Nikwade](https://github.com/PratikNikwade), [Darshan Shinde](https://github.com/darshan-shinde-63).
