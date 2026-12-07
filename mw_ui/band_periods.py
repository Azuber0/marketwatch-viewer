from calendar import monthrange
from datetime import date


MAX_BAND_YEARS = 20


def years_before(day, years):
    year = max(1, day.year - years)
    return date(year, day.month, min(day.day, monthrange(year, day.month)[1]))


def band_periods(cutoff, first_observation):
    """Include the final partial year, bounded by the first plottable multiple."""
    end = date.fromisoformat(cutoff)
    first = date.fromisoformat(first_observation)
    ytd = date(end.year, 1, 1)
    yield "YTD", (ytd.isoformat(), cutoff)
    for year in range(1, MAX_BAND_YEARS + 1):
        if first >= ytd or first >= years_before(end, year - 1):
            break
        anniversary = years_before(end, year)
        yield ("최대 이력" if first > anniversary else f"{year}년",
               (max(first, anniversary).isoformat(), cutoff))
