# pincode-lookup

Use `pincode-lookup` to look up Indian PIN codes and get matching post offices, districts, and states from a local CSV file. The service loads your CSV into memory at startup and serves JSON responses over HTTP.

## Prerequisites

- Python 3.x (tested with Python 3.13)
- `pip` and `venv`
- A CSV file with columns `pincode`, `officename`, `district`, and `statename`

## Quick Start

Create and activate a virtual environment in your project folder:

```bash
python -m venv venv
source venv/Scripts/activate
```
