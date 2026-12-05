"""AI Recommendation engine implementing multi-factor donor matching."""
from datetime import date, datetime

from app.services.donor_service import donation_interval_days

COMPATIBLE_DONORS = {
    "A+": ["A+", "A-", "O+", "O-"],
    "A-": ["A-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "O+": ["O+", "O-"],
    "O-": ["O-"],
}

class DonorAI:
    @staticmethod
    def get_compatible_blood_groups(patient_blood_group):
        return COMPATIBLE_DONORS.get(patient_blood_group, [patient_blood_group])

    @staticmethod
    def _parse_date(d):
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, date):
            return d
        if isinstance(d, str):
            try:
                return datetime.strptime(d[:10], "%Y-%m-%d").date()
            except ValueError:
                return None
        return None

    @classmethod
    def is_eligible(cls, donor):
        if not donor.available:
            return False
        
        # Age check
        if donor.age is not None:
            try:
                if not (18 <= int(donor.age) <= 65):
                    return False
            except (ValueError, TypeError):
                return False

        # Weight check
        if donor.weight is not None:
            try:
                if float(donor.weight) < 45.0:
                    return False
            except (ValueError, TypeError):
                return False

        # Minimum interval between donations (configurable, default 90 days)
        last_don_date = cls._parse_date(donor.last_donation)
        if last_don_date:
            days = (date.today() - last_don_date).days
            if days < donation_interval_days():
                return False

        return True

    @classmethod
    def calculate_score(cls, donor, request):
        score = 0

        # 1. Blood-group compatibility
        if donor.blood_group == request.blood_group:
            score += 40
        elif donor.blood_group in COMPATIBLE_DONORS.get(request.blood_group, []):
            score += 30

        # 2. Availability
        if donor.available:
            score += 20

        # 3. Time since last donation
        last_don_date = cls._parse_date(donor.last_donation)
        if last_don_date:
            days = (date.today() - last_don_date).days
            if days >= 180:
                score += 20
            elif days >= 90:
                score += 15
        else:
            score += 20

        # 4. Physiological profile
        try:
            age = int(donor.age) if donor.age is not None else None
            weight = float(donor.weight) if donor.weight is not None else None

            if age and 18 <= age <= 55 and weight and weight >= 50.0:
                score += 10
            elif age and 18 <= age <= 65:
                score += 5
        except (ValueError, TypeError):
            pass

        # 5. Proximity (city appears in hospital name)
        req_hospital = getattr(request, "hospital_name", "") or ""
        donor_city = (donor.city or "").strip().lower()
        if donor_city and req_hospital and donor_city in req_hospital.lower():
            score += 10
        elif donor_city:
            score += 5

        return min(score, 100)