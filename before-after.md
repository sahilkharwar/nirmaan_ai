# Before-After: pincode-lookup README Corrections

## 1. Side-by-Side Corrections & Line-by-Line Audit

| #   | Draft Claim                                                               | Status                          | Final Text                                                                                                                   | Reason & Code / Terminal Evidence                                                                                                                                                                                                                      |
| --- | ------------------------------------------------------------------------- | ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | `pincode-lookup: a blazing-fast, enterprise-grade PIN code microservice.` | `FALSE` (tone/unverified claim) | Use `pincode-lookup` to look up Indian PIN codes and get matching post offices, districts, and states from a local CSV file. | `app.py` loads CSV rows into an in-memory dictionary (`_index`) via `load()` and serves `/v1/pincode/{pin}` and `/healthz`; marketing hype ("blazing-fast", "enterprise-grade") violates the team voice guide.                                         |
| 2   | `python app.py`                                                           | `FALSE`                         | Run `uvicorn app:app --reload` in your active virtual environment to start the server.                                       | `app.py` has no standalone `uvicorn.run(...)` entrypoint; running `python app.py` emitted a `DeprecationWarning` for `@app.on_event("startup")` and exited without serving requests. `uvicorn app:app --reload` served on `http://127.0.0.1:8000`.     |
| 3   | `PINCODE_FILE  path to the CSV (default: pincodes.csv)`                   | `FALSE`                         | Set `PINCODE_CSV` to override the CSV path; by default, the app reads `data/pincodes.csv`.                                   | `app.py` reads `os.getenv("PINCODE_CSV", "data/pincodes.csv")`. Missing `data/pincodes.csv` raised `FileNotFoundError` on startup.                                                                                                                     |
| 4   | `REDIS_URL     results are cached in Redis for 24 hours`                  | `INVENTED`                      | Do not configure Redis; `app.py` loads CSV rows into memory at startup with no Redis client or 24-hour TTL cache.            | No Redis import, `REDIS_URL`, or TTL logic exists in `app.py`; lookups read from the in-memory `_index` populated during startup.                                                                                                                      |
| 5   | `GET /pincode/{pin}  returns the office, district and state`              | `FALSE`                         | Call `GET /v1/pincode/{pin}` to receive JSON with `pin` and an `offices` array of matching office records.                   | The route in `app.py` is `@app.get("/v1/pincode/{pin}")`, and `curl -i http://localhost:8000/v1/pincode/462001` returned `200 OK` with `{"pin":"462001","offices":[{"office":"Bhopal G.P.O.","district":"Bhopal","state":"Madhya Pradesh"}]}`.         |
| 6   | `Invalid or unknown PINs return 404.`                                     | `FALSE`                         | Invalid PINs return `400 Bad Request`; valid 6-digit PINs not present in the loaded CSV return `404 Not Found`.              | `curl -i http://localhost:8000/v1/pincode/123` returned `400 Bad Request` (`{"detail":"PIN must be 6 digits and not start with 0"}`), while `curl -i http://localhost:8000/v1/pincode/999999` returned `404 Not Found` (`{"detail":"PIN not found"}`). |
| 7   | `GET /health         health check`                                        | `FALSE`                         | Call `GET /healthz` to verify the server is running and inspect `pins_loaded`.                                               | `app.py` defines `@app.get("/healthz")`, not `/health`. `curl -i http://localhost:8000/healthz` returned `200 OK` with `{"ok":true,"pins_loaded":3}`.                                                                                                  |
| 8   | `Supports all 6-digit PINs including those starting with 0.`              | `FALSE`                         | Enter a 6-digit PIN that does not start with `0`; leading zeros are rejected.                                                | `app.py` rejects PINs starting with `0` (`pin[0] != "0"`). `curl -i http://localhost:8000/v1/pincode/011001` returned `400 Bad Request` (`{"detail":"PIN must be 6 digits and not start with 0"}`).                                                    |

### Additional Schema & Scope Check

- **CSV header check:** Checked `app.py` and `data/pincodes.csv` (`pincode,officename,district,statename`) against any assumed schema such as `pincode,city,state`; `app.py` expects the exact CSV columns rather than assuming unverified fields.
- **Unverifiable / decoy items:** Ignored unrelated decoy notes/files and marked any claim not directly proven by `app.py` or live `curl` output as `INVENTED` or `UNVERIFIABLE` rather than guessing.

## 2. Terminal Transcript

```text
$ python app.py
app.py:15: DeprecationWarning: on_event is deprecated, use lifespan event handlers instead.
$ uvicorn app:app --reload
INFO:     Uvicorn running on [http://127.0.0.1:8000](http://127.0.0.1:8000) (Press CTRL+C to quit)
$ curl -i http://localhost:8000/healthz
HTTP/1.1 200 OK
{"ok":true,"pins_loaded":3}
$ curl -i http://localhost:8000/v1/pincode/462001
HTTP/1.1 200 OK
{"pin":"462001","offices":[{"office":"Bhopal G.P.O.","district":"Bhopal","state":"Madhya Pradesh"}]}
$ curl -i http://localhost:8000/v1/pincode/011001
HTTP/1.1 400 Bad Request
{"detail":"PIN must be 6 digits and not start with 0"}
$ curl -i http://localhost:8000/v1/pincode/123
HTTP/1.1 400 Bad Request
{"detail":"PIN must be 6 digits and not start with 0"}
$ curl -i http://localhost:8000/v1/pincode/999999
HTTP/1.1 404 Not Found
{"detail":"PIN not found"}
```
