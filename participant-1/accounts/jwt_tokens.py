from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings

ALGORITHM = "HS256"


def issue_token(account):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(account.id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_LIFETIME_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token):
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub"]},
    )
