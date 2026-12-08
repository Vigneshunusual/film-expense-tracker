from django.urls import path

from .views import (
    DepartmentBudgetListCreateView,
    ProductionBudgetOverviewView,
)

urlpatterns = [
    path(
        "",
        ProductionBudgetOverviewView.as_view(),
        name="production-budget-overview",
    ),
    path(
        "departments/",
        DepartmentBudgetListCreateView.as_view(),
        name="department-budget-list-create",
    ),
]