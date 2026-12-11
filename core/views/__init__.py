from .department import department_create
from .job_position import job_position_create
from .candidate import candidate_create
from .resume import resume_upload
from .screening_result import screening_result_detail
from .interview_question import interview_question_detail
from .interview_views import (
    send_interview,interview_session_detail,
    record_answer,evaluate_interview,
)
from .whatsapp import TwilioWhatsAppWebhookView