"""Consensus provenance shared by the native dashboard, archived reports and viewer."""
from .definitions import COMPANIES


PROVIDERS = {"005930": "FnGuide", "000660": "FnGuide", "MU": "FactSet"}
FORECAST_SERIES = ("annual_consensus_2027", "annual_consensus_2028", "per_forward", "pbr_forward")
FORECAST_RATIOS = {"per_forward", "pbr_forward", "per_fy1", "pbr_fy1"}


def replace_consensus(watch, verified):
    """Keep saved actuals, prices and layout. Only take forecasts from a verified model."""
    series = dict(watch.get("series", {}))
    companies = dict(watch.get("companies", {}))
    for metric in FORECAST_SERIES:
        series[metric] = verified.get("series", {}).get(metric, {})
    for code in COMPANIES:
        old = companies.get(code, {})
        new = verified.get("companies", {}).get(code, {})
        ratios = {k: v for k, v in old.get("ratios", {}).items() if k not in FORECAST_RATIOS}
        ratios.update({k: v for k, v in new.get("ratios", {}).items() if k in FORECAST_RATIOS})
        companies[code] = {**old, "ratios": ratios, "estimates": new.get("estimates", [])}
    return {**watch, "series": series, "companies": companies,
            **{k: verified.get(k, {}) for k in ("consensus_providers", "book_dates", "consensus_fx", "forward_dates")}}
