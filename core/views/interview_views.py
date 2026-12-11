import logging

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from core.models import Candidate, InterviewSession, JobPosition
from core.serializers.hr_serializers import (
    AnswerEvaluationSerializer,
    InterviewSessionSerializer,
    RecordAnswerSerializer,
    SendInterviewSerializer,
)
from core.services import InterviewSessionService
from core.services.whatsapp import WhatsAppService

logger = logging.getLogger(__name__)


@api_view(["POST"])
def send_interview(request):
    serializer = SendInterviewSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {
                "success": False,
                "message": "Validation failed.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    candidate = get_object_or_404(Candidate, pk=serializer.validated_data["candidate_id"])
    job_position = get_object_or_404(JobPosition, pk=serializer.validated_data["job_position_id"])

    try:
        session, invite_text = InterviewSessionService.send_invite(candidate, job_position)
    except ValueError as exc:
        return Response(
            {"success": False, "message": str(exc)},
            status=status.HTTP_400_BAD_REQUEST
        )
    except Exception:
        logger.exception("Sending interview failed")
        return Response(
            {"success": False, "message": "Something went wrong."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    warning = None
    if WhatsAppService.can_send():
        try:
            result = WhatsAppService.send("whatsapp:" + session.candidate_number, invite_text)
            if not result.ok:
                warning = f"Invite not delivered: {result.error_msg}"
        except Exception as exc:
            logger.exception("Invite send failed")
            warning = f"Invite not delivered: {exc}"

    body = {
        "success": True,
        "message": "Interview created successfully.",
        "data": {
            "session": InterviewSessionSerializer(session).data,
            "invite_text": invite_text,
        },
    }
    if warning:
        body["warning"] = warning
    return Response(body, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def interview_session_detail(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)
    return Response(
        {
            "success": True,
            "message": "Interview session retrieved successfully.",
            "data": InterviewSessionSerializer(session).data
        },
        status=status.HTTP_200_OK
    )


@api_view(["POST"])
def record_answer(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)

    serializer = RecordAnswerSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {
                "success": False,
                "message": "Validation failed.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        result = InterviewSessionService.record_reply(session, serializer.validated_data["text"])
    except ValueError as exc:
        return Response(
            {"success": False, "message": str(exc)},
            status=status.HTTP_400_BAD_REQUEST
        )
    except Exception:
        logger.exception("Recording answer failed")
        return Response(
            {"success": False, "message": "Something went wrong."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response(
        {
            "success": True,
            "message": "Reply recorded successfully.",
            "data": {
                "reply": result["reply"],
                "finished": result["finished"],
                "status": session.status,
            },
        },
        status=status.HTTP_200_OK
    )


@api_view(["POST"])
def evaluate_interview(request, pk):
    session = get_object_or_404(InterviewSession, pk=pk)

    try:
        evaluation = InterviewSessionService.evaluate(session)
    except ValueError as exc:
        return Response(
            {"success": False, "message": str(exc)},
            status=status.HTTP_400_BAD_REQUEST
        )
    except Exception:
        logger.exception("Interview evaluation failed")
        return Response(
            {"success": False, "message": "Something went wrong."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response(
        {
            "success": True,
            "message": "Interview evaluated successfully.",
            "data": AnswerEvaluationSerializer(evaluation).data
        },
        status=status.HTTP_201_CREATED
    )