# server.py
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from models.schemas import ContingencyRow
from tools.ae_signals import compute_ae_signals

mcp = FastMCP(
    name="pharma-analytics",
    description=(
        "Pharmacovigilance signal detection. "
        "Agent fetches contingency data from Cortex Analyst / FAERS "
        "and passes it here for PRR/ROR computation."
    ),
)


# ── Health endpoint ────────────────────────────────────────────────────────────
# SPCS readinessProbe does GET /health and expects HTTP 200.
# FastMCP's custom_route mounts this on the same Starlette app as /mcp.
@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


# ── MCP tool ───────────────────────────────────────────────────────────────────
@mcp.tool()
def ae_signal_detector(
    drug_name: str,
    contingency_data: list[dict],
    min_reports: int = 30,
) -> dict:
    """
    Detects adverse event safety signals for a drug using PRR and ROR statistics.

    The agent must first query Cortex Analyst / FAERS to build contingency_data.
    Each dict in contingency_data must contain:
      - ae_term      (str)  adverse event term
      - a            (int)  reports with target drug AND this AE
      - b            (int)  reports with other drugs AND this AE
      - drug_total   (int)  total reports mentioning target drug
      - other_total  (int)  total reports NOT mentioning target drug

    Returns top 20 AE terms by signal strength.
    Signals are flagged where PRR >= 2.0 and report count >= min_reports.
    """
    rows = [ContingencyRow(**row) for row in contingency_data]
    result = compute_ae_signals(drug_name, rows, min_reports)
    return result.model_dump()


# ── Entrypoint ─────────────────────────────────────────────────────────────────
# transport="http"  → Streamable HTTP (SSE is deprecated since March 2025)
# host="0.0.0.0"   → required inside a container; 127.0.0.1 won't work in SPCS
# port=8000        → must match SPCS spec endpoint port
if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)