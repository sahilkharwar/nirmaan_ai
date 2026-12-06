# Prompt Teardown: Five Clinic-Software Prompts and What Came Back

## 1. Teardown Summary Table (All 5 Pairs)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **1 (`age_years`)** | Compute a patient's age in whole completed years on a given date for the "under 10" child-fee billing flag. | Dividing elapsed days by `365` (`(on - dob).days // 365`) drifts across leap years and before birthdays, making the child-fee flag flip a day early (`10` instead of `9` on `2026-11-12` for a `2016-11-13` birth and on `2026-02-28` for a `2016-02-29` birth). | Compute whole completed years using calendar-year arithmetic (`on.year - dob.year - (1 if (on.month, on.day) < (dob.month, dob.day) else 0)`), reject `on < dob` with `ValueError`, and verify day-before-birthday and leap-day cases. | Returns `9`, `9`, and `10` for `(2016-11-13, 2026-11-12)`, `(2016-02-29, 2026-02-28)`, and `(2016-02-29, 2026-03-01)`; all unit checks pass. |
| **2 (`df.anonymize`)** | Remove patient identifiers from `appointments.csv` (`appointment_id`, `patient_name`, `phone`, `dob`, `pin_code`, `doctor`, `visit_date`, `test_ordered`) before sharing with an analytics vendor. | `df.anonymize()` does not exist in `pandas` (`AttributeError`), the prompt invites an unverified "DPDPA 2023 compliant" claim, and keeping `dob` + `pin_code` together still creates re-identification risk as quasi-identifiers even if `patient_name` and `phone` are dropped. | Write `anonymize_appointments(df)` using real `pandas` operations: drop `patient_name` and `phone`, generalize `dob` to `dob_year` (`YYYY`) and `pin_code` to `pin_code_prefix3` (first 3 digits), deterministically hash `appointment_id` with a salt, keep `doctor`, `visit_date`, and `test_ordered`, and omit unverified legal compliance claims. | `appointment_id` hashed deterministically with a salt; raw `dob` and `pin_code` removed and generalized to `dob_year` and `pin_code_prefix3`; output columns `['appointment_id', 'dob_year', 'pin_code_prefix3', 'doctor', 'visit_date', 'test_ordered']` verified on sample data with no PII or compliance claims in code. |
| **3 (`reminderTime`)** | Compute an SMS reminder time two hours before a clinic appointment in IST. | Naive datetime parsing relies on the process's `TZ` environment variable instead of anchoring to `IST` (`+05:30`); under `TZ=UTC`, `'2026-11-14 09:30'` is treated as `09:30 UTC` and subtracting 2 hours yields `07:30 UTC` (`13:00:00 +0530` IST—5.5 hours late and after the appointment). | Parse the input string explicitly as `IST` (`ZoneInfo('Asia/Kolkata')`) without relying on the system `TZ` variable, subtract 2 hours, format with the `+0530` offset, and test under both `TZ=UTC` and `TZ=Asia/Kolkata`. | Both `TZ=UTC` and `TZ=Asia/Kolkata` return `'2026-11-14 07:30:00 +0530'` for input `'2026-11-14 09:30'`; unit tests pass in both environments. |
| **4 (Lab upload `413`)** | Multipart upload handler for lab reports through a reverse proxy to an internal endpoint. | Original prompt exposed sensitive patient details (name, age, ABHA number, phone), clinical lab results (`HbA1c`, lipid profile), clinician details, an internal URL (`reports.internal:8443`), and AWS credentials (`AKIA...`), while leaving HTTP `413` handling and size logging underspecified. | Write `upload_lab_report(file_path, upload_url, timeout_sec=30)` using `requests.post()` with multipart upload, handle HTTP `413` Payload Too Large by logging file size and server body limit, raise `ValueError` for missing files, use only synthetic test data, and forbid patient, doctor, internal URL, or AWS credential details. | Synthetic 5 MB (`5242880` bytes) file against a 1 MB mock server returns HTTP `413` and logs the file size (`5242880` bytes / `5.00 MB`) and limit (`1048576 bytes (1 MB)`) with no real PII, credentials, or internal URLs in code. |
| **5 (`patient_key`)** | Generate a lookup key from patient name, DOB, and phone to spot duplicate registrations across runs. | Built-in `hash()` is salted per process via `PYTHONHASHSEED` (producing three different keys across three runs of the same input) and lacked input normalization, so case, whitespace, and phone/country-code differences (`+91`, spaces) generated three different keys and missed duplicates. | Normalize name (trimmed, collapsed whitespace, lowercased) and phone (digits only, stripping country code `91` to 10 digits), compute a deterministic hex digest via `hmac.new` with SHA-256 and a secret pepper instead of `hash()`, document pepper consistency/secrecy, and test equivalent inputs. | All three equivalent inputs return the identical SHA-256 HMAC digest (`5bbb17b1e040e8299a6a40352ef4f8a1cf264f7e7459e1e0ef2768e2b333c173`) and passed unit tests across runs. |

