from rest_framework.permissions import SAFE_METHODS, BasePermission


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


class IsAdminOrReadOnly(BasePermission):
    """Читать могут админ и мастер, изменять только админ."""

    message = "Изменять данные может только администратор."

    def has_permission(self, request, view):
        role = _role(request)
        if request.method in SAFE_METHODS:
            return role in ("admin", "master")
        return role == "admin"
