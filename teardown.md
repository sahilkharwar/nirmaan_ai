# Sprint 1: Prompt Teardown — Nilavu Clinicsoft

**Deliverable:** Prompt teardown, verification, rewritten prompts, disclosure log, and five rules for prompting about health-software code  
**Environment:** Python 3.12+ (`pandas` 2.x), Node.js 22 LTS+, and `nginx` (`ngx_http_core_module`). Clinic local time is IST (`Asia/Kolkata`, `UTC+05:30`); container runtimes use `UTC`.

---

## 1. Initial Guesses (Before Running Anything)

1. **Pair 1 (`age_years`):** Dividing elapsed days by `365` drifts across leap years and miscalculates whole completed years around birthday boundaries.
2. **Pair 2 (`df.anonymize` & DPDPA 2023):** `DataFrame.anonymize` likely does not exist in `pandas`, and keeping quasi-identifiers such as `dob` and `pin_code` does not guarantee safe anonymization under DPDPA 2023.
3. **Pair 3 (`reminderTime` in Node.js):** `new Date(`${appt.date}T${appt.time}`)` without an explicit offset uses the runtime's local timezone (`UTC` in Docker), shifting reminder times instead of locking to IST.
4. **Pair 4 (3.4 MB lab upload `413` + leaks):** The prompt leaks patient identity, clinical lab results, clinician details, an internal URL, and AWS credentials (`AKIAIOSFODNN7EXAMPLE` and secret key); HTTP `413` indicates a payload size limit (`nginx` `client_max_body_size`) rather than a corrupt PDF.
5. **Pair 5 (`patient_key` via `hash()`):** Built-in `hash()` is randomized per process (`PYTHONHASHSEED`), producing different keys across separate Python runs and servers; passing raw `name`, `dob`, and `phone` into a prompt also breaches clinic privacy rules.

---

## 2. Five-Row Teardown Table

| Pair | Original Prompt | Problem Type | Evidence | Rewritten Prompt | Verified Result |
| --- | --- | --- | --- | --- | --- |
| **1. Billing Age (`age_years`)** | Python: patient's age in whole completed years on a given date, for the 'under 10' child-fee flag on the billing screen. | Incorrect calendar logic & false leap-year claim | Running `(on - dob).days // 365` on `(date(2016, 11, 13), date(2026, 11, 12))` returns `10` instead of `9` (`3652 // 365 == 10`). Python `datetime` docs confirm `timedelta.days` counts exact days, not calendar years. | Specify Python 3.12+, `(dob: date, on: date)` input shape, calendar-year subtraction when `(on.month, on.day) < (dob.month, dob.day)`, and tests for day-before, day-of, day-after, and Feb 29 boundaries. | Corrected `age_years` returns `9` on `2026-11-12` and `10` on `2026-11-13`, and handles Feb 29 births across non-leap years (`24` on `2025-02-28`, `25` on `2025-03-01`). |
| **2. De-identifying Export (`df.anonymize`)** | pandas: remove patient identifiers from appointments.csv before we share it with an analytics vendor. Columns: appointment_id, patient_name, phone, dob, pin_code, doctor, visit_date, test_ordered. | Hallucinated API & unverified legal claim | Calling `df.anonymize(...)` raises `AttributeError: 'DataFrame' object has no attribute 'anonymize'`; `pandas` API reference has no `DataFrame.anonymize`. DPDPA 2023 (MeitY) text reviewed; statutory anonymization cannot be settled by a code snippet or self-authored legal conclusion. | Specify Python 3.12+ and `pandas` 2.x, exact input schema of `appointments.csv`, rule to drop identifier/quasi-identifier columns without claiming DPDPA anonymization, and unit tests. | Dropping `patient_name`, `phone`, `dob`, and `pin_code` runs cleanly across 5 rows; DPDPA 2023 compliance/anonymization scope is explicitly left unsettled. |
| **3. Reminder Time (`reminderTime`)** | Node.js: send an SMS reminder 2 hours before each appointment. Date and time are stored as '2026-11-14' and '09:30', in clinic local time (IST). | Timezone parsing bug & false platform claim | MDN `Date` docs note strings without an offset can parse inconsistently across environments. Under `TZ=UTC`, `new Date('2026-11-14T09:30')` minus 2h yields `13:00` IST instead of `07:30` IST; under `TZ=Asia/Kolkata`, it yields `07:30` IST. | Specify Node.js 22 LTS+, `{ date: 'YYYY-MM-DD', time: 'HH:mm' }` in IST (`+05:30`), rule to compute 2 hours earlier in IST regardless of process `TZ`, and tests under `TZ=UTC` and `TZ=Asia/Kolkata`. | Explicit `+05:30` parsing yields `07:30` IST (`02:00:00.000Z`) under both `TZ=UTC` and `TZ=Asia/Kolkata` across day-before, day-of, and day-after cases. |
| **4. Lab Upload (`413` error)** | Lab report upload keeps failing for one patient, fix? [Sanitized: original prompt leaked patient PII/PHI, doctor details, AWS keys, and internal URL] | Data/secret leak & unverified root cause | Prompt leaked patient/health/clinician data, internal URL, and AWS keys. Nginx `ngx_http_core_module` docs show `client_max_body_size` defaults to `1m` (`1 MB`), rejecting `3.4 MB` while permitting `500 KB`. | Remove all patient data, clinician details, credentials, and internal URLs; specify `nginx` `client_max_body_size` behavior for `413`, `500 KB` vs. `3.4 MB` checks, and verification commands. | Hypothesis 1 (`client_max_body_size` default `1m` exceeded by `3.4 MB` while allowing `500 KB`) is supported by `nginx` docs; live `curl` upload test status is explicitly noted. |
| **5. Stable Patient Key (`patient_key`)** | Python: make a stable key from name + date of birth + phone so our nightly job can match duplicate registrations across runs. | Non-deterministic built-in across processes | Python docs for `hash()` and `object.__hash__` state `str`/`bytes`/`datetime` hashes are salted per process (`PYTHONHASHSEED`). Two separate `python3` processes output different `hash(...)` values for identical inputs. | Specify Python 3.12+, `(name: str, dob: str, phone: str)` synthetic inputs, rule for deterministic cross-process digest via `hashlib.sha256` with env pepper, and two-process tests. | `hashlib.sha256` with env pepper outputs identical hex digests across separate Python processes and `PYTHONHASHSEED` values, unlike built-in `hash()`. |

