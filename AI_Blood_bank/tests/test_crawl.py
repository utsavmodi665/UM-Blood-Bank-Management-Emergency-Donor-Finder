"""Open every GET route as every role with realistic data: nothing may raise a server error."""
import re

from app.extensions import db
from app.models.blood_issue import BloodIssue
from app.models.blood_request import BloodRequest
from app.models.donation import Donation
from app.models.donor import Donor
from app.models.inventory import Inventory
from app.models.notification import Notification
from tests.base import BaseTestCase

SKIP = {"static", "auth.logout"}


class CrawlTests(BaseTestCase):
    def test_every_get_route_for_every_role(self):
        hosp = self.make_hospital()
        users = {
            "Admin": self.make_user("Admin"), "Blood Bank": self.make_user("Blood Bank"),
            "Hospital": self.make_user("Hospital", hospital=hosp), "Donor": self.make_user("Donor"),
            "Patient": self.make_user("Patient"),
        }
        self.add_stock("O+", 8)
        donor = self.make_donor(users["Donor"])
        # real records produced through the app itself
        self.login(users["Hospital"])
        self.client.post("/hospital/requests/new", data=self.request_payload(priority="Emergency"))
        self.client.post("/hospital/requests/new", data=self.request_payload(patient_name="Second Patient", blood_group="AB-"))
        self.logout()
        self.login(users["Blood Bank"])
        first = BloodRequest.query.filter_by(patient_name="Ravi Patel").one()
        second = BloodRequest.query.filter_by(patient_name="Second Patient").one()
        self.client.post(f"/blood-requests/approve/{first.id}")
        self.client.post(f"/blood-requests/approve/{second.id}")     # -> waiting
        self.client.post("/donations/add", data={"donor_id": donor.id, "donation_date": "2024-01-01", "units": 1, "component": "Whole Blood"})
        self.logout()
        self.login(users["Patient"])
        self.client.post("/blood-requests/add", data=self.request_payload(patient_name="Patient Own"))
        self.logout()
        ids = dict(id=1, donor_id=donor.id, request_id=first.id, kind="requests")
        fixed = {"issue": BloodIssue.query.first().id, "inv": Inventory.query.first().id}
        self.assertTrue(Donation.query.count() >= 1 and Notification.query.count() > 0)

        problems = []
        visited = 0
        for role, user in users.items():
            self.login(user)
            for rule in self.app.url_map.iter_rules():
                if "GET" not in rule.methods or rule.endpoint in SKIP:
                    continue
                url = rule.rule
                for arg in rule.arguments:
                    value = ids.get(arg, 1)
                    url = url.replace(f"<int:{arg}>", str(value)).replace(f"<{arg}>", str(value))
                url = re.sub(r"<[^>]+>", "1", url)
                resp = self.client.get(url)
                visited += 1
                if resp.status_code >= 500:
                    problems.append((role, url, resp.status_code))
            self.logout()
        self.assertGreater(visited, 150)
        self.assertEqual(problems, [])

    def test_staff_add_and_edit_forms_render(self):
        admin = self.make_user("Admin")
        self.login(admin)
        donor = self.make_donor()
        item = self.add_stock()
        h = self.make_hospital()
        for url in ("/donors/add", f"/donors/edit/{donor.id}", "/hospital/add", f"/hospital/edit/{h.id}", f"/hospital/view/{h.id}",
                    "/inventory/add", f"/inventory/edit/{item.id}", f"/inventory/view/{item.id}", "/blood-issue/add",
                    "/blood-requests/add", "/donations/add", "/account", "/notifications/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn("csrf_token", r.get_data(as_text=True), url)   # every form carries a token
