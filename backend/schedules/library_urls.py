from django.urls import path

from .views import ScheduleLibraryView

urlpatterns = [
    path(
        "library/",
        ScheduleLibraryView.as_view(),
        name="schedule-library",
    ),
]