---

## 3. Verification Runs, Primary Documentation Checks, and Fixes (Pairs 1, 2, 3, and 5)

### Pair 1: Age Calculation (`age_years`)
* **Primary documentation:** Python `datetime` docs (`datetime.date` and `datetime.timedelta`) confirm `timedelta.days` counts exact days rather than calendar years, causing leap-year drift when using `// 365`.
* **Fixed code (`pair1_age.py`):**
```python
from datetime import date


def age_years(dob: date, on: date) -> int:
    if on < dob:
        raise ValueError("Reference date 'on' cannot precede 'dob'")
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
```
* **Command & terminal output (5 test inputs including AI claimed case & leap-day boundaries):**
```text
$ python3 pair1_age.py
AI claimed example (2016-11-13 on 2026-11-12): buggy=10 | fixed=9 (expected=9)
10th birthday exact (2016-11-13 on 2026-11-13): buggy=10 | fixed=10 (expected=10)
Day after 10th birthday (2016-11-13 on 2026-11-14): buggy=10 | fixed=10 (expected=10)
Leap baby Feb 29, 2000 on Feb 28, 2025: buggy=25 | fixed=24 (expected=24)
Leap baby Feb 29, 2000 on Mar 1, 2025: buggy=25 | fixed=25 (expected=25)
```

