from django.urls import path

from .views import (
    BuiltinDepartmentDescriptionUpdateView,
    DepartmentBudgetListCreateView,
    DepartmentBudgetManageView,
    DepartmentBudgetRestoreView,
    ProductionBudgetOverviewView,
    ProductionCustomDepartmentDetailView,
    ProductionCustomDepartmentListCreateView,
    ProductionCustomDepartmentRestoreView,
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
    path(
        "builtin-departments/<int:template_id>/description/",
        BuiltinDepartmentDescriptionUpdateView.as_view(),
        name="builtin-department-description-update",
    ),
    path(
        "custom-departments/",
        ProductionCustomDepartmentListCreateView.as_view(),
        name="production-custom-department-list-create",
    ),
    path(
        "custom-departments/<int:custom_dept_id>/",
        ProductionCustomDepartmentDetailView.as_view(),
        name="production-custom-department-detail",
    ),
    path(
        "custom-departments/<int:custom_dept_id>/restore/",
        ProductionCustomDepartmentRestoreView.as_view(),
        name="production-custom-department-restore",
    ),
]