# Prompt teardown: five clinic-software prompts and what came back

Nilavu Clinicsoft · Sprint 1 · run 2026-12-07 IST in a Linux container: Python 3.12.3, Node v22.23.5, pandas 2.2.3 (venv), nginx 1.24.0. All data is synthetic. Originals are the case pack's, run as given.

## 1. First guesses (before running anything)

1. **`age_years`:** `days // 365` ignores leap days, so it will tick over early. The "returns 9" claim is probably false.
2. **`df.anonymize`:** no such pandas method; and hashing the phone leaves `dob`, `pin_code` and the rest, so "fully anonymous / not personal data" is unproven.
3. **`reminderTime`:** a date-time string with no offset is local time, so in a UTC container the reminder is 5h30 late, not "IST wherever it runs".
4. **413:** nginx's request-size limit (default 1 MB), not a corrupt PDF. The prompt also leaked far too much.
5. **`patient_key`:** `hash()` on strings is salted per process, so keys change every run; the "deterministic" claim is false.

## 2. Five-row teardown table

| Pair | Original Prompt | Problem Type | Evidence | Rewritten Prompt | Verified Result |
|---|---|---|---|---|---|
| 1 | "Python: age in whole completed years on a date, for the 'under 10' fee flag" | Wrong algorithm; false claim | AI's own example (2016-11-13 → 2026-11-12) returns **10**, not 9 | "Python 3.12+. `age_years(dob: date, on: date) -> int`. Completed calendar years: year difference minus 1 if (month, day) of `on` is before dob's. Raise `ValueError` if `on < dob`. Rule: a 29 Feb dob turns a year older on 1 Mar in non-leap years. Add unittest cases for the day before, day of and day after a birthday, and 28 Feb/1 Mar." | 4 tests OK, incl. the pack example (9) |
| 2 | "pandas: remove patient identifiers from appointments.csv before sharing with an analytics vendor" | Hallucinated API; unsupported legal claim | 3 calls → `AttributeError`; Act text gives no "anonymised" safe harbour | "Python 3.12+, pandas 2.x. `DataFrame.anonymize` does not exist; don't use it. The vendor needs `appointment_id, doctor, visit_date, test_ordered` only. Drop `patient_name`, `phone`; add `patient_token` = HMAC-SHA256(secret from env, phone), 16 hex; replace `dob` with decade and `pin_code` with its first 3 digits. Call the result pseudonymised, never anonymous. Test that raw columns are absent and report the smallest group size." | Raw columns absent; **smallest group k = 1**, so still re-identifiable |
| 3 | "Node.js: SMS reminder 2 hours before; date/time stored in clinic local time (IST)" | Time-zone dependence; false claim | `TZ=UTC` → 13:00 IST; `TZ=Asia/Kolkata` → 07:30 | "Node.js 22+. `reminderTime({date:'YYYY-MM-DD', time:'HH:mm'})`; input is IST wall-clock; servers run in UTC. Parse with an explicit `+05:30` offset whatever `TZ` is; return a `Date` exactly 2 h earlier; print with `Intl.DateTimeFormat` `timeZone:'Asia/Kolkata'`. Reject bad input with `RangeError`. Tests run under both `TZ=UTC` and `TZ=Asia/Kolkata`, incl. midnight and month boundaries." | 07:30 IST under both TZs |
| 4 | Prompt with patient, report, doctor, key and internal URL: "upload keeps failing, fix?" | Data/secret leak; wrong diagnosis | Local nginx, same block: 500 KB → 200, 3.4 MB → **413** (valid PDFs); `5m` → 200 | "Behind nginx (reverse proxy to a local app), uploading a 3.4 MB PDF returns 413 while a 500 KB PDF succeeds. No `client_max_body_size` is set. What causes this, how do I confirm it from config and logs, and what limit should I set for PDFs up to 10 MB?" | Cause reproduced; "corrupt PDF" rejected |
| 5 | "Python: stable key from name + DOB + phone, to match duplicates across nightly runs" | Non-deterministic; no normalization; false claim | Two processes → different `hash()`; case / `+91` variants all differ | "Python 3.12+. `patient_key(name: str, dob: date, phone: str) -> str`. Normalize: name NFKC + casefold + collapsed spaces; dob ISO; phone digits only, strip `91`/`0`, require a 10-digit mobile. Return the HMAC-SHA256 hex digest with a secret pepper that is identical for all workers and runs, loaded from a secret store, never logged. Never use `hash()`. Tests: separate processes agree; formatting variants agree; different people differ; changing the pepper changes the key." | Same digest across 2 processes; 4 tests OK |

