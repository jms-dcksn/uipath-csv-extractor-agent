# Sheet Extract Agent

UiPath coded agent that reads a CSV attachment and returns structured JSON with normalized columns, extracted records, and extraction notes.

## Requirements

- Python 3.12+
- `uv`
- UiPath authentication configured locally (for attachment access and model calls)

## Setup

Install dependencies from `uv.lock`:

```bash
uv sync
```

If you change the agent input/output models, regenerate the UiPath schema:

```bash
uv run uipath init --infer-bindings
```

## Run

`input.json` must contain a valid UiPath job attachment for `csv_file`. The expected shape is:

```json
{
  "csv_file": {
    "ID": "<attachment-id>",
    "FullName": "purchase-order.csv",
    "MimeType": "text/csv",
    "Metadata": {}
  }
}
```

Run the agent locally with:

```bash
uv run uipath run main.py --file input.json
```

The repo includes `purchase-order.csv` as a sample file, but it must be uploaded as a UiPath attachment before local execution.
