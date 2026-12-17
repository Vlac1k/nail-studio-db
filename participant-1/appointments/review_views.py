from rest_framework import status, viewsets
from rest_framework.response import Response

from accounts.permissions import IsAdminOrReadOnly
from api.db import db_actor
from appointments.models import Review
from appointments.review_serializers import (
    ReviewCreateSerializer,
    ReviewReadSerializer,
    ReviewUpdateSerializer,
)


class ReviewViewSet(viewsets.ModelViewSet):
    queryset = Review.objects.select_related(
        "appointment__master",
        "appointment__client",
        "appointment__service",
    ).all()
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = {
        "appointment": ["exact"],
        "rating": ["exact", "gte", "lte"],
        "created_at": ["gte", "lte"],
    }
    ordering_fields = ["id", "rating", "created_at"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role == "master":
            queryset = queryset.filter(
                appointment__master_id=self.request.user.master_id
            )
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return ReviewCreateSerializer
        if self.action in ("update", "partial_update"):
            return ReviewUpdateSerializer
        return ReviewReadSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with db_actor(request):
            self.perform_create(serializer)
        review = self.get_queryset().get(pk=serializer.instance.pk)
        return Response(
            ReviewReadSerializer(review).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(
            instance,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        with db_actor(request):
            self.perform_update(serializer)
        review = self.get_queryset().get(pk=instance.pk)
        return Response(ReviewReadSerializer(review).data)

    def partial_update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        with db_actor(request):
            instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
