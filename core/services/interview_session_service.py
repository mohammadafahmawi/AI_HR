import re

from django.db import transaction
from django.utils import timezone

from core.models import (
    InterviewAnswer,
    InterviewQuestionSet,
    InterviewSession,
    ScreeningResult,
)


class InterviewSessionService:

    @staticmethod
    def normalize_phone(raw: str) -> str:
        """'whatsapp:+962 79-123 4567' -> '+962791234567'."""
        raw = re.sub(r"^whatsapp:", "", (raw or "").strip(), flags=re.IGNORECASE)
        number = re.sub(r"[\s\-]", "", raw)
        if not number.startswith("+"):
            number = "+" + number
        return number

    @staticmethod
    def send_invite(candidate, job_position, hr_number: str = ""):
        """Create a session and return (session, invite_text)."""
        screening = ScreeningResult.objects.filter(
            candidate=candidate, job_position=job_position
        ).order_by("-generated_at").first()
        if screening is None:
            raise ValueError("Run screening first.")

        if screening.recommendation == ScreeningResult.Recommendation.REJECT:
            raise ValueError("Candidate was rejected at screening.")

        question_set = InterviewQuestionSet.objects.filter(
            candidate=candidate, job_position=job_position
        ).order_by("-generated_at").first()
        if question_set is None:
            raise ValueError("No interview questions yet.")

        if not candidate.phone:
            raise ValueError("Candidate has no phone number.")

        if InterviewSession.objects.filter(
            candidate=candidate,
            status__in=[
                InterviewSession.Status.INVITED,
                InterviewSession.Status.IN_PROGRESS,
            ],
        ).exists():
            raise ValueError("Interview already in progress.")

        questions = (
            [{"category": "technical", "text": q} for q in question_set.technical_questions]
            + [{"category": "behavioral", "text": q} for q in question_set.behavioral_questions]
            + [{"category": "follow_up", "text": q} for q in question_set.follow_up_questions]
        )

        session = InterviewSession.objects.create(
            candidate=candidate,
            job_position=job_position,
            question_set=question_set,
            screening_result=screening,
            questions=questions,
            status=InterviewSession.Status.INVITED,
            candidate_number=InterviewSessionService.normalize_phone(candidate.phone),
            hr_number=hr_number,
        )

        first_name = candidate.full_name.split()[0]
        invite_text = (
            f"Hi {first_name}, you've been invited to a short written interview "
            f"for {job_position.title} ({session.total_questions} questions). "
            f"Reply START when you're ready."
        )
        return session, invite_text

    @staticmethod
    def find_active_session(from_number: str):
        """Return the invited/in_progress session for this phone, or None."""
        return InterviewSession.objects.filter(
            candidate_number=InterviewSessionService.normalize_phone(from_number),
            status__in=[
                InterviewSession.Status.INVITED,
                InterviewSession.Status.IN_PROGRESS,
            ],
        ).order_by("-created_at").first()

    @staticmethod
    def record_reply(session, text: str) -> dict:
        """Handle one candidate message. Return {"reply": str, "finished": bool}."""
        text = (text or "").strip()

        if session.status == InterviewSession.Status.INVITED:
            if text.lower() == "start":
                session.status = InterviewSession.Status.IN_PROGRESS
                session.started_at = timezone.now()
                session.save()
                return {
                    "reply": InterviewSessionService.format_question(session),
                    "finished": False,
                }
            return {"reply": "Reply START when you're ready.", "finished": False}

        if not text:
            return {
                "reply": InterviewSessionService.format_question(session),
                "finished": False,
            }

        with transaction.atomic():
            question = session.questions[session.current_index]
            InterviewAnswer.objects.create(
                session=session,
                order=session.current_index + 1,
                category=question["category"],
                question_text=question["text"],
                answer_text=text,
            )
            session.current_index += 1

            if session.current_index >= session.total_questions:
                session.status = InterviewSession.Status.COMPLETED
                session.completed_at = timezone.now()
                session.save()
                return {
                    "reply": "Thank you, that's everything. HR will be in touch.",
                    "finished": True,
                }

            session.save()

        return {
            "reply": InterviewSessionService.format_question(session),
            "finished": False,
        }

    @staticmethod
    def evaluate(session):
        """Run the evaluation flow and return the AnswerEvaluation."""
        if session.status != InterviewSession.Status.COMPLETED:
            raise ValueError("Interview is not completed.")

        from core.flows.interview_evaluation.flow import InterviewEvaluationFlow

        InterviewEvaluationFlow().kickoff(session_id=session.id)
        session.refresh_from_db()
        return session.evaluation

    @staticmethod
    def format_question(session) -> str:
        """'Question 3 of 12 (technical):\n<text>'"""
        question = session.questions[session.current_index]
        return (
            f"Question {session.current_index + 1} of {session.total_questions} "
            f"({question['category']}):\n{question['text']}"
        )

    @staticmethod
    def format_evaluation_for_hr(evaluation) -> str:
        """The WhatsApp message HR receives at the end."""
        session = evaluation.session
        return (
            f"Candidate: {session.candidate.full_name}\n"
            f"Job: {session.job_position.title}\n"
            f"Screening score: {session.screening_result.score}\n"
            f"Interview score: {evaluation.interview_score}\n"
            f"Final score: {evaluation.final_score}\n"
            f"Recommendation: {evaluation.get_final_recommendation_display()}\n"
            f"Strengths: {', '.join(evaluation.strengths)}\n"
            f"Concerns: {', '.join(evaluation.concerns)}\n"
            f"Summary: {evaluation.summary}"
        )