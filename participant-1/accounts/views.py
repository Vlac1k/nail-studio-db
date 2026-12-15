from functools import cache

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.jwt_tokens import issue_token
from accounts.models import Account
from accounts.serializers import LoginSerializer, MeSerializer, TokenSerializer


@cache
def _dummy_hash():
    # Хеш-заглушка: пароль проверяется и для несуществующего логина,
    # чтобы время ответа не выдавало, есть ли такой пользователь.
    return make_password("dummy-password")


class LoginView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginSerializer,
        responses={200: TokenSerializer},
        auth=[],
        summary="Вход: логин и пароль → JWT",
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        account = Account.objects.filter(username=data["username"]).first()
        stored = account.password_hash if account else _dummy_hash()
        password_ok = check_password(data["password"], stored)
        if account is None or not account.is_active or not password_ok:
            raise AuthenticationFailed("Неверный логин или пароль.")
        return Response(
            {
                "access": issue_token(account),
                "token_type": "Bearer",
                "expires_in": settings.JWT_LIFETIME_MINUTES * 60,
            }
        )


class MeView(APIView):
    @extend_schema(responses=MeSerializer, summary="Текущий пользователь")
    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "master_id": user.master_id,
            }
        )
