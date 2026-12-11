from django.contrib import admin
from core.models import (
    AnswerEvaluation,Candidate,Department,InterviewAnswer,InterviewQuestionSet,
    InterviewSession,JobPosition,Resume,ScreeningResult,
)
@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "created_at")
    search_fields = ("name", "description")
    list_filter = ("created_at",)

@admin.register(JobPosition)
class JobPositionAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "department", "created_at")
    list_filter = ("department", "created_at")
    search_fields = ("title", "description")

@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "email", "phone", "created_at")
    search_fields = ("full_name", "email", "phone")
    list_filter = ("created_at",)

@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("id", "candidate", "uploaded_at")
    list_filter = ("uploaded_at",)
    search_fields = ("candidate__full_name", "candidate__email")

@admin.register(ScreeningResult)
class ScreeningResultAdmin(admin.ModelAdmin):
    list_display = ("id", "candidate", "job_position", "score", "recommendation", "generated_at")
    list_filter = ("recommendation", "generated_at", "job_position")
    search_fields = ("candidate__full_name", "job_position__title", "summary")

@admin.register(InterviewQuestionSet)
class InterviewQuestionSetAdmin(admin.ModelAdmin):
    list_display = ("id", "candidate", "job_position", "generated_at")
    list_filter = ("generated_at", "job_position")
    search_fields = ("candidate__full_name", "job_position__title")

@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "candidate", "job_position", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("candidate__full_name", "job_position__title")

@admin.register(InterviewAnswer)
class InterviewAnswerAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "order", "category", "answered_at")
    list_filter = ("category", "answered_at")
    search_fields = ("session__candidate__full_name", "question_text", "answer_text")

@admin.register(AnswerEvaluation)
class AnswerEvaluationAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "interview_score", "final_score", "final_recommendation", "generated_at")
    list_filter = ("final_recommendation", "generated_at")
    search_fields = ("session__candidate__full_name", "summary")