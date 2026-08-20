from django.test import TestCase
from django.db import IntegrityError, transaction
from .models import Team, Engineer


class TeamModelTests(TestCase):
    def test_create_team(self):
        team = Team.objects.create(name="Payments")
        self.assertEqual(str(team), "Payments")
        self.assertEqual(Team.objects.count(), 1)


class EngineerModelTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name="Payments")

    def test_engineers_ordered_by_escalation_order(self):
        Engineer.objects.create(
            name="Вера", email="v@mail.com", team=self.team, escalation_order=3
        )
        Engineer.objects.create(
            name="Алиса", email="a@mail.com", team=self.team, escalation_order=1
        )
        Engineer.objects.create(
            name="Борис", email="b@mail.com", team=self.team, escalation_order=2
        )

        names = list(self.team.engineers.values_list("name", flat=True))
        self.assertEqual(names, ["Алиса", "Борис", "Вера"])

    def test_duplicate_escalation_order_in_same_team_raises_error(self):
        Engineer.objects.create(
            name="Алиса", email="a@mail.com", team=self.team, escalation_order=1
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Engineer.objects.create(
                    name="Дубль", email="d@mail.com", team=self.team, escalation_order=1
                )

    def test_same_escalation_order_in_different_teams_is_allowed(self):
        other_team = Team.objects.create(name="Infra")
        Engineer.objects.create(
            name="Алиса", email="a@mail.com", team=self.team, escalation_order=1
        )
        Engineer.objects.create(
            name="Дмитрий", email="d@mail.com", team=other_team, escalation_order=1
        )
        self.assertEqual(Engineer.objects.count(), 2)
