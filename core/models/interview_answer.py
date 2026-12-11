from django.db import models as django_models


class InterviewAnswer(django_models.Model):
    session = django_models.ForeignKey(
        "InterviewSession",
        on_delete=django_models.CASCADE,
        related_name="answers"
    )
    order = django_models.PositiveIntegerField()
    category = django_models.CharField(max_length=20)
    question_text = django_models.TextField()
    answer_text = django_models.TextField()
    answered_at = django_models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order"]
        unique_together = ("session", "order")
        db_table = "interview_answers"