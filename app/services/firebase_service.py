"""Checks phone numbers that the app verified with a Firebase SMS code.

Firebase sends the code and checks it. The app then gets a token signed by Google holding
the number, and only that token is trusted here, never a number the app sends by itself.
"""
import logging

from google.auth import exceptions
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from app.core.config import config

log = logging.getLogger(__name__)


class Unavailable(Exception):
    """The check could not be done now. The text is safe to show."""


def verified_phone(token):
    """The number the token proves, like +919876543210. ValueError if it proves nothing."""
    if not config.FIREBASE_PROJECT_ID:
        log.error("The app sent a verified number, but FIREBASE_PROJECT_ID is not set in .env")
        raise Unavailable("Your number can't be checked right now. Please try again later")
    if not isinstance(token, str) or not token:
        raise ValueError("Verify your number with a code first. Update the app if it doesn't ask for one")
    try:
        # Checks Google's signature, the project and the expiry time.
        claims = id_token.verify_firebase_token(token, Request(), audience=config.FIREBASE_PROJECT_ID, clock_skew_in_seconds=30)
    except exceptions.TransportError:
        log.warning("Google's keys for checking phone numbers could not be loaded")
        raise Unavailable("Your number can't be checked right now. Please try again") from None
    except (ValueError, exceptions.GoogleAuthError) as e:
        log.warning("A phone number token was refused: %s", type(e).__name__)
        raise ValueError("Your number could not be verified. Please ask for a new code") from None
    phone = claims.get("phone_number")
    if claims.get("iss") != f"https://securetoken.google.com/{config.FIREBASE_PROJECT_ID}" or not phone:
        raise ValueError("Your number could not be verified. Please ask for a new code")
    return phone
