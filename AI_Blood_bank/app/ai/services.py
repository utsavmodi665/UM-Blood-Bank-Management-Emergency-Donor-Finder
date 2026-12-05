from app.models.donor import Donor
from app.ai.recommender import DonorAI

class AIService:
    @staticmethod
    def get_recommendations(request):
        compatible_groups = DonorAI.get_compatible_blood_groups(request.blood_group)
        donors = Donor.query.filter(
            Donor.blood_group.in_(compatible_groups),
            Donor.available == True
        ).all()

        recommendations = []
        for donor in donors:
            if not DonorAI.is_eligible(donor):
                continue
            score = DonorAI.calculate_score(donor, request)
            recommendations.append({
                "donor": donor,
                "score": score,
                "is_exact_match": (donor.blood_group == request.blood_group)
            })

        recommendations.sort(key=lambda x: x["score"], reverse=True)
        return recommendations