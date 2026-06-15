# PV Signal MCP Server

A stateless Model Context Protocol (MCP) server that performs **pharmacovigilance disproportionality analysis** on adverse event contingency data.

Designed to be deployed on **Snowflake Container Services (SPCS)** and integrated with **Snowflake Intelligence** via a Cortex Agent. It exposes a single tool — `compute_disproportionality_signals` — over an HTTP JSON-RPC 2.0 API.

---

## Architecture

```
Snowflake Intelligence (user)
        │  natural language question
        ▼
Cortex Agent (coordinator)
        │
        ├─► Cortex Analyst ──► Snowflake gold tables (FAERS)
        │         returns raw A/B/C/D counts per adverse event term
        │
        └─► THIS MCP SERVER  ──► pure Python stats (PRR, ROR, chi²)
                  returns ranked signal list + interpretation
```

The MCP server has **no database connection, no credentials, no Snowpark session**. All data arrives as a JSON payload from the Cortex Agent coordinator.

---

## Project Structure

```
pv-mcp-server/
├── app.py                  ← Flask app + MCP JSON-RPC 2.0 routing
├── tools/
│   ├── __init__.py
│   └── signal_detection.py ← compute_disproportionality_signals logic
├── models/
│   ├── __init__.py
│   └── schemas.py          ← Pydantic models (input / output)
├── requirements.txt
└── README.md
```

---

## Setup & Local Run

### 1. Create a virtual environment and install dependencies

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Start the server

```bash
python app.py
```

The server starts on `http://0.0.0.0:8080`.  
Override the port with the `MCP_PORT` environment variable:

```bash
MCP_PORT=9090 python app.py
```

---

## API Reference

### `GET /`  — Health check

```bash
curl http://localhost:8080/
```

Expected response:

```json
{"service": "pv-signal-mcp", "status": "ok"}
```

---

### `POST /mcp`  — MCP JSON-RPC 2.0 endpoint

All requests must include `Content-Type: application/json`.

#### `tools/list` — Tool discovery

```bash
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}'
```

Returns the tool name, description, and full JSON Schema for the input model.

---

#### `tools/call` — Run disproportionality analysis

```bash
curl -X POST http://localhost:8080/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
      "name": "compute_disproportionality_signals",
      "arguments": {
        "drug_name": "minoxidil",
        "demographic_context": "elderly male patients (age >= 65)",
        "contingency_data": [
          {"reaction_term": "Tachycardia",  "A": 18,  "B": 1230, "C": 4210,  "D": 839352},
          {"reaction_term": "Hypotension",  "A": 121, "B": 1127, "C": 18430, "D": 825132},
          {"reaction_term": "Dizziness",    "A": 142, "B": 1106, "C": 61200, "D": 782512},
          {"reaction_term": "Edema",        "A": 98,  "B": 1150, "C": 22100, "D": 821660}
        ],
        "thresholds": {
          "min_prr": 2.0,
          "min_chi2": 4.0,
          "min_cases": 3
        }
      }
    }
  }'
```

---

## Tool Specification

### Tool name

`compute_disproportionality_signals`

### Input schema

| Field | Type | Required | Description |
|---|---|---|---|
| `drug_name` | `string` | ✅ | Drug being investigated, e.g. `"minoxidil"` |
| `demographic_context` | `string` | ✅ | Plain-English patient subgroup description |
| `contingency_data` | `array[ContingencyRow]` | ✅ | One row per adverse event term |
| `thresholds.min_prr` | `float` | optional | Minimum PRR for signal (default `2.0`) |
| `thresholds.min_chi2` | `float` | optional | Minimum χ² for signal (default `4.0`) |
| `thresholds.min_cases` | `int` | optional | Minimum case count A for signal (default `3`) |

#### ContingencyRow

```
                      | Event Y reported | All OTHER events |
  --------------------|------------------|------------------|
  Drug X (target)     |       A          |        B         |
  All OTHER drugs     |       C          |        D         |
```

### Output schema

```json
{
  "drug": "minoxidil",
  "context": "elderly male patients (age >= 65)",
  "total_events_analysed": 4,
  "signals_detected": 2,
  "results": [
    {
      "reaction_term": "Hypotension",
      "case_count": 121,
      "prr": 3.587,
      "ror": 3.766,
      "ror_ci_lower": 2.984,
      "ror_ci_upper": 4.754,
      "chi2": 241.832,
      "p_value": 0.0,
      "is_signal": true,
      "interpretation": "Hypotension is reported 3.6x more for minoxidil than comparator drugs ..."
    }
  ],
  "disclaimer": "Signals indicate disproportionate reporting only. ..."
}
```

---

## Statistical Methods

| Metric | Formula | Notes |
|---|---|---|
| PRR | `(A/(A+B)) / (C/(C+D))` | FDA Evans criteria |
| ROR | `(A×D) / (B×C)` | EMA preferred metric |
| ROR 95% CI | `exp(log(ROR) ± 1.96 × sqrt(1/A+1/B+1/C+1/D))` | Log-normal approximation |
| χ² | `scipy.stats.chi2_contingency([[A,B],[C,D]], correction=False)` | Pearson, no Yates |

Signal detected when **all three** thresholds are met simultaneously:
- `PRR >= min_prr` (default 2.0)
- `chi2 >= min_chi2` (default 4.0)
- `A >= min_cases` (default 3)

Rows with `B=0`, `C=0`, `A+B=0`, or `C+D=0` are skipped with a warning (division-by-zero guard).

---

## JSON-RPC 2.0 Error Codes

| Code | Meaning |
|---|---|
| `-32700` | Parse error — malformed JSON or wrong Content-Type |
| `-32600` | Invalid Request — missing required JSON-RPC fields |
| `-32601` | Method not found — unknown method or unknown tool name |
| `-32602` | Invalid params — empty `contingency_data` or schema violation |
| `-32603` | Internal error — unexpected exception during computation |

---

## Disclaimer

> Signals indicate disproportionate reporting only. They do not confirm causation and require medical review before regulatory action.
