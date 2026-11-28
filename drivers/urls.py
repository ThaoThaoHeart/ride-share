from django.urls import path

from . import views

urlpatterns = [
    path("location/", views.DriverLocationView.as_view(), name="driver-location"),
    path("availability/", views.DriverAvailabilityView.as_view(), name="driver-availability"),
]
