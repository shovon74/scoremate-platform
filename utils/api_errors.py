"""
Errors the API shows to students.

A student never sees a raw error: not the AI provider's message (an invalid
API key, a quota, a timeout) and not a Python exception. Instead:

- The full error goes to the server log with a short reference, e.g. "7F3A2C".
- The response is {"success": false, "code": ..., "error": <plain message>,
  "ref": <reference>} with a real HTTP status:
      400 bad_request      the student can fix it (missing question, too short)
      503 ai_busy          the AI service is rate limited or out of quota
      503 ai_unavailable   the AI service failed (bad key, timeout, bad reply)
      500 server_error     anything else
- The page shows "error" as it is, plus the reference in small text, so a
  student can quote it and the log line can be found.
"""
import logging
import secrets

from flask import jsonify

log = logging.getLogger(__name__)


class AIServiceError(Exception):
    """The AI service (Gemini) failed or gave a reply we cannot use.

    The message is for the log only. busy=True means rate limit or quota.
    """

    def __init__(self, message, busy=False):
        super().__init__(message)
        self.busy = busy


# What the student reads, by action
UNAVAILABLE = {
    'score': 'Scoring is not available right now. Please try again in a few minutes.',
    'generate': 'The model answer could not be made right now. Please try again in a few minutes.',
}
BUSY = 'ScoreMate is very busy right now. Please try again in a minute.'
SERVER = 'Something went wrong on our side. Please try again.'


def bad_request(message):
    """A problem the student can fix: say exactly what it is."""
    return jsonify({'success': False, 'code': 'bad_request', 'error': message}), 400


def server_error(action, exc):
    """Log exc in full, and return a plain message with a reference.

    action is 'score' or 'generate'.
    """
    ref = secrets.token_hex(3).upper()
    if isinstance(exc, AIServiceError):
        code = 'ai_busy' if exc.busy else 'ai_unavailable'
        message = BUSY if exc.busy else UNAVAILABLE.get(action, SERVER)
        status = 503
        log.error('AI service failed: action=%s ref=%s: %s', action, ref, exc, exc_info=exc)
    else:
        code, message, status = 'server_error', SERVER, 500
        log.error('Unexpected error: action=%s ref=%s', action, ref, exc_info=exc)
    return jsonify({'success': False, 'code': code, 'error': message, 'ref': ref}), status
