from django.db import models as django_models


class AnswerEvaluation(django_models.Model):
    class Recommendation(django_models.TextChoices):
        HIRE = "hire", "Hire"
        HOLD = "hold", "Hold"
        REJECT = "reject", "Reject"

    session = django_models.OneToOneField(
        "InterviewSession",
        on_delete=django_models.CASCADE,
        related_name="evaluation"
    )
    per_answer = django_models.JSONField(default=list)
    interview_score = django_models.FloatField()
    final_score = django_models.FloatField()
    strengths = django_models.JSONField(default=list)
    concerns = django_models.JSONField(default=list)
    final_recommendation = django_models.CharField(
        max_length=20,
        choices=Recommendation.choices
    )
    summary = django_models.TextField(blank=True)
    raw_report = django_models.JSONField(default=dict)
    generated_at = django_models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "answer_evaluations"