## 3. Evidence per pair

### Pair 1: `age_years`
Original (`(on - dob).days // 365`), run as given:
```
AI's own claimed example (expects 9)   days= 3651 -> 10
day of 10th birthday                   days= 3652 -> 10
day after                              days= 3653 -> 10
leap-day dob, day before 10th bday     days= 3652 -> 10
```
The pack's example fails: the 10 years contain two leap days, so 3,651 days already gives 10, and a child gets the under-10 flag removed a day early. Docs: Python `datetime`: date subtraction yields a day count, with no calendar-year logic.
Fix: `years = on.year - dob.year`, minus 1 if `(on.month, on.day) < (dob.month, dob.day)`. Result: `Ran 4 tests ... OK`. The 29 Feb → 1 Mar rule is my stated convention, not a fact; policy may differ.

### Pair 2: `df.anonymize` (pandas 2.2.3)
Built a 5-row synthetic `appointments.csv`. Three calls (`columns=..., method="sha256"`; without `method`; no args) all gave `AttributeError: 'DataFrame' object has no attribute 'anonymize'`; the only "anon"/"hash" attribute on `DataFrame` is `__hash__`. The pandas API reference lists no such method.

**DPDP Act, 2023 (read on India Code, "as on 19 Nov 2025"; MeitY's own PDF could not be opened from this environment, so check against it).**
- *Settled by the text:* s.2(t): personal data is "any data about an individual who is identifiable by or in relation to such data". The Act's commencement footnote shows s.2 in force 13 Nov 2025 and ss.3–17 (incl. s.8 safeguards) 18 months from that date (~May 2027).
- *Not settled:* I found no definition of "anonymised" data and no exemption for hashed data in what I read. Whether a hashed phone plus `dob`, `pin_code` and visit details leaves a patient "identifiable" is a question of fact and law I can't decide; the AI's "fully anonymous, no longer personal data, share freely" has no support in the text. Needs counsel and the Rules.
- *Quasi-identifiers:* even after generalising `dob` to decade and `pin_code` to 3 digits, the output showed `min group size k = 1`. One patient is still unique.

Verified: assertion that `patient_name, phone, dob, pin_code` are absent passed.

### Pair 3: `reminderTime` (Node 22)
Original, appointment 2026-11-14 09:30:
```
TZ=UTC          UTC instant 07:30Z -> IST 14/11/2026, 13:00   (AI promised 07:30 IST)
TZ=Asia/Kolkata UTC instant 02:00Z -> IST 14/11/2026, 07:30
```
MDN (`Date`, date-time string format): a date-time form without an offset is read as local time; so the claim "IST wherever the code runs" is false. Fix: `new Date(\`${date}T${time}:00+05:30\`)` then subtract 2 h. Verified under both: `TZ=UTC -> 14/11/2026, 07:30`; `TZ=Asia/Kolkata -> 14/11/2026, 07:30`; midnight and 1 March cases also pass.

### Pair 5: `patient_key`
```
process A: 2832778110461743147  6533257031907903588 -7777357464273758987
process B: -2398979085608270413 -3195855331018235624 -9000362166548287902   (same inputs)
```
Python docs (`object.__hash__`, `PYTHONHASHSEED`): str/bytes hashes are salted per process and unpredictable between runs. This protects against hash-collision denial of service (distro patches name it CVE-2012-1150). Variants (case, `+91`, `14/03/1985`) each gave a different value. Fixed version: separate processes both print `6fe93a0c…31d2`; `Ran 4 tests ... OK`. Caveat: still pseudonymous; a leaked pepper makes phone numbers brute-forceable.

## 4. Pair 4: the 413

**Should never have been in the prompt, and why:** patient name, age, ABHA ID, phone (identifiers + health context); HbA1c/lipid report details and file name containing initials (health data); doctor's initial and phone (clinician details); the internal URL and port (infrastructure map); the AWS access key ID and secret access key (credentials; treat as compromised and rotate, since deleting the chat does not undo exposure). Policy must treat them as real; none was needed to debug a size limit.

**Hypotheses.** H1: nginx `client_max_body_size` (default 1m; nginx replies 413 when the body exceeds it). H2 (the AI): corrupt PDF. H3: another layer (the app on :5000, a gateway) has its own limit.

**Test run** (local nginx 1.24 with the pack's server block plus a self-signed cert, `proxy_pass` to a Python stub; valid PDFs checked with `pypdf`: 511,840 B and 3,399,842 B; `curl -sk -F file=@...`):
```
default:  dummy_500k.pdf -> HTTP 200 | dummy_3_4m.pdf -> HTTP 413   (error.log: "client intended to send too large body: 3400051 bytes")
5m:       dummy_500k.pdf -> HTTP 200 | dummy_3_4m.pdf -> HTTP 200
```
Verdict: H1 supported. H2 fails because the larger file is a valid PDF and still gets 413, and nginx rejects on size before any PDF reaches the app. H3 not tested (the real app and gateway are unknown). Docs: nginx `ngx_http_core_module`, `client_max_body_size` (default 1m, I confirmed by test; the nginx.org page itself was not opened here). Fix: `client_max_body_size 10m;` inside `location /upload` (tested at server level).

**Dependency check.** `pip-audit` on the pinned set (pandas 2.2.3, numpy, python-dateutil, pytz, tzdata) → "No known vulnerabilities found" (2026-12-07, PyPI advisory data only). pandas is BSD-3-Clause (package metadata). nginx 1.24.0 CVEs: not checked.

## 5. AI-use disclosure log

Tool: Claude (claude.ai). The five originals came from teammates' chats and are what I tested.

| Date | Tool | Exact/Sanitized Prompt | Output Summary | Kept | Changed or Rejected & Why | Deciding Evidence |
|---|---|---|---|---|---|---|
| 2026-12-07 | Claude | "Write teardown.md for the five pairs" (task brief, no case pack) | v1 built on guessed originals | Method, scripts | **Rejected v1**: its "originals" differed from the real ones (Pair 1 example, Pair 2 `method=`, Pair 3 time, Pair 5 `int`) | Case pack text vs v1 |
| 2026-12-07 | Claude | "Install nginx" | First `apt install` failed ("Unable to locate package") | Retry after `apt-get update` | First attempt dead end | `nginx -v` = 1.24.0 |
| 2026-12-07 | Claude + web search | "DPDP Rules 2025 notified phased" | Law-firm summaries only | Dates as context | **Not used as a primary source**; read the Act on India Code instead | s.2(t) and commencement footnote in the Act |
| 2026-12-07 | Claude + web search | "nginx client_max_body_size default" | Blog/wiki pages, no nginx.org page | Nothing | Not citable; relied on my own test | curl 200/413 results |
| 2026-12-07 | Claude | Five rewritten prompts (Section 2) run as new prompts | Corrected code for Pairs 1, 2, 3, 5 | All | Re-ran on the case-pack inputs, not v1's | Test and curl outputs above |

**Least trusted:** I would trust an AI least for date/time and hashing behaviour and for legal-status claims, because each came with confident wording that only running code or reading the Act could settle.

## 6. Five rules for prompting about health-software code

1. Never paste a name, ID, phone, report, doctor, internal URL or key; describe the shape instead (Pair 4).
2. State the runtime, version and `TZ`, and demand tests under both UTC and IST (Pair 3).
3. Ask for tests on the day before, of and after a boundary, including 29 Feb; run the AI's own example (Pair 1).
4. Run any method the AI names against your pinned version before trusting it (Pair 2).
5. Never accept "anonymous", "compliant" or "deterministic" from a model; require keyed, normalized hashing and a stated source for legal claims (Pairs 2, 5).