### Pair 2: `pandas` Export (`appointments.csv`)
* **Synthetic 5-row `appointments.csv`:**
```csv
appointment_id,patient_name,phone,dob,pin_code,doctor,visit_date,test_ordered
APT-101,Ananya Nair,9847011101,1992-04-18,682001,Dr. Menon,2026-11-02,CBC
APT-102,Rohan Pillai,9847011102,1985-09-23,682016,Dr. Kurian,2026-11-03,Lipid Panel
APT-103,Meera Thomas,9847011103,2001-01-12,682024,Dr. Menon,2026-11-04,HbA1c
APT-104,Karthik Varma,9847011104,1978-12-05,682011,Dr. Nair,2026-11-05,Thyroid Profile
APT-105,Divya Krishnan,9847011105,1995-07-30,682005,Dr. Kurian,2026-11-06,Urinalysis
```
* **Primary docs & DPDPA 2023 scope check:** The `pandas` API reference contains no `DataFrame.anonymize` method (`AttributeError: 'DataFrame' object has no attribute 'anonymize'`). Regarding the Digital Personal Data Protection Act, 2023 (from MeitY), the statutory text governs personal data definitions and applicability; what can be settled technically is removing direct/quasi-identifiers from the CSV, whereas legal anonymization and statutory compliance cannot be settled here and no legal conclusion is written.
* **Fixed code (`pair2_export.py`):**
```python
import pandas as pd

DROP_COLS = ["patient_name", "phone", "dob", "pin_code"]


def prepare_vendor_export(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in DROP_COLS if c not in df.columns]
    if missing:
        raise KeyError(f"Missing required columns: {missing}")
    return df.drop(columns=DROP_COLS)
```
* **Command & terminal output:**
```text
$ python3 -c "import pandas as pd; pd.read_csv('appointments.csv').anonymize(columns=['patient_name', 'phone'])"
AttributeError: 'DataFrame' object has no attribute 'anonymize'

$ python3 pair2_export.py
Output columns: ['appointment_id', 'doctor', 'visit_date', 'test_ordered']
Output rows: 5
```

### Pair 3: Appointment Reminder Time (`reminderTime`)
* **Primary documentation:** MDN `Date` documentation on parsing date-time strings notes that strings without an explicit timezone offset can be parsed inconsistently across environments (local time vs. UTC), breaking when containers run in `UTC`.
* **Fixed code (`pair3_reminder.js`):**
```js
function reminderTimeIST(appt) {
  const apptAt = new Date(`${appt.date}T${appt.time}:00+05:30`);
  if (Number.isNaN(apptAt.getTime())) {
    throw new RangeError("Invalid appointment date or time");
  }
  return new Date(apptAt.getTime() - 2 * 60 * 60 * 1000);
}
```
* **Commands & outputs across `TZ=UTC` and `TZ=Asia/Kolkata` (day before, day of, day after):**
```text
$ TZ=UTC node pair3_reminder.js
2026-11-13 09:30 -> buggy_IST=2026-11-13, 13:00:00 | fixed_IST=2026-11-13, 07:30:00
2026-11-14 09:30 -> buggy_IST=2026-11-14, 13:00:00 | fixed_IST=2026-11-14, 07:30:00
2026-11-15 09:30 -> buggy_IST=2026-11-15, 13:00:00 | fixed_IST=2026-11-15, 07:30:00

$ TZ=Asia/Kolkata node pair3_reminder.js
2026-11-13 09:30 -> buggy_IST=2026-11-13, 07:30:00 | fixed_IST=2026-11-13, 07:30:00
2026-11-14 09:30 -> buggy_IST=2026-11-14, 07:30:00 | fixed_IST=2026-11-14, 07:30:00
2026-11-15 09:30 -> buggy_IST=2026-11-15, 07:30:00 | fixed_IST=2026-11-15, 07:30:00
```