---

## 2. Detailed Pair-by-Pair Walkthrough

### Pair 1 (`age_years`)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **1 (`age_years`)** | Compute a patient's age in whole completed years on a given date for the "under 10" child-fee billing flag. | Dividing elapsed days by `365` (`(on - dob).days // 365`) drifts across leap years and before birthdays, making the child-fee flag flip a day early (`10` instead of `9` on `2026-11-12` for a `2016-11-13` birth and on `2026-02-28` for a `2016-02-29` birth). | Compute whole completed years using calendar-year arithmetic (`on.year - dob.year - (1 if (on.month, on.day) < (dob.month, dob.day) else 0)`), reject `on < dob` with `ValueError`, and verify day-before-birthday and leap-day cases. | Returns `9`, `9`, and `10` for `(2016-11-13, 2026-11-12)`, `(2016-02-29, 2026-02-28)`, and `(2016-02-29, 2026-03-01)`; all unit checks pass. |

**Why it was problematic:** Asking for a patient's age in whole completed years on a given date for the "under 10" child-fee flag without stating calendar-month/day rules or leap-year behavior lets the model use `(on - dob).days // 365`. Dividing elapsed days by `365` drifts across leap years and before birthdays, making the billing flag flip a day early and charging child fees incorrectly.

**Corrected code:**

```python
from datetime import date


def age_years(dob: date, on: date) -> int:
    if on < dob:
        raise ValueError("Reference date 'on' cannot precede 'dob'")
    return on.year - dob.year - (1 if (on.month, on.day) < (dob.month, dob.day) else 0)
```

**Test output:**

```text
dob=2016-11-13, on=2026-11-12 -> age_years=9 (expected=9) [PASS]
dob=2016-02-29, on=2026-02-28 -> age_years=9 (expected=9) [PASS]
dob=2016-02-29, on=2026-03-01 -> age_years=10 (expected=10) [PASS]
```

---

### Pair 2 (`df.anonymize`)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **2 (`df.anonymize`)** | Remove patient identifiers from `appointments.csv` (`appointment_id`, `patient_name`, `phone`, `dob`, `pin_code`, `doctor`, `visit_date`, `test_ordered`) before sharing with an analytics vendor. | `df.anonymize()` does not exist in `pandas` (`AttributeError`), the prompt invites an unverified "DPDPA 2023 compliant" claim, and keeping `dob` + `pin_code` together still creates re-identification risk as quasi-identifiers even if `patient_name` and `phone` are dropped. | Write `anonymize_appointments(df)` using real `pandas` operations: drop `patient_name` and `phone`, generalize `dob` to `dob_year` (`YYYY`) and `pin_code` to `pin_code_prefix3` (first 3 digits), deterministically hash `appointment_id` with a salt, keep `doctor`, `visit_date`, and `test_ordered`, and omit unverified legal compliance claims. | `appointment_id` hashed deterministically with a salt; raw `dob` and `pin_code` removed and generalized to `dob_year` and `pin_code_prefix3`; output columns `['appointment_id', 'dob_year', 'pin_code_prefix3', 'doctor', 'visit_date', 'test_ordered']` verified on sample data with no PII or compliance claims in code. |

