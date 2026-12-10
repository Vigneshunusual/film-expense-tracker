from django.urls import path

from .views import (
    DepartmentBudgetListCreateView,
    DepartmentBudgetManageView,
    DepartmentBudgetRestoreView,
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
    path(
        "departments/<int:department_id>/",
        DepartmentBudgetManageView.as_view(),
        name="department-budget-manage",
    ),
    path(
        "departments/<int:department_id>/restore/",
        DepartmentBudgetRestoreView.as_view(),
        name="department-budget-restore",
    ),
]