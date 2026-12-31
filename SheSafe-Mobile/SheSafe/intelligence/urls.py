from django.urls import path
from . import views

urlpatterns = [
    path("", views.safety_map_page, name="safety_map"),
    path("dashboard/", views.intelligence_dashboard_page, name="intelligence_dashboard"),
]