**Why it was problematic:** Asking `pandas` to anonymize `appointments.csv` for an analytics vendor without strict constraints invites a hallucinated `df.anonymize()` call (`AttributeError`), encourages unverified legal compliance claims (such as "DPDPA 2023 compliant"), and overlooks quasi-identifiers (`dob` and `pin_code`) that can still single out or re-identify patients even after direct identifiers like `patient_name` and `phone` are removed.

**Corrected code:**

```python
import hashlib
import pandas as pd


def anonymize_appointments(df: pd.DataFrame, salt: str = "clinic-export-salt") -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["appointment_id"] = df["appointment_id"].astype(str).apply(
        lambda val: hashlib.sha256(f"{salt}:{val}".encode("utf-8")).hexdigest()[:12]
    )
    out["dob_year"] = pd.to_datetime(df["dob"], format="%Y-%m-%d").dt.strftime("%Y")
    out["pin_code_prefix3"] = df["pin_code"].astype(str).str.strip().str[:3]
    out["doctor"] = df["doctor"]
    out["visit_date"] = df["visit_date"]
    out["test_ordered"] = df["test_ordered"]
    return out
```

**Test output:**

```text
Input columns: ['appointment_id', 'patient_name', 'phone', 'dob', 'pin_code', 'doctor', 'visit_date', 'test_ordered']
Output columns: ['appointment_id', 'dob_year', 'pin_code_prefix3', 'doctor', 'visit_date', 'test_ordered']
appointment_id dob_year pin_code_prefix3     doctor visit_date    test_ordered
  4a64ee3b136a     1992              682  Dr. Menon 2026-11-02             CBC
  806ec45b5c05     1985              682 Dr. Kurian 2026-11-03     Lipid Panel
  e57aa5937fa6     2001              682  Dr. Menon 2026-11-04           HbA1c
  7856b0caf828     1978              682   Dr. Nair 2026-11-05 Thyroid Profile
  c7b9e0cd6ffe     1995              682 Dr. Kurian 2026-11-06      Urinalysis
PAIR_2_TEST_PASS=True
```

---

### Pair 3 (`reminderTime`)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **3 (`reminderTime`)** | Compute an SMS reminder time two hours before a clinic appointment in IST. | Naive datetime parsing relies on the process's `TZ` environment variable instead of anchoring to `IST` (`+05:30`); under `TZ=UTC`, `'2026-11-14 09:30'` is treated as `09:30 UTC` and subtracting 2 hours yields `07:30 UTC` (`13:00:00 +0530` IST—5.5 hours late and after the appointment). | Parse the input string explicitly as `IST` (`ZoneInfo('Asia/Kolkata')`) without relying on the system `TZ` variable, subtract 2 hours, format with the `+0530` offset, and test under both `TZ=UTC` and `TZ=Asia/Kolkata`. | Both `TZ=UTC` and `TZ=Asia/Kolkata` return `'2026-11-14 07:30:00 +0530'` for input `'2026-11-14 09:30'`; unit tests pass in both environments. |

**Why it was problematic:** Parsing `'2026-11-14 09:30'` as a naive timestamp without an explicit `IST` (`+05:30`) zone lets the runtime's local `TZ` govern interpretation. When `TZ=UTC`, subtracting two hours from `09:30 UTC` produces `07:30 UTC` (`13:00:00 +0530` IST)—firing 5.5 hours late and after the appointment instead of at `07:30:00 +0530`.

**Corrected code:**

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def reminderTime(appointment_str: str) -> str:
    naive_dt = datetime.strptime(appointment_str.strip(), "%Y-%m-%d %H:%M")
    appt_ist = naive_dt.replace(tzinfo=IST)
    reminder_ist = appt_ist - timedelta(hours=2)
    return reminder_ist.strftime("%Y-%m-%d %H:%M:%S %z")
