"""
WhatsApp bot service: parse a message, run the command, format the reply,
and send replies through Twilio.

Settings used (settings.py / .env):
    TWILIO_ACCOUNT_SID    = "ACxxxxxxxx..."
    TWILIO_AUTH_TOKEN     = "xxxxxxxx..."
    TWILIO_WHATSAPP_FROM  = "+17372212163"   # or "whatsapp:+1737..." or a Messaging Service "MG..."
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

from django.conf import settings

from core.services.interview_session_service import InterviewSessionService
from core.services.pipeline_service import PipelineService, ResolutionError

logger = logging.getLogger(__name__)

# Twilio caps a WhatsApp body at 1600 characters; stay safely under it.
MAX_WHATSAPP_CHARS = 1500

HELP_TEXT = (
    "AI-HRMS bot\n\n"
    "Send one of these:\n"
    "  run <candidate> ; <job>  -> screen + interview questions\n"
    "  get <candidate> ; <job>  -> fetch the latest stored results\n"
    "  send <candidate> ; <job> -> send the interview to the candidate\n\n"
    "Candidate and job can be an id or a name.\n"
    "Examples:\n"
    "  run Jane Doe ; Backend Engineer\n"
    "  get 1 ; 2"
)


@dataclass
class ParsedCommand:
    action: Optional[str] = None   # "run" | "get" | "send" | "help" | None (invalid)
    candidate_ref: str = ""        # id or name of the candidate
    job_ref: str = ""              # id or name of the job
    error: str = ""                # a message to show if we couldn't understand


@dataclass
class SendResult:
    ok: bool
    sids: list = field(default_factory=list)
    error_code: Optional[int] = None
    error_msg: str = ""


# ---------------------------------------------------------------------------
# Text and number helpers
# ---------------------------------------------------------------------------
def split_message(text: str, limit: int = MAX_WHATSAPP_CHARS) -> list:
    """Split long text into parts <= limit, breaking at paragraphs, lines or spaces."""
    text = (text or "").strip()
    if not text:
        return []
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    parts.append(text)
    return parts


def to_whatsapp_address(number: str) -> str:
    """Normalise a number to 'whatsapp:+<digits>'.

    Accepts 'whatsapp:+962...', 'whatsapp:whatsapp:+962...', '+962 78-623...',
    '00962...', '962...'. Raises ValueError if it is not a valid number.
    """
    raw = (number or "").strip()
    raw = re.sub(r"^(whatsapp:)+", "", raw, flags=re.IGNORECASE)
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not digits.startswith("+"):
        digits = "+" + digits
    if not re.fullmatch(r"\+\d{8,15}", digits):
        raise ValueError(f"Invalid phone number: {number!r}")
    return f"whatsapp:{digits}"


@lru_cache(maxsize=1)
def _twilio_client():
    from twilio.rest import Client

    return Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


class WhatsAppService:
    # ------------------------------------------------------------------
    # 1. PARSE — understand what the user typed
    # ------------------------------------------------------------------
    @staticmethod
    def parse(body: str) -> ParsedCommand:
        """Read the raw message text and return a ParsedCommand."""
        text = (body or "").strip()

        if not text or text.lower() == "help":
            return ParsedCommand(action="help")

        first_word, _, rest = text.partition(" ")
        if first_word.lower() in ("run", "get", "send"):
            action = first_word.lower()
            text = rest.strip()
        else:
            action = None

        if ";" not in text:
            return ParsedCommand(
                action=None,
                error=(
                    "Please separate the candidate and job with ';'.\n"
                    "Example: run Jane Doe ; Backend Engineer"
                ),
            )

        candidate_ref, _, job_ref = text.partition(";")
        candidate_ref = candidate_ref.strip()
        job_ref = job_ref.strip()

        if not candidate_ref or not job_ref:
            return ParsedCommand(
                action=None,
                error="I need BOTH a candidate and a job.\nExample: run 1 ; 2",
            )

        if action is None:
            both_are_ids = candidate_ref.isdigit() and job_ref.isdigit()
            action = "get" if both_are_ids else "run"

        return ParsedCommand(action=action, candidate_ref=candidate_ref, job_ref=job_ref)

    # ------------------------------------------------------------------
    # 2. HANDLE — do the work and return the reply text
    # ------------------------------------------------------------------
    @staticmethod
    def handle(parsed: ParsedCommand, from_number: str = "") -> str:
        """Run the parsed command and return a single string to send back."""
        if parsed.action == "help":
            return HELP_TEXT
        if parsed.error:
            return "⚠️ " + parsed.error + "\n\nSend 'help' for usage."

        try:
            candidate = PipelineService.resolve_candidate(parsed.candidate_ref)
            job = PipelineService.resolve_job(parsed.job_ref)
        except ResolutionError as exc:
            return "⚠️ " + str(exc)

        if parsed.action == "send":
            if not WhatsAppService.can_send():
                return "Twilio is not configured, so I can't message the candidate."
            try:
                session, invite = InterviewSessionService.send_invite(
                    candidate, job, hr_number=from_number
                )
            except ValueError as exc:
                return "⚠️ " + str(exc)
            WhatsAppService.send("whatsapp:" + session.candidate_number, invite)
            return (
                f"✅ Interview sent to {candidate.full_name} "
                f"({session.total_questions} questions). I'll message you when it's scored."
            )

        try:
            if parsed.action == "get":
                screening, questions = PipelineService.latest(candidate, job)
                if screening is None:
                    return (
                        f"No screening found yet for {candidate.full_name} / {job.title}.\n"
                        f"Send: run {candidate.id} ; {job.id}"
                    )
            else:  # "run" — calls the AI agents, can be slow
                screening, questions = PipelineService.run(candidate, job)
        except ValueError as exc:
            # Expected problems (e.g. no resume uploaded) — safe to show.
            return "⚠️ " + str(exc)
        except Exception:  # noqa: BLE001
            logger.exception("WhatsApp pipeline failed")
            return "⚠️ Something went wrong while processing your request. Please try again later."

        if screening is None:
            return (
                f"⚠️ The pipeline finished but no results were saved for "
                f"{candidate.full_name} / {job.title}."
            )

        return WhatsAppService.format_results(candidate, job, screening, questions)

    # ------------------------------------------------------------------
    # 3. FORMAT — build the reply text
    # ------------------------------------------------------------------
    @staticmethod
    def format_results(candidate, job, screening, questions) -> str:
        """Build the reply: the screening summary, then the interview questions."""
        text = _format_screening(candidate, job, screening)
        if questions is not None:
            text += "\n\n" + _format_questions(candidate, job, questions)
        else:
            text += "\n\nNo interview questions: the candidate was rejected at screening."
        return text

    # ------------------------------------------------------------------
    # 4. SEND — helpers used by the view
    # ------------------------------------------------------------------
    @staticmethod
    def is_slow(parsed: ParsedCommand) -> bool:
        """'run' calls the AI agents and can take a while. Everything else is fast."""
        return parsed.action == "run"

    @staticmethod
    def can_send() -> bool:
        """True only if Twilio credentials are configured so we CAN send replies."""
        return bool(
            getattr(settings, "TWILIO_ACCOUNT_SID", "")
            and getattr(settings, "TWILIO_AUTH_TOKEN", "")
        )

    @staticmethod
    def send(to: str, text: str, from_: Optional[str] = None) -> SendResult:
        """
        Send a free-form reply with Twilio's REST API. Never raises.

        ``from_`` should be the number the user messaged (the webhook's "To").
        Free-form replies only work from that number within 24 hours of the
        user's last message; anything else needs an approved template.
        """
        from twilio.base.exceptions import TwilioRestException

        if not WhatsAppService.can_send():
            logger.error("WhatsApp send skipped: TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN not set")
            return SendResult(ok=False, error_msg="Twilio credentials not configured")

        sender = (from_ or getattr(settings, "TWILIO_WHATSAPP_FROM", "") or "").strip()
        try:
            to_number = to_whatsapp_address(to)
            if sender.startswith("MG"):
                sender_kwargs = {"messaging_service_sid": sender}
            else:
                sender_kwargs = {"from_": to_whatsapp_address(sender)}
        except ValueError as exc:
            logger.error("WhatsApp send skipped: %s (from=%r, to=%r)", exc, sender, to)
            return SendResult(ok=False, error_msg=str(exc))

        client = _twilio_client()
        result = SendResult(ok=True)

        for number, piece in enumerate(split_message(text), start=1):
            if number > 1:
                time.sleep(3)
            try:
                message = client.messages.create(to=to_number, body=piece, **sender_kwargs)
                result.sids.append(message.sid)
                logger.info(
                    "WhatsApp sent part %d | sid=%s | %s -> %s",
                    number, message.sid, sender_kwargs, to_number,
                )
            except TwilioRestException as exc:
                logger.error(
                    "Twilio refused WhatsApp | %s -> %s | status=%s code=%s | %s | %s",
                    sender_kwargs, to_number, exc.status, exc.code, exc.msg,
                    getattr(exc, "more_info", ""),
                )
                return SendResult(ok=False, sids=result.sids,
                                  error_code=exc.code, error_msg=exc.msg)
            except Exception as exc:  # noqa: BLE001  (network errors etc.)
                logger.exception("Unexpected error sending WhatsApp to %s", to_number)
                return SendResult(ok=False, sids=result.sids, error_msg=str(exc))

        return result


# ---------------------------------------------------------------------------
# Private formatting helpers
# ---------------------------------------------------------------------------
def _format_screening(candidate, job, screening) -> str:
    """Turn a ScreeningResult row into a readable message."""
    strengths = ", ".join(map(str, screening.strengths)) if screening.strengths else "—"
    missing = ", ".join(map(str, screening.missing_skills)) if screening.missing_skills else "—"

    score = screening.score
    if score is not None and float(score).is_integer():
        score = int(score)

    return (
        f"*Screening* — {candidate.full_name} / {job.title}\n"
        f"Score: {score if score is not None else '—'}/100\n"
        f"Recommendation: {screening.get_recommendation_display()}\n"
        f"Strengths: {strengths}\n"
        f"Missing skills: {missing}\n"
        f"Summary: {screening.summary or '—'}"
    )


def _format_questions(candidate, job, questions) -> str:
    def block(title, items):
        """Format one group of questions as a numbered list."""
        if not items:
            return f"{title}:\n  —"
        lines = "\n".join(f"  {number}. {q}" for number, q in enumerate(items, start=1))
        return f"{title}:\n{lines}"

    return (
        f"*Interview questions* — {candidate.full_name} / {job.title}\n"
        + block("Technical", questions.technical_questions) + "\n"
        + block("Behavioral", questions.behavioral_questions) + "\n"
        + block("Follow-up", questions.follow_up_questions)
    )