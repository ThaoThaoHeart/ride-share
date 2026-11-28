from django.urls import path

from trips import views

urlpatterns = [
    path("", views.TripListCreateView.as_view(), name="trip-list-create"),
    path(
        "<int:trip_id>/transition/",
        views.TripTransitionView.as_view(),
        name="trip-transition",
    ),
]
