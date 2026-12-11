from rest_framework import mixins, viewsets


class NoDeleteModelViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """CRUD без удаления.
    У роли приложения нет права DELETE на справочники, поэтому вместо удаления используется is_active=false.
    """