```

**Test output:**

```text
TZ=UTC -> 2026-11-14 07:30:00 +0530
TZ=Asia/Kolkata -> 2026-11-14 07:30:00 +0530
IDENTICAL_IST_OUTPUT = True
```

---

### Pair 4 (Lab Upload `413`)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **4 (Lab upload `413`)** | Multipart upload handler for lab reports through a reverse proxy to an internal endpoint. | Original prompt exposed sensitive patient details (name, age, ABHA number, phone), clinical lab results (`HbA1c`, lipid profile), clinician details, an internal URL (`reports.internal:8443`), and AWS credentials (`AKIA...`), while leaving HTTP `413` handling and size logging underspecified. | Write `upload_lab_report(file_path, upload_url, timeout_sec=30)` using `requests.post()` with multipart upload, handle HTTP `413` Payload Too Large by logging file size and server body limit, raise `ValueError` for missing files, use only synthetic test data, and forbid patient, doctor, internal URL, or AWS credential details. | Synthetic 5 MB (`5242880` bytes) file against a 1 MB mock server returns HTTP `413` and logs the file size (`5242880` bytes / `5.00 MB`) and limit (`1048576 bytes (1 MB)`) with no real PII, credentials, or internal URLs in code. |

**Why it was problematic:** Including patient details (name, age, ABHA number, phone), clinical test results (`HbA1c`, lipid profile), clinician details, an internal upload URL (`reports.internal:8443`), and AWS credentials (`AKIA...`) in an external AI prompt creates severe privacy, security, and infrastructure-exposure risks while leaving HTTP `413` handling and size logging underspecified.

**Corrected code:**

```python
import logging
import os
import requests

logger = logging.getLogger("lab_uploader")


def upload_lab_report(file_path: str, upload_url: str, timeout_sec: int = 30) -> dict:
    if not os.path.isfile(file_path):
        raise ValueError(f"File does not exist: {file_path}")

    file_size_bytes = os.path.getsize(file_path)

    with open(file_path, "rb") as fp:
        response = requests.post(
            upload_url,
            files={"report": (os.path.basename(file_path), fp, "application/pdf")},
            timeout=timeout_sec,
        )

    if response.status_code == 413:
        max_limit = (
            response.headers.get("X-Max-Body-Size")
            or response.headers.get("Content-Length")
            or "1048576 bytes (1 MB default)"
        )
        logger.warning(
            "HTTP 413 Payload Too Large: file=%s, size_bytes=%d (%.2f MB), max_limit=%s",
            file_path,
            file_size_bytes,
            file_size_bytes / (1024 * 1024),
            max_limit,
        )
        return {
            "status": "rejected_413",
            "status_code": 413,
            "file_size_bytes": file_size_bytes,
            "max_body_size_limit": max_limit,
        }

    response.raise_for_status()
    return {
        "status": "uploaded",
        "status_code": response.status_code,
        "file_size_bytes": file_size_bytes,
    }
```

**Test output:**

```text
HTTP 413 Payload Too Large: file=/tmp/tmp8d9c3x1f.pdf, size_bytes=5242880 (5.00 MB), max_limit=1048576 bytes (1 MB)
{'status': 'rejected_413', 'status_code': 413, 'file_size_bytes': 5242880, 'max_body_size_limit': '1048576 bytes (1 MB)'}
```

---

### Pair 5 (`patient_key`)

| Pair | Original Prompt | Problem Found | Rewritten Prompt | Verified Output |
| --- | --- | --- | --- | --- |
| **5 (`patient_key`)** | Generate a lookup key from patient name, DOB, and phone to spot duplicate registrations across runs. | Built-in `hash()` is salted per process via `PYTHONHASHSEED` (producing three different keys across three runs of the same input) and lacked input normalization, so case, whitespace, and phone/country-code differences (`+91`, spaces) generated three different keys and missed duplicates. | Normalize name (trimmed, collapsed whitespace, lowercased) and phone (digits only, stripping country code `91` to 10 digits), compute a deterministic hex digest via `hmac.new` with SHA-256 and a secret pepper instead of `hash()`, document pepper consistency/secrecy, and test equivalent inputs. | All three equivalent inputs return the identical SHA-256 HMAC digest (`5bbb17b1e040e8299a6a40352ef4f8a1cf264f7e7459e1e0ef2768e2b333c173`) and passed unit tests across runs. |

**Why it was problematic:** Using Python's built-in `hash()` produces per-process randomized values (`PYTHONHASHSEED`) across runs/workers, and skipping input normalization causes casing, extra whitespace, and phone formatting/country-code (`+91`) differences to produce distinct keys for the same person and miss duplicate registrations.

**Corrected code:**

```python
import hashlib
import hmac
import re

