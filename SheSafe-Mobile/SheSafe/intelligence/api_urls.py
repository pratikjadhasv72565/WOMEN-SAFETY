from django.urls import path
from . import views

urlpatterns = [
    path("categories/", views.api_categories, name="intel_api_categories"),
    path("summary/", views.api_summary, name="intel_api_summary"),
    path("zones/", views.api_zones, name="intel_api_zones"),
    path("alerts/", views.api_alerts, name="intel_api_alerts"),
    path("services/", views.api_nearby_services, name="intel_api_services"),
    path("route-safety/", views.api_route_safety, name="intel_api_route_safety"),
]
