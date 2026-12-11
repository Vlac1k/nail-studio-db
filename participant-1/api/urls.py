from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter
from catalog.views import (
    ClientViewSet,
    MasterServiceDeleteView,
    MasterServiceViewSet,
    MasterViewSet,
    MaterialViewSet,
    ServicePriceViewSet,
    ServiceViewSet,
)
from schedule.views import WorkIntervalViewSet

router = SimpleRouter()
router.register("clients", ClientViewSet, basename="client")
router.register("masters", MasterViewSet, basename="master")
router.register("services", ServiceViewSet, basename="service")
router.register("service-prices", ServicePriceViewSet, basename="service-price")
router.register("master-services", MasterServiceViewSet, basename="master-service")
router.register("materials", MaterialViewSet, basename="material")
router.register("work-intervals", WorkIntervalViewSet, basename="work-interval")

urlpatterns = [
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("auth/", include("accounts.urls")),
    path(
        "master-services/<int:master_id>/<int:service_id>/",
        MasterServiceDeleteView.as_view(),
    ),
    path("", include(router.urls)),
]