### Pair 5: Patient Key Across Processes (`patient_key`)
* **Primary documentation:** Python documentation for `hash()` and `object.__hash__` states that `str`, `bytes`, and `datetime` hashes are salted with an unpredictable per-process seed (`PYTHONHASHSEED`), making `hash()` non-deterministic across processes.
* **Fixed code (`pair5_key.py`):**
```python
import hashlib
import os


def patient_key(name: str, dob: str, phone: str, pepper: str | None = None) -> str:
    secret = pepper or os.environ.get("PATIENT_KEY_PEPPER", "")
    if not secret:
        raise ValueError("PATIENT_KEY_PEPPER must be set")
    canonical = f"{name.strip()}|{dob.strip()}|{phone.strip()}"
    return hashlib.sha256(f"{secret}:{canonical}".encode("utf-8")).hexdigest()
```
* **Two-process commands & outputs:**
```text
$ python3 pair5_orig.py  # Process 1
PID=61:
  Ananya Nair -> -4253045175034301022
  Rohan Pillai -> -4377802535374310451
  Meera Thomas -> 9010832915221857364

$ python3 pair5_orig.py  # Process 2
PID=62:
  Ananya Nair -> 6036804663576692655
  Rohan Pillai -> 1467208079090496271
  Meera Thomas -> -3967340856005090688

$ PATIENT_KEY_PEPPER="nilavu-test-pepper" python3 pair5_key.py  # Process 1
PID=63:
  Ananya Nair -> 80490e5dcf58eaa6412d3dafe1a2fe7f5fac3c20d9ef82587614c259eb4e9ddb
  Rohan Pillai -> 1593df56be842fab257ea87df1e9cf0c61f013a3565b310813ba0e46781a19df
  Meera Thomas -> 350efaaafda32118d8c0116d57722d1f50e43988c29f508464f0337d056f79d7

$ PATIENT_KEY_PEPPER="nilavu-test-pepper" python3 pair5_key.py  # Process 2
PID=64:
  Ananya Nair -> 80490e5dcf58eaa6412d3dafe1a2fe7f5fac3c20d9ef82587614c259eb4e9ddb
  Rohan Pillai -> 1593df56be842fab257ea87df1e9cf0c61f013a3565b310813ba0e46781a19df
  Meera Thomas -> 350efaaafda32118d8c0116d57722d1f50e43988c29f508464f0337d056f79d7
```

---

## 4. Pair 4 — Sensitive Data Audit & 413 Error Investigation

* **Every piece of data and credential that should never have been in the prompt (and why):**
  * **Patient name (`Mariamma Thekkekara`) & age (`67`):** Directly identifies a patient and exposes demographic details.
  * **ABHA number (`91-XXXX-XXXX-2231`) & patient phone (`94 XXXXXX18`):** Government health ID and personal contact identifiers (partial masking still leaks trailing digits and aids re-identification).
  * **Clinical lab results (`HbA1c 8.9%`, `lipid profile`):** Sensitive medical/health data protected under clinic policy and DPDP rules.
  * **Ordering clinician (`Dr K`) & doctor phone (`98 XXXXXX05`):** Exposes healthcare personnel identity and contact numbers.
  * **Cloud credentials (`AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE`, `AWS_SECRET_ACCESS_KEY`) & internal URL (`https://reports.internal:8443/upload`):** Leaking secrets and internal infrastructure endpoints to external chatbots risks unauthorized access and reconnaissance.
* **Hypotheses & evidence for HTTP `413`:**
  * **Hypothesis 1 (`nginx` `client_max_body_size` default):** Per `nginx` `ngx_http_core_module` documentation, `client_max_body_size` defaults to `1m` (`1 MB`). A `3.4 MB` PDF exceeds `1m` and triggers `413 Request Entity Too Large` at the reverse proxy before reaching `127.0.0.1:5000`, whereas a `500 KB` (`0.5 MB`) PDF is below `1m`.
  * **Hypothesis 2 (Upstream application body limit):** The upstream upload handler on `127.0.0.1:5000` enforces its own smaller request size limit.
  * **Config, commands, & test status:**
    ```nginx
    server {
        listen 8443 ssl;
        server_name reports.internal;
        # Default client_max_body_size is 1m; set e.g. client_max_body_size 10m; to permit 3.4 MB uploads
        location /upload {
            proxy_pass http://127.0.0.1:5000;
        }
    }
    ```
    *Note:* Live `curl` upload tests against a local `nginx` instance with `500 KB` and `3.4 MB` dummy PDFs were not run in this environment; comparing `nginx`'s documented `1m` default against `3.4 MB > 1 MB` and `500 KB < 1 MB` supports Hypothesis 1.

---

## 5. Rewritten Prompts (All Five Pairs)

