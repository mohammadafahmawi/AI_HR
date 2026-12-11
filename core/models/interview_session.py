from django.db import models as django_models


class InterviewSession(django_models.Model):
    class Status(django_models.TextChoices):
        INVITED = "invited", "Invited"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        EVALUATED = "evaluated", "Evaluated"
        CANCELLED = "cancelled", "Cancelled"

    candidate = django_models.ForeignKey(
        "Candidate",
        on_delete=django_models.CASCADE,
        related_name="interview_sessions"
    )
    job_position = django_models.ForeignKey(
        "JobPosition",
        on_delete=django_models.CASCADE
    )
    question_set = django_models.ForeignKey(
        "InterviewQuestionSet",
        on_delete=django_models.CASCADE
    )
    screening_result = django_models.ForeignKey(
        "ScreeningResult",
        on_delete=django_models.CASCADE,
        null=True
    )
    questions = django_models.JSONField(default=list)
    current_index = django_models.PositiveIntegerField(default=0)
    status = django_models.CharField(
        max_length=20,
        choices=Status.choices
    )
    candidate_number = django_models.CharField(max_length=30)
    hr_number = django_models.CharField(max_length=30, blank=True)
    created_at = django_models.DateTimeField(auto_now_add=True)
    started_at = django_models.DateTimeField(null=True)
    completed_at = django_models.DateTimeField(null=True)

    class Meta:
        db_table = "interview_sessions"

    @property
    def total_questions(self):
        return len(self.questions)