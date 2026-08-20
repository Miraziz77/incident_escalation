from django.db import models


class Team(models.Model):
    name = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Engineer(models.Model):
    name = models.CharField(max_length=255)
    email = models.EmailField()
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="engineers")
    escalation_order = models.PositiveIntegerField()

    class Meta:
        unique_together = ("team", "escalation_order")
        ordering = ["escalation_order"]

    def __str__(self):
        return f"{self.name} ({self.team.name}, #{self.escalation_order})"


class OnCallShift(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="shifts")
    engineer = models.ForeignKey(Engineer, on_delete=models.CASCADE)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    def __str__(self):
        return f"{self.engineer.name} on-call for {self.team.name}"
