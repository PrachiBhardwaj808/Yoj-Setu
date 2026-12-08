# app/services/sms_service.py
#
# SMS Service Abstraction — handles sending OTP via configured SMS provider.
# Never logs plaintext OTPs when OTP_DEV_MODE is disabled, and never simulates
# delivery when a production SMS provider is requested without implementation.

import logging
from app.config import SMS_PROVIDER, SMS_API_KEY, OTP_DEV_MODE

logger = logging.getLogger(__name__)


def _mask_phone(phone: str) -> str:
    s = (phone or "").strip()
    if len(s) <= 4:
        return "****"
    return f"{'*' * (len(s) - 4)}{s[-4:]}"


def send_otp(phone: str, otp_code: str, purpose: str = "AUTHENTICATION") -> None:
    """
    Dispatches an OTP SMS using the configured SMS provider.
    Only prints development OTP output when BOTH OTP_DEV_MODE=true and SMS_PROVIDER='development'.
    """
    if OTP_DEV_MODE and SMS_PROVIDER == "development":
        print("\n" + "=" * 48)
        print("      YOJSETU [DEV ONLY] OTP DISPATCH LOG       ")
        print("=" * 48)
        print(f"  Phone:   {_mask_phone(phone)}")
        print(f"  Purpose: {purpose}")
        print(f"  OTP:     {otp_code}")
        print("  Expiry:  5 minutes")
        print("=" * 48 + "\n")
        return

    if SMS_PROVIDER == "development" and not OTP_DEV_MODE:
        logger.warning(
            "OTP dispatch blocked: OTP_DEV_MODE=false while SMS_PROVIDER='development' (no real SMS gateway configured)."
        )
        raise RuntimeError("SMS gateway is not configured for production OTP delivery.")

    if not SMS_API_KEY:
        raise RuntimeError(f"SMS provider '{SMS_PROVIDER}' requires SMS_API_KEY configuration.")

    raise NotImplementedError(
        f"External SMS provider '{SMS_PROVIDER}' is not implemented in this build."
    )
