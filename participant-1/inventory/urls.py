from rest_framework.routers import SimpleRouter
from inventory.views import StockBalanceViewSet, StockOperationViewSet

router = SimpleRouter()
router.register("balance", StockBalanceViewSet, basename="stock-balance")
router.register("operations", StockOperationViewSet, basename="stock-operation")

urlpatterns = router.urls
