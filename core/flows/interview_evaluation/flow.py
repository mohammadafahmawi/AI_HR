import json
import logging

from crewai.flow import Flow, start
from core.crews import AnswerEvaluationCrew
from core.models import InterviewSession, AnswerEvaluation
from core.utils import parse_json_output
from .schema import InterviewEvaluationState

logger = logging.getLogger(__name__)

VALID_RECOMMENDATIONS = {"hire", "hold", "reject"}


class InterviewEvaluationFlow(Flow[InterviewEvaluationState]):

    @start()
    async def evaluate_answers(self):
        result = await (
            AnswerEvaluationCrew().crew().kickoff_async(
                inputs={
                    "job_title": self.state.job_title,
                    "job_description": self.state.job_description,
                    "required_skills": self.state.required_skills,
                    "screening_report": self.state.screening_report,
                    "qa_pairs": self.state.qa_pairs,
                }
            )
        )
        try:
            self.state.evaluation_output = parse_json_output(result.raw)
        except json.JSONDecodeError:
            logger.exception("Invalid JSON returned by answer evaluator agent")
            self.state.evaluation_output = {"error": "Invalid JSON returned by answer evaluator agent"}
        return self.state.evaluation_output

    def _persist(self, session):
        output = self.state.evaluation_output or {}

        try:
            interview_score = float(output.get("interview_score", 0) or 0)
        except (TypeError, ValueError):
            interview_score = 0.0
        interview_score = max(0.0, min(100.0, interview_score))

        if session.screening_result is not None:
            screening_score = float(session.screening_result.score)
            final_score = round(0.4 * screening_score + 0.6 * interview_score, 1)
        else:
            final_score = round(interview_score, 1)

        recommendation = str(output.get("recommendation", "hold")).lower().strip()
        if recommendation not in VALID_RECOMMENDATIONS:
            recommendation = "hold"

        evaluation = AnswerEvaluation.objects.create(
            session=session,
            per_answer=output.get("answers", []),
            interview_score=interview_score,
            final_score=final_score,
            strengths=output.get("strengths", []),
            concerns=output.get("concerns", []),
            final_recommendation=recommendation,
            summary=output.get("summary", ""),
            raw_report=output,
        )

        session.status = InterviewSession.Status.EVALUATED
        session.save()
        return evaluation

    def kickoff(self, session_id):
        session = InterviewSession.objects.select_related(
            "job_position", "screening_result"
        ).get(pk=session_id)

        self.state.session_id = session.id
        self.state.job_title = session.job_position.title
        self.state.job_description = session.job_position.description
        self.state.required_skills = ", ".join(session.job_position.required_skills or [])
        if session.screening_result is not None:
            self.state.screening_report = json.dumps(session.screening_result.raw_report)

        self.state.qa_pairs = "\n\n".join(
            f"Q{answer.order} ({answer.category}): {answer.question_text}\nA{answer.order}: {answer.answer_text}"
            for answer in session.answers.all()
        )

        super().kickoff()
        return self._persist(session)