from django.urls import path
from appointments.views import (
    AppointmentCollectionView,
    AppointmentDetailView,
    CancelAppointmentView,
    CompleteAppointmentView,
    FreeSlotsView,
    NoShowAppointmentView,
    RescheduleAppointmentView,
)

urlpatterns = [
    path("", AppointmentCollectionView.as_view(), name="appointment-list-create"),
    path("free-slots/", FreeSlotsView.as_view(), name="appointment-free-slots"),
    path(
        "<int:appointment_id>/",
        AppointmentDetailView.as_view(),
        name="appointment-detail",
    ),
    path(
        "<int:appointment_id>/reschedule/",
        RescheduleAppointmentView.as_view(),
        name="appointment-reschedule",
    ),
    path(
        "<int:appointment_id>/cancel/",
        CancelAppointmentView.as_view(),
        name="appointment-cancel",
    ),
    path(
        "<int:appointment_id>/complete/",
        CompleteAppointmentView.as_view(),
        name="appointment-complete",
    ),
    path(
        "<int:appointment_id>/no-show/",
        NoShowAppointmentView.as_view(),
        name="appointment-no-show",
    ),
]
