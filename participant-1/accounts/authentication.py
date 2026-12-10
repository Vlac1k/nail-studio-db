import jwt
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from accounts.jwt_tokens import decode_token
from accounts.models import Account


class AccountUser:
    """Пользователь запроса. Не django.contrib.auth.User: у нас своя таблица account."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, account):
        self.id = account.id
        self.pk = account.id
        self.username = account.username
        self.role = account.role
        self.master_id = account.master_id


class JWTAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Некорректный заголовок Authorization.")
        try:
            payload = decode_token(parts[1].decode())
            account_id = int(payload["sub"])
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Срок действия токена истёк.")
        except (jwt.InvalidTokenError, UnicodeError, TypeError, ValueError):
            raise AuthenticationFailed("Недействительный токен.")
        account = Account.objects.filter(pk=account_id, is_active=True).first()
        if account is None:
            raise AuthenticationFailed("Учётная запись не найдена или отключена.")
        return AccountUser(account), payload

    def authenticate_header(self, request):
        return self.keyword


class JWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "accounts.authentication.JWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
