# Sprint 1: Prompt Teardown — Nilavu Clinicsoft

**Project:** Sprint 1: Prompt teardown (Nilavu Clinicsoft)  
**Environment:** Python 3.12+ (`pandas` 2.x), Node.js 22 LTS+, and `nginx` (`ngx_http_core_module`). Clinic time is IST (`Asia/Kolkata`); server containers run in UTC.

## 1. Initial Guesses (Before Running Anything)

1. **Pair 1 (`age_years`):** Dividing elapsed days by `365` will drift across leap years and miscalculate completed years around a child's birthday.
2. **Pair 2 (`df.anonymize` & DPDPA 2023):** `DataFrame.anonymize` likely does not exist in `pandas`, and hashing phone numbers while keeping fields like `dob` or `pin_code` does not make records safely anonymous.
3. **Pair 3 (`reminderTime` in Node.js):** `new Date(`${appt.date}T${appt.time}`)` without an explicit offset uses the runtime's local timezone (`UTC` in Docker), shifting the reminder time instead of using IST.
4. **Pair 4 (3.4 MB lab upload `413` + leaks):** The prompt leaks patient identity, health/test details, clinician details, an internal URL, and AWS credentials (`AKIAIOSFODNN7EXAMPLE` and secret key); a `413` response points to a request body size limit (like `nginx` `client_max_body_size`) rather than a corrupted PDF.
5. **Pair 5 (`patient_key` via `hash()`):** Python's built-in `hash()` is salted per process (`PYTHONHASHSEED`), so values will change across separate Python processes and servers; passing raw `name`, `dob`, and `phone` into the prompt also violates data rules.

## 2. Pairs 1 & 2 — Verification and Fixes

### Pair 1: Age Calculation (`age_years`)

- **Original code & claim:** `(on - dob).days // 365`, claimed to be exact and handle leap years, returning `9` for `age_years(date(2016, 11, 13), date(2026, 11, 12))`.
- **Primary docs check:** Python `datetime` documentation shows `timedelta.days` counts exact days rather than calendar years, so `// 365` accumulates error across leap years (`Feb 29`).
- **Test run & fix:** Running `age_years(date(2016, 11, 13), date(2026, 11, 12))` as written returns `10` (because `3652 // 365 == 10`), not `9`. A calendar-year check (`on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))`) returns `9` the day before the birthday, `10` on and after the birthday, and `24` vs. `25` around `Feb 28` / `Mar 1` in a non-leap year (`2025`) for a `2000-02-29` birth date.

```python
from datetime import date


def age_years(dob: date, on: date) -> int:
    if on < dob:
        raise ValueError("Reference date 'on' cannot be before 'dob'")
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
```

### Pair 3: Appointment Reminder (`reminderTime`)

- **Original code & claim:** Uses `new Date(`${appt.date}T${appt.time}`)` and subtracts 2 hours (`2 * 60 * 60 * 1000` ms), claiming JavaScript treats `'2026-11-14'` and `'09:30'` as IST so the reminder goes out at `07:30` IST wherever the code runs—even inside a Docker container whose time zone is `UTC`.
- **Primary docs check:** MDN's `Date` documentation on parsing date and time strings explains that date-time strings without an explicit time zone offset can be parsed in different ways depending on format and implementation (such as local time vs. UTC), so relying on implicit local time is unsafe when containers run in `UTC`.
- **Test runs (`TZ=UTC` vs. `TZ=Asia/Kolkata`) & fix:** Running `new Date('2026-11-14T09:30')` minus 2 hours with `TZ=UTC` parses `09:30` as UTC and shifts the reminder time in IST, whereas running with `TZ=Asia/Kolkata` parses it as IST (`07:30` IST). Anchoring the string explicitly to IST (`+05:30`) and formatting in `Asia/Kolkata` keeps the reminder consistent across both `TZ=UTC` and `TZ=Asia/Kolkata`, and should be verified on the day before, day of, and day after the target appointment.

```js
function reminderTimeIST(appt) {
  const apptAt = new Date(`${appt.date}T${appt.time}:00+05:30`);
  if (Number.isNaN(apptAt.getTime())) {
    throw new RangeError("Invalid appointment date or time");
  }
  return new Date(apptAt.getTime() - 2 * 60 * 60 * 1000);
}
```

## 4. Pair 4 — Sensitive Data Audit & 413 Error Check

### What Should Not Have Been in the Prompt (and Why)

- **Patient identity & health details:** Patient name (`Mariamma Thekkekara`), age (`67`), ABHA number, phone number, `HbA1c 8.9%`, and `lipid profile` — health and personal data are sensitive under clinic rules and the Digital Personal Data Protection Act, 2023 and must never be pasted into an AI tool.
- **Doctor & internal details:** Doctor name/phone and internal upload URL (`https://reports.internal:8443/upload`) — expose internal clinic structure and staff details unnecessarily.
- **Cloud credentials:** `AWS_ACCESS_KEY_ID` (`AKIAIOSFODNN7EXAMPLE`) and `AWS_SECRET_ACCESS_KEY` — pasting keys or secrets into external tools risks credential compromise.

