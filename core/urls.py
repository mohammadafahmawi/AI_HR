from django.urls import path
from core import views
from core.views import TwilioWhatsAppWebhookView

urlpatterns = [
    path("departments/", views.department_create, name="create-department"),
    path("job-positions/", views.job_position_create, name="create-job-position"),
    path("candidates/", views.candidate_create, name="create-candidate"),
    path("resumes/", views.resume_upload, name="upload-resume"),
    path("screening-results/<int:pk>/", views.screening_result_detail, name="view-screening-result"),
    path("interview-question-sets/<int:pk>/", views.interview_question_detail, name="view-interview-questions"),
    path("whatsapp/webhook/", TwilioWhatsAppWebhookView.as_view(), name="whatsapp-webhook"),
]