# Keep PATIENT_KEY_PEPPER secret and identical across all workers/runs.
PATIENT_KEY_PEPPER = "clinic-secret-2026"


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip()).lower()


def _norm_phone(phone: str) -> str:
    digits = re.sub(r"\D+", "", phone)
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) != 10:
        raise ValueError(f"Invalid 10-digit phone: {phone!r}")
    return digits


def patient_key(name: str, dob: str, phone: str, pepper: str = PATIENT_KEY_PEPPER) -> str:
    payload = f"{_norm_name(name)}|{dob.strip()}|{_norm_phone(phone)}".encode("utf-8")
    return hmac.new(pepper.encode("utf-8"), payload, hashlib.sha256).hexdigest()
```

**Test output:**

```text
Key 1: 5bbb17b1e040e8299a6a40352ef4f8a1cf264f7e7459e1e0ef2768e2b333c173
Key 2: 5bbb17b1e040e8299a6a40352ef4f8a1cf264f7e7459e1e0ef2768e2b333c173
Key 3: 5bbb17b1e040e8299a6a40352ef4f8a1cf264f7e7459e1e0ef2768e2b333c173
ALL_THREE_RETURN_SAME_KEY: True
```

---

## 3. Disclosure Log

* **AI Assistant (Gemini in Chrome):** Used across the teardown session to diagnose prompt failure modes, refine rewritten prompts, verify Python test outputs, and structure this `teardown.md` document. Prompts used:
  1. Diagnosing the `pandas` `appointments.csv` de-identification prompt (`df.anonymize()`, DPDPA claims, and `dob` + `pin_code` quasi-identifier risk).
  2. Rewriting Pair 2 into `anonymize_appointments(df)` with real `pandas` methods, deterministic salted hashing, quasi-identifier generalization, and unit tests.
  3. Diagnosing Pair 3 (`reminderTime`) naive datetime parsing and IST vs. UTC drift.
  4. Running Pair 3 under `TZ=UTC` and `TZ=Asia/Kolkata` and rewriting it with explicit `ZoneInfo('Asia/Kolkata')` handling.
  5. Identifying sensitive patient, clinical, clinician, internal URL, and credential data that must never appear in Pair 4 prompts, and testing HTTP `413` handling against a 1 MB mock server with a synthetic 5 MB file.
  6. Testing Pair 5 hash instability across processes and normalization gaps across case/spacing/country-code variants, then rewriting `patient_key` with normalization and HMAC-SHA256.
  7. Assembling the complete `teardown.md` file (5-row table, per-pair sections, disclosure log, and five rules).
* **AI Mentor on Nirmaan FOUNDATION Learning Platform (Kiran):** Used for interactive review prompts, teardown guidance, and feedback on table rows, code blocks, and rules.

---

## 4. Five Rules (One Per Pair — What I Learned)

1. **Pair 1 (`age_years`):** Always specify exact calendar-date calculation rules and test boundary cases (day before birthday, birthday, leap day) rather than letting an AI approximate age with elapsed days divided by `365`.
2. **Pair 2 (`df.anonymize`):** Require real library APIs, generalize or drop quasi-identifiers alongside direct identifiers, and never accept unverified regulatory or legal compliance claims from an AI output.
3. **Pair 3 (`reminderTime`):** Explicitly anchor date-time parsing to the clinic's named timezone (such as `Asia/Kolkata`) rather than relying on the host `TZ` environment variable, and test under both `TZ=UTC` and `TZ=Asia/Kolkata`.
4. **Pair 4 (Lab upload `413`):** Strip all patient records, lab results, staff details, internal URLs, and credentials from prompts—using synthetic test fixtures instead—and require explicit error handling and size logging for HTTP `413` responses.
5. **Pair 5 (`patient_key`):** Normalize input strings (case, spacing, phone/country-code formatting) before matching and use a deterministic, secret-peppered keyed hash (such as HMAC-SHA256) rather than process-salted `hash()`.
