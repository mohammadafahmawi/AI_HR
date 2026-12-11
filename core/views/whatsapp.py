import logging
import threading

from django.conf import settings
from django.db import close_old_connections
from django.http import HttpResponse, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from core.models import InterviewSession
from core.services import InterviewSessionService
from core.services.whatsapp import WhatsAppService, split_message

logger = logging.getLogger(__name__)


def build_twiml_reply(text: str = "") -> HttpResponse:
    """Reply inside the webhook response (no REST API call needed)."""
    from twilio.twiml.messaging_response import MessagingResponse

    response = MessagingResponse()
    for piece in split_message(text):
        response.message(piece)
    return HttpResponse(str(response), content_type="application/xml")


def is_valid_twilio_request(request) -> bool:
    """Optional signature check. Turn on with TWILIO_VALIDATE_SIGNATURE = True.

    Behind ngrok or a proxy, set TWILIO_WEBHOOK_URL to the exact URL you put in
    Twilio, otherwise the signature will not match.
    """
    if not getattr(settings, "TWILIO_VALIDATE_SIGNATURE", False):
        return True
    from twilio.request_validator import RequestValidator

    url = getattr(settings, "TWILIO_WEBHOOK_URL", "") or request.build_absolute_uri()
    signature = request.META.get("HTTP_X_TWILIO_SIGNATURE", "")
    return RequestValidator(settings.TWILIO_AUTH_TOKEN).validate(url, request.POST.dict(), signature)


def run_pipeline_in_background(user_number: str, parsed, bot_number: str = "") -> None:
    close_old_connections()
    try:
        try:
            reply_text = WhatsAppService.handle(parsed, user_number)  # runs the AI agents
        except Exception:  # noqa: BLE001
            logger.exception("Background WhatsApp job failed")
            reply_text = "⚠️ Sorry, the screening job failed. Please try again."

        result = WhatsAppService.send(user_number, reply_text, from_=bot_number or None)
        if not result.ok:
            logger.error(
                "Could not deliver screening result to %s (code=%s): %s",
                user_number, result.error_code, result.error_msg,
            )
    finally:
        close_old_connections()


def run_evaluation_in_background(session_id: int) -> None:
    close_old_connections()
    try:
        session = InterviewSession.objects.select_related("candidate").get(pk=session_id)
        try:
            evaluation = InterviewSessionService.evaluate(session)
            WhatsAppService.send(
                session.hr_number,
                InterviewSessionService.format_evaluation_for_hr(evaluation),
            )
        except Exception:  # noqa: BLE001
            logger.exception("Background interview evaluation failed")
            WhatsAppService.send(
                session.hr_number,
                f"⚠️ Evaluation failed for {session.candidate.full_name}.",
            )
    finally:
        close_old_connections()


@method_decorator(csrf_exempt, name="dispatch")
class TwilioWhatsAppWebhookView(View):

    def get(self, request, *args, **kwargs):
        return HttpResponse("WhatsApp webhook is live. Set this URL in Twilio.")

    def post(self, request, *args, **kwargs):
        if not is_valid_twilio_request(request):
            logger.warning("Rejected WhatsApp webhook with a bad Twilio signature")
            return HttpResponseForbidden("Invalid signature")

        message_text = request.POST.get("Body", "")
        user_number = request.POST.get("From", "")  # the user
        bot_number = request.POST.get("To", "")     # the number the user messaged
        logger.info("WhatsApp in | from=%s to=%s | %r", user_number, bot_number, message_text[:80])

        session = InterviewSessionService.find_active_session(user_number)
        if session is not None:
            result = InterviewSessionService.record_reply(session, message_text)
            if result["finished"] and WhatsAppService.can_send():
                threading.Thread(
                    target=run_evaluation_in_background,
                    args=(session.id,),
                    daemon=True,
                ).start()
            return build_twiml_reply(result["reply"])

        parsed = WhatsAppService.parse(message_text)
        can_reply_later = WhatsAppService.can_send() and bool(user_number)

        if WhatsAppService.is_slow(parsed) and can_reply_later:
            threading.Thread(
                target=run_pipeline_in_background,
                args=(user_number, parsed, bot_number),
                daemon=True,
            ).start()
            return build_twiml_reply(
                "⏳ Screening started. I'll send the report and interview "
                "questions here in a moment."
            )

        try:
            reply_text = WhatsAppService.handle(parsed, user_number)
        except Exception:  # noqa: BLE001
            logger.exception("WhatsApp handler failed")
            reply_text = "⚠️ Sorry, something went wrong. Please try again."
        return build_twiml_reply(reply_text)