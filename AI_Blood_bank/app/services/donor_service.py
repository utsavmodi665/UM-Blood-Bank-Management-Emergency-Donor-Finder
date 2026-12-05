from datetime import date, timedelta

from flask import current_app

MIN_AGE, MAX_AGE, MIN_WEIGHT = 18, 65, 45.0


def donation_interval_days():
    try:
        return int(current_app.config.get("DONATION_INTERVAL_DAYS", 90))
    except RuntimeError:
        return 90


def eligibility(donor, on_date=None):
    """Return (eligible: bool, reason: str|None, next_eligible: date|None) for donating on `on_date`."""
    on_date = on_date or date.today()
    if donor.age is not None and not (MIN_AGE <= int(donor.age) <= MAX_AGE):
        return False, f"Donor age must be between {MIN_AGE} and {MAX_AGE}.", None
    if donor.weight is not None and float(donor.weight) < MIN_WEIGHT:
        return False, f"Donor weight must be at least {MIN_WEIGHT:.0f} kg.", None
    if donor.last_donation:
        next_date = donor.last_donation + timedelta(days=donation_interval_days())
        if on_date < next_date:
            return False, f"Last donation was on {donor.last_donation:%d %b %Y}; next eligible {next_date:%d %b %Y}.", next_date
    return True, None, None