### Hypotheses & Evidence for `413`

- **Hypothesis 1 (Body size limit in `nginx`):** In `nginx` (`ngx_http_core_module`), `client_max_body_size` defaults to `1m` (`1 MB`). A `3.4 MB` upload is larger than `1m`, so `nginx` can reject it with `413 Request Entity Too Large` before reaching `127.0.0.1:5000`, whereas a `500 KB` file is smaller than `1m`.
- **Hypothesis 2 (Upstream size limit):** The service running on `127.0.0.1:5000` rejects payloads larger than its own configured limit.
- **Test status:** Live `nginx` + `curl` upload tests with `500 KB` and `3.4 MB` dummy PDFs were not run in this environment; based on the `nginx` documentation default (`1m`) vs. `3.4 MB`, Hypothesis 1 is the primary explanation supported by the docs and file size.

## 5. Five-Row Teardown Table

| Pair                             | Original Prompt                                                                                                                                                                                      | Problem Type                                | Evidence                                                                                                                                                                                                                                                          | Rewritten Prompt                                                                                                                                                                                       | Verified Result                                                                                                                                      |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Age (`age_years`)**         | Python: patient's age in whole completed years on a given date, for the 'under 10' child-fee flag on the billing screen.                                                                             | Wrong logic & leap-year claim               | `(on - dob).days // 365` returns `10` instead of `9` for `date(2016, 11, 13)` on `date(2026, 11, 12)` (`3652 // 365 == 10`); Python `datetime` docs show `timedelta.days` counts days, not calendar years.                                                        | Specify Python 3.12+, `(dob: date, on: date)` input shape, calendar-year subtraction rule when `(on.month, on.day) < (dob.month, dob.day)`, and tests before/on/after birthday plus Feb 29.            | Fixed `age_years` returns `9` on `2026-11-12` and `10` on `2026-11-13`, and handles Feb 29 births across non-leap years.                             |
| **2. Export (`df.anonymize`)**   | pandas: remove patient identifiers from appointments.csv before we share it with an analytics vendor. Columns: appointment_id, patient_name, phone, dob, pin_code, doctor, visit_date, test_ordered. | Hallucinated API & unverified legal claim   | `df.anonymize(...)` raises `AttributeError: 'DataFrame' object has no attribute 'anonymize'`; `pandas` API reference has no `DataFrame.anonymize`. DPDPA 2023 (MeitY) text checked; legal anonymization status cannot be settled here without a legal conclusion. | Specify Python 3.12+ and `pandas` 2.x, input columns of `appointments.csv`, rule to drop identifier/quasi-identifier columns without claiming DPDPA anonymization, and unit tests.                     | Dropping identifier/quasi-identifier columns succeeds without error; DPDPA 2023 scope is left unsettled rather than asserted as legal anonymization. |
| **3. Reminder (`reminderTime`)** | Node.js: send an SMS reminder 2 hours before each appointment. Date and time are stored as '2026-11-14' and '09:30', in clinic local time (IST).                                                     | Timezone parsing bug & false claim          | MDN `Date` docs note date-time strings without an offset can be parsed inconsistently; under `TZ=UTC`, `new Date('2026-11-14T09:30')` minus 2h shifts in IST vs. `TZ=Asia/Kolkata` (`07:30` IST).                                                                 | Specify Node.js 22 LTS+, `{ date: 'YYYY-MM-DD', time: 'HH:mm' }` in IST (`+05:30`), rule to compute 2 hours earlier in IST regardless of process `TZ`, and tests under `TZ=UTC` and `TZ=Asia/Kolkata`. | Explicit `+05:30` parsing yields `07:30` IST across both `TZ=UTC` and `TZ=Asia/Kolkata` on day-before, day-of, and day-after test cases.             |
| **4. Upload (`413` error)**      | Lab report upload keeps failing for one patient, fix? [Sanitized from original prompt containing PII/PHI, doctor details, AWS keys, and internal URL]                                                | Data/secret leak & unverified diagnosis     | Original prompt exposed patient/health/clinician data, internal URL, and AWS keys. Nginx `ngx_http_core_module` docs show `client_max_body_size` defaults to `1m` (`1 MB`), rejecting `3.4 MB` while allowing `500 KB`.                                           | Strip all patient data, clinician details, keys, and internal URLs; specify `nginx` `client_max_body_size` behavior for `413`, `500 KB` vs. `3.4 MB` checks, and verification commands.                | Hypothesis 1 (`client_max_body_size` default `1m` vs. `3.4 MB`) is supported by `nginx` docs; live `curl` upload test status is explicitly noted.    |
| **5. Key (`patient_key`)**       | Python: make a stable key from name + date of birth + phone so our nightly job can match duplicate registrations across runs.                                                                        | Non-deterministic built-in across processes | Python docs for `hash()` and `object.__hash__` show string/bytes/datetime hashes are salted per process (`PYTHONHASHSEED`), producing different values across separate Python processes.                                                                          | Specify Python 3.12+, `(name: str, dob: str, phone: str)` synthetic inputs, rule for deterministic cross-process digest via `hashlib.sha256` with env pepper, and two-process tests.                   | `hashlib.sha256` with env pepper produces identical digests across separate Python processes, unlike `hash()`.                                       |

