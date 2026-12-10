from rest_framework.permissions import BasePermission


def _role(request):
    user = request.user
    return getattr(user, "role", None) if user and user.is_authenticated else None


class IsAdmin(BasePermission):
    message = "Доступно только администратору."

    def has_permission(self, request, view):
        return _role(request) == "admin"


class IsMaster(BasePermission):
    message = "Доступно только мастеру."

    def has_permission(self, request, view):
        return _role(request) == "master"


class IsAdminOrMaster(BasePermission):
    def has_permission(self, request, view):
        return _role(request) in ("admin", "master")
