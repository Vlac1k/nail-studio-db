from rest_framework.permissions import BasePermission


class IsAdminOrOwnMaster(BasePermission):
    """Администратор видит все записи, мастер - только свои."""

    message = "Запись недоступна этому пользователю."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in ("admin", "master")
        )

    def has_object_permission(self, request, view, obj):
        if request.user.role == "admin":
            return True
        return request.user.role == "master" and obj.master_id == request.user.master_id


class IsAdminOrOwnMasterResult(IsAdminOrOwnMaster):
    """Администратор и мастер своей записи могут отмечать результат визита."""


class IsAdminOnly(BasePermission):
    message = "Операция доступна только администратору."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) == "admin"
        )
