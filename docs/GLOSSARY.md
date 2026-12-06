# Glossary: the words the dashboard uses

The dashboard speaks the language of someone who prints and sells things, not of the software behind it. Every
screen in **Simple** mode (everyone's default) uses the plain word below, in English and in Hebrew alike; **Expert**
mode keeps the technical panels and their terms. A browser test (`web/e2e/jargon.spec.ts`) opens every Simple screen
in English and fails if a technical word slips back in.

| Technical term | We say | בעברית |
|---|---|---|
| plate (a sliced build plate) | **print** ("3 pieces per print") | **הדפסה** |
| sliced (3MF with G-code) | **ready to print** | **מוכן להדפסה** |
| unsliced / model-only 3MF | **needs preparing in Bambu Studio** | **צריך הכנה ב-Bambu Studio** |
| queue | **waiting list** | **רשימת המתנה** |
| job / unit | **piece** | **חלק** |
| telemetry | **live readings** (a printer's link: **printer connections**) | **קריאות חיות** |
| offline | **not connected** | **לא מחובר** |
| AMS / AMS Lite | **filament box (AMS)** | **קופסת הפילמנט (AMS)** |
| nozzle | **print head** | **ראש ההדפסה** |
| calibration | **printer check** | **בדיקת מדפסת** |
| HMS (Bambu's health codes) | **printer messages** | **הודעות מהמדפסת** |
| SKU | **product code** | **קוד מוצר** |
| QC | **quality check** | **בדיקת איכות** |
| maintenance | **care** | **טיפול** |
| hardware (tab) | **technical** (Expert only) | **טכני** |
| agent / service down | "*Printer connections*: not running" | "*חיבור המדפסות*: לא פועל" |
| Order Pipeline · Instant Catalog · Inventory · Finance | **Orders · Products · Filament · Money** | **הזמנות · מוצרים · פילמנט · כסף** |
| Live floor · System & Agents · Niches · Niche scorecard | **Live view · System health · Product groups · Business scorecard** | **צפייה חיה · תקינות המערכת · קבוצות מוצרים · כרטיס ביצועים** |

Words the guard rejects on Simple screens: MQTT, FTPS, telemetry, NATS, JetStream, DLQ, dead letter, agent, saga,
payload, webhook, firmware, protocol, Moonraker, G-code. They stay in Expert mode, the README, the developer docs and
the in-app guide's technical sections.

## For whoever writes a new screen

- Name things by what the person does or sees: "Put a spool on this printer", not "Load spool to AMS slot".
- A status is a sentence: "Printing · 45 % · done ≈ 14:30", "Not connected: check that it is on".
- A page has one primary button in its header; anything used less often goes under **More**.
- New text goes in `web/src/i18n/en.ts` and `he.ts` (or, for older screens, the `he/ui-*.json` dictionaries); server
  sentences go through `scripts/server_text.py`. `web/tests/hebrew.spec.ts` fails on English text without Hebrew.
