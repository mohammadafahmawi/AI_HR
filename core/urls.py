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
    path("interviews/send/", views.send_interview, name="send-interview"),
    path("interviews/<int:pk>/", views.interview_session_detail, name="interview-session-detail"),
    path("interviews/<int:pk>/answer/", views.record_answer, name="record-answer"),
    path("interviews/<int:pk>/evaluate/", views.evaluate_interview, name="evaluate-interview"),
]