from rest_framework import viewsets

from accounts.permissions import IsAdminOrReadOnly
from schedule.models import WorkInterval
from schedule.serializers import WorkIntervalSerializer


class WorkIntervalViewSet(viewsets.ModelViewSet):
    """Рабочие интервалы. Мастер видит только свои, менять может администратор."""

    queryset = WorkInterval.objects.all()
    serializer_class = WorkIntervalSerializer
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {
        "master": ["exact"],
        "starts_at": ["gte", "lte"],
        "ends_at": ["gte", "lte"],
    }
    ordering_fields = ["id", "starts_at", "master_id"]
    ordering = ["starts_at", "id"]

    def get_queryset(self):
        queryset = WorkInterval.objects.all()
        user = self.request.user
        if getattr(user, "role", None) == "master":
            queryset = queryset.filter(master_id=user.master_id)
        return queryset