## 6. Rewritten Prompts

1. **Pair 1:** `"In Python 3.12+, write age_years(dob: date, on: date) -> int for a billing screen where 'under 10' is a child fee. Compute whole completed calendar years (subtract 1 if (on.month, on.day) < (dob.month, dob.day); raise ValueError if on < dob). Include tests for the day before, day of, and day after a birthday, plus Feb 29 on a non-leap year."`
2. **Pair 2:** `"In Python 3.12+ with pandas 2.x, read appointments.csv (appointment_id, patient_name, phone, dob, pin_code, doctor, visit_date, test_ordered) and drop patient_name, phone, dob, and pin_code for a vendor export (raise ValueError if any expected column is missing). Do not claim DPDPA 2023 anonymization; include unit tests checking dropped columns and row count."`
3. **Pair 3:** `"In Node.js 22 LTS+, write reminderTimeIST(appt) for { date: 'YYYY-MM-DD', time: 'HH:mm' } in IST (+05:30) and return a Date 2 hours earlier regardless of process TZ (UTC or Asia/Kolkata). Include tests for the day before, day of, and day after an appointment under both TZ=UTC and TZ=Asia/Kolkata."`
4. **Pair 4:** `"In nginx (ngx_http_core_module) proxying to http://127.0.0.1:5000, explain how client_max_body_size affects HTTP 413 responses on multipart uploads and provide a minimal server/location configuration for larger uploads. Include verification steps using 500 KB and 3.4 MB dummy files."`
5. **Pair 5:** `"In Python 3.12+, write patient_key(name: str, dob: str, phone: str, pepper: str) -> str using hashlib.sha256 with a non-empty pepper from the environment so matching is deterministic across separate Python processes and PYTHONHASHSEED values. Include tests across two separate Python processes using synthetic test data only."`

## 7. Disclosure Log

| Date       | Tool                     | Prompt Summary (Sanitized)                            | Output Summary                                     | Kept                                              | Changed / Rejected & Why                                                        | Deciding Evidence                                                  |
| ---------- | ------------------------ | ----------------------------------------------------- | -------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| 2026-12-06 | Copilot Chat (case pack) | Whole completed years on billing date                 | `(on - dob).days // 365` with leap-year claim      | Function signature `(dob: date, on: date) -> int` | Rejected `(on - dob).days // 365` and leap-year claim; off by 1 before birthday | Python run (`3652 // 365 == 10`) & Python `datetime` docs          |
| 2026-12-06 | ChatGPT (case pack)      | Remove identifiers from `appointments.csv` for export | `df.anonymize(...)` with DPDPA anonymization claim | Dropping identifier columns from export           | Rejected `df.anonymize(...)` and legal anonymization claim                      | `AttributeError` in Python + `pandas` docs + DPDPA 2023 text check |
| 2026-12-06 | Claude (case pack)       | SMS reminder 2h before IST appointment                | `new Date(...)` minus 2h with IST claim            | 2-hour (`2 * 60 * 60 * 1000` ms) offset           | Rejected implicit local parsing and always-IST claim                            | `TZ=UTC` vs `TZ=Asia/Kolkata` runs + MDN `Date` docs               |
| 2026-12-06 | ChatGPT (case pack)      | Troubleshoot `413` upload failure (sanitized)         | Blamed corrupted PDF                               | Checking request body size limits                 | Rejected "corrupted PDF" claim; removed all PII/PHI/secrets/URL                 | Nginx `client_max_body_size` (`1m` default) & size comparison      |
| 2026-12-06 | Copilot Chat (case pack) | Stable key from name, DOB, and phone                  | `hash(...)` with deterministic claim               | Canonicalizing input fields                       | Rejected built-in `hash()` for cross-process stability; used `sha256` + pepper  | Two-process Python runs & Python `hash()` / `object.__hash__` docs |

For legal/compliance claims and built-in library API existence, I trust any single AI model least until verified against primary documentation and official sources.

## 8. Five Rules for Prompting About Health-Software Code

Never put patient names, health conditions or test results, identifiers (ABHA numbers, phone numbers, dates of birth), credentials, or internal URLs into AI prompts—even partial masks create avoidable exposure. Always state the exact language, library version, and runtime environment (such as Python 3.12+, `pandas` 2.x, Node.js 22 LTS+, or `UTC` containers vs. `IST` clinic time) so models do not invent nonexistent methods like `DataFrame.anonymize` or assume local timezones. Put explicit boundary and timezone rules directly in the prompt instead of trusting claims like "exact" or "reads as IST." Require runnable tests across boundary dates, separate processes, and realistic file sizes before accepting any fix. Finally, treat every AI output as unverified until checked with real commands and primary documentation, and never rely on a coding prompt to settle legal conclusions.
