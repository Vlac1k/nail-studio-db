from django.urls import path
from reports.views import (
    WeeklyMasterLoadView,
    MaterialForecastView,
    RefreshServiceStatsView,
)

urlpatterns = [
    path(
        "weekly-master-load/",
        WeeklyMasterLoadView.as_view(),
        name="report-weekly-master-load",
    ),
    path(
        "material-forecast/",
        MaterialForecastView.as_view(),
        name="report-material-forecast",
    ),
    path(
        "refresh/",
        RefreshServiceStatsView.as_view(),
        name="report-refresh",
    ),
]