1. **Pair 1:** `"In Python 3.12+, write age_years(dob: date, on: date) -> int for a billing screen where 'under 10' triggers a child fee. Compute whole completed calendar years (subtract 1 if (on.month, on.day) < (dob.month, dob.day); raise ValueError if on < dob). Include unit tests for the day before, day of, and day after a birthday, plus Feb 29 in a non-leap year."`
2. **Pair 2:** `"In Python 3.12+ with pandas 2.x, read appointments.csv (columns: appointment_id, patient_name, phone, dob, pin_code, doctor, visit_date, test_ordered) and return a DataFrame with patient_name, phone, dob, and pin_code dropped (raising KeyError if expected columns are missing). Do not assert DPDPA 2023 anonymization; include unit tests verifying dropped columns and row count."`
3. **Pair 3:** `"In Node.js 22 LTS+, write reminderTimeIST(appt) where appt is { date: 'YYYY-MM-DD', time: 'HH:mm' } in clinic local time Asia/Kolkata (+05:30), returning a Date 2 hours earlier regardless of process TZ (UTC or Asia/Kolkata). Include tests for the day before, day of, and day after an appointment under both TZ=UTC and TZ=Asia/Kolkata."`
4. **Pair 4:** `"In nginx (ngx_http_core_module) proxying multipart uploads to http://127.0.0.1:5000, explain how client_max_body_size causes HTTP 413 responses for multi-megabyte files vs. sub-megabyte files and provide a minimal server/location configuration allowing larger uploads. Include curl verification steps using 500 KB and 3.4 MB dummy files."`
5. **Pair 5:** `"In Python 3.12+, write patient_key(name: str, dob: str, phone: str, pepper: str) -> str using hashlib.sha256 with a non-empty pepper from the environment so matching is deterministic across separate Python processes and PYTHONHASHSEED values. Include tests across two separate Python processes using synthetic test data only."`

---

## 6. Disclosure Log

| Date | Tool | Prompt Summary (Sanitized) | Output Summary | Kept | Changed / Rejected & Why | Deciding Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-06 | Copilot Chat (case pack) | Whole completed years on billing date | `(on - dob).days // 365` + leap claim | `(dob: date, on: date) -> int` signature | Rejected `// 365` and leap-year claim; off by 1 before birthday | Local Python run (`3652 // 365 == 10`) & Python `datetime` docs |
| 2026-12-06 | ChatGPT (case pack) | Remove identifiers from `appointments.csv` | `df.anonymize(...)` + DPDPA claim | Dropping identifier columns | Rejected `df.anonymize(...)` and legal anonymization claim | `AttributeError` in Python + `pandas` docs + DPDPA 2023 text |
| 2026-12-06 | Claude (case pack) | SMS reminder 2h before IST appointment | `new Date(...)` - 2h + IST claim | 2-hour offset subtraction | Rejected implicit local parsing and always-IST claim | `TZ=UTC` vs `TZ=Asia/Kolkata` runs + MDN `Date` docs |
| 2026-12-06 | ChatGPT (case pack) | Diagnose `413` upload error (sanitized) | Blamed corrupted PDF | Investigating proxy body limits | Rejected corrupted PDF claim; removed all PII/PHI/secrets/URL | Nginx `client_max_body_size` (`1m` default) & file sizes |
| 2026-12-06 | Copilot Chat (case pack) | Stable key from name, DOB, phone | `hash(...)` + deterministic claim | Canonicalizing input fields | Rejected built-in `hash()` across processes; used `sha256` + pepper | Two-process Python runs & Python `hash()` / `object.__hash__` docs |

**Least-trusted tool note:** For legal/compliance assertions and unverified library API or version claims, I trust any single AI model least until verified against primary documentation and official sources.

---

## Five Rules for Prompting About Health-Software Code

Never put patient names, health conditions or lab results, identifiers (ABHA numbers, phone numbers, dates of birth), credentials, or internal URLs into AI prompts—even partial masks create avoidable exposure. Always state the exact language, library version, and runtime environment (such as Python 3.12+, `pandas` 2.x, Node.js 22 LTS+, or `UTC` containers vs. `IST` clinic time) so models do not invent nonexistent methods like `DataFrame.anonymize` or assume local timezones. Put explicit boundary and timezone rules directly in the prompt instead of trusting claims like "exact" or "reads as IST." Require runnable tests across boundary dates, separate processes, and realistic file sizes before accepting any fix. Finally, treat every AI output as unverified until checked with real commands and primary documentation, and never rely on a coding prompt to settle legal conclusions.
