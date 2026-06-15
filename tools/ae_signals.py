# tools/ae_signals.py
import numpy as np
from models.schemas import ContingencyRow, AESignalResult, AESignalResponse


def compute_ae_signals(
    drug_name: str,
    rows: list[ContingencyRow],
    min_reports: int = 30,
) -> AESignalResponse:
    """
    PRR  = (a / drug_total) / (b / other_total)
    ROR  = (a * d) / (b * c)    where c = drug_total - a, d = other_total - b
    95% CI on ROR via log-normal:  SE = sqrt(1/a + 1/b + 1/c + 1/d)
    Signal threshold: PRR >= 2.0 AND a >= min_reports  (standard EMA/FDA rule)
    """
    results = []

    for row in rows:
        a = row.a
        b = row.b
        c = row.drug_total - a
        d = row.other_total - b

        prr = None
        if row.drug_total > 0 and row.other_total > 0 and b > 0:
            prr = (a / row.drug_total) / (b / row.other_total)

        ror = ror_ci_low = ror_ci_high = None
        if b > 0 and c > 0:
            ror = (a * d) / (b * c)
            if all(x > 0 for x in [a, b, c, d]):
                se = np.sqrt(1/a + 1/b + 1/c + 1/d)
                log_ror = np.log(ror)
                ror_ci_low  = round(float(np.exp(log_ror - 1.96 * se)), 3)
                ror_ci_high = round(float(np.exp(log_ror + 1.96 * se)), 3)

        results.append(AESignalResult(
            ae_term=row.ae_term,
            report_count=a,
            prr=round(float(prr), 3) if prr is not None else None,
            ror=round(float(ror), 3) if ror is not None else None,
            ror_ci_low=ror_ci_low,
            ror_ci_high=ror_ci_high,
            is_signal=bool(prr is not None and prr >= 2.0 and a >= min_reports),
        ))

    results.sort(key=lambda x: (x.is_signal, x.ror or 0), reverse=True)

    return AESignalResponse(
        drug_name=drug_name,
        total_ae_terms_evaluated=len(results),
        signals_detected=sum(1 for r in results if r.is_signal),
        results=results[:20],
    )