# models/schemas.py
from pydantic import BaseModel, Field
from typing import Optional


class ContingencyRow(BaseModel):
    """
    One row the agent fetches from Cortex Analyst and passes in.
    
    Columns the agent must request:
        ae_term      - adverse event term string
        a            - reports with target drug AND this AE
        b            - reports with other drugs AND this AE
        drug_total   - total reports for target drug across all AEs
        other_total  - total reports for all other drugs across all AEs
    """
    ae_term: str
    a: int = Field(..., description="Drug + AE co-occurrence count")
    b: int = Field(..., description="Other drugs + same AE count")
    drug_total: int = Field(..., description="Total reports for target drug")
    other_total: int = Field(..., description="Total reports for all other drugs")


class AESignalResult(BaseModel):
    ae_term: str
    report_count: int
    prr: Optional[float] = None
    ror: Optional[float] = None
    ror_ci_low: Optional[float] = None
    ror_ci_high: Optional[float] = None
    is_signal: bool


class AESignalResponse(BaseModel):
    drug_name: str
    total_ae_terms_evaluated: int
    signals_detected: int
    results: list[AESignalResult]