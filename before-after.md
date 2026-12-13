# Before-After: pincode-lookup README Corrections

| Draft                                                                     | Final                                                                                                                                    | Reason                                                                                                                                | Evidence                                                                                                                                                                                                                                               |
| ------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `pincode-lookup: a blazing-fast, enterprise-grade PIN code microservice.` | Use `pincode-lookup` to look up post offices, districts, and states for Indian PIN codes from a local CSV file.                          | The draft uses hype adjectives ("blazing-fast", "enterprise-grade") that violate the team voice guide and aren't backed by `app.py`.  | `app.py` only reads rows from a CSV into an in-memory `_index` dictionary (`load()`) and serves `/v1/pincode/{pin}` and `/healthz`, while the team voice guide bans adjectives like "blazing".                                                         |
| `python app.py`                                                           | Run `uvicorn app:app --reload` in your active virtual environment to start the server.                                                   | `app.py` has no standalone server runner, so `python app.py` exits without serving requests.                                          | Running `python app.py` only printed a `DeprecationWarning` for `@app.on_event("startup")` and exited, while `uvicorn app:app --reload` started the server on `http://127.0.0.1:8000` (`curl -i http://localhost:8000/healthz` returned `200 OK`).     |
| `PINCODE_FILE  path to the CSV (default: pincodes.csv)`                   | Set `PINCODE_CSV` to override the CSV path; by default, the app reads `data/pincodes.csv`.                                               | Both the environment variable name and the default relative path in the draft were wrong.                                             | `DATA_PATH = os.getenv("PINCODE_CSV", "data/pincodes.csv")` in `app.py`, plus `FileNotFoundError: [Errno 2] No such file or directory: 'data/pincodes.csv'` when that file was missing.                                                                |
| `REDIS_URL     results are cached in Redis for 24 hours`                  | Do not configure Redis; `app.py` loads CSV rows into memory on startup with no 24-hour Redis cache.                                      | The draft invented a Redis cache that does not exist anywhere in `app.py`.                                                            | No Redis import or `REDIS_URL` in `app.py`; `_index` is populated in memory via `load()`, and the service ran with no Redis instance.                                                                                                                  |
| `GET /pincode/{pin}  returns the office, district and state`              | Call `GET /v1/pincode/{pin}` to get a JSON object with `pin` and an `offices` list containing `office`, `district`, and `state` objects. | The route uses `/v1/pincode/{pin}` and wraps matching records inside `offices` rather than returning flat fields at `/pincode/{pin}`. | `@app.get("/v1/pincode/{pin}")` in `app.py` and `curl -i http://localhost:8000/v1/pincode/462001` returning `200 OK` with `{"pin":"462001","offices":[{"office":"Bhopal G.P.O.","district":"Bhopal","state":"Madhya Pradesh"}]}`.                      |
| `Invalid or unknown PINs return 404.`                                     | Invalid PINs return `400 Bad Request`; valid 6-digit PINs not found in the loaded CSV return `404 Not Found`.                            | Malformed or leading-zero PINs fail validation (`400`), while missing records in the dataset raise a `404` lookup error.              | `curl -i http://localhost:8000/v1/pincode/123` returned `400 Bad Request` (`{"detail":"PIN must be 6 digits and not start with 0"}`), while `curl -i http://localhost:8000/v1/pincode/999999` returned `404 Not Found` (`{"detail":"PIN not found"}`). |
| `GET /health         health check`                                        | Call `GET /healthz` to check if the service is running and how many PIN codes are loaded.                                                | The route in `app.py` is `/healthz`, not `/health`.                                                                                   | `@app.get("/healthz")` in `app.py` and `curl -i http://localhost:8000/healthz` returning `200 OK` with `{"ok":true,"pins_loaded":3}`.                                                                                                                  |
| `Supports all 6-digit PINs including those starting with 0.`              | Use a 6-digit PIN that does not start with `0`—the service rejects leading zeros.                                                        | `app.py` rejects PINs starting with `0`, returning a `400` error instead of looking them up.                                          | `pin[0] != "0"` in `app.py` and `curl -i http://localhost:8000/v1/pincode/011001` returning `400 Bad Request` (`{"detail":"PIN must be 6 digits and not start with 0"}`).                                                                              |

## Terminal Transcript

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
