import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { AlertCircle, Clapperboard, RefreshCw } from "lucide-react";

import AddCustomDepartmentModal from "../../components/budgets/AddCustomDepartmentModal";
import BudgetActionBar from "../../components/budgets/BudgetActionBar";
import BudgetDepartmentList from "../../components/budgets/BudgetDepartmentList";
import BudgetDepartmentToolbar from "../../components/budgets/BudgetDepartmentToolbar";
import BudgetReadOnlyBanner from "../../components/budgets/BudgetReadOnlyBanner";
import BudgetSummaryCards from "../../components/budgets/BudgetSummaryCards";
import ProductionStatusBadge from "../../components/productions/Details/ProductionStatusBadge";
import ProductionToast from "../../components/productions/shared/ProductionToast";
import { useAuth } from "../../context/AuthContext";
import useBudgetDraft from "../../hooks/budgets/useBudgetDraft";
import useBudgetOverview from "../../hooks/budgets/useBudgetOverview";
import {
  createCustomDepartment,
  saveProductionBudgets,
} from "../../services/budgetService";
import { getAllocationStatusMeta } from "../../utils/budgetUtils";
import { extractApiErrorMessage } from "../../utils/productionUtils";

function BudgetDashboardContent({ selectedProduction, userRole }) {
  const productionId = selectedProduction.id;
  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [isCustomModalOpen, setIsCustomModalOpen] = useState(false);
  const [toast, setToast] = useState(null);

  const onOverviewLoadedRef = useRef(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const handleOverviewLoaded = useCallback((data) => {
    setSaveError("");
    onOverviewLoadedRef.current?.(data);
  }, []);

  const {
    overview,
    setOverview,
    isLoading,
    loadError,
    refreshOverview,
    appendCustomDepartment,
  } = useBudgetOverview(productionId, {
    onOverviewLoaded: handleOverviewLoaded,
  });

  const {
    applyOverviewState,
    registerCustomDepartmentDraft,
    resetDraft,
    searchQuery,
    setSearchQuery,
    filterMode,
    setFilterMode,
    totalDeptCount,
    allocatedCountAll,
    unallocatedCountAll,
    allocatedRows,
    unallocatedRows,
    isBudgetConfigured,
    totalBudgetPaise,
    liveTotalAllocatedPaise,
    liveUnallocatedPaise,
    isOverBudget,
    excessPaise,
    liveAllocationStatus,
    dirtyItems,
    isDirty,
    hasInputErrors,
    registerInputRef,
    handleAmountChange,
    handleAmountBlur,
  } = useBudgetDraft(overview);

  useEffect(() => {
    onOverviewLoadedRef.current = applyOverviewState;
  }, [applyOverviewState]);

  const summary = overview?.summary || null;
  const departments = Array.isArray(overview?.departments)
    ? overview.departments
    : [];

  const effectiveStatus =
    summary?.production_status || selectedProduction?.status || "";
  const isStatusReadOnly =
    Boolean(summary?.is_read_only) ||
    effectiveStatus === "COMPLETED" ||
    effectiveStatus === "ARCHIVED";
  const isReadOnly = !canEditByRole || isStatusReadOnly;
  const isAllocationEditable = !isReadOnly && isBudgetConfigured;

  const statusMeta = getAllocationStatusMeta(liveAllocationStatus);
  const existingDepartmentNames = departments.map((dept) => dept.name);

  const handleRowAmountChange = useCallback(
    (rowKey, currentEffectivePaise, event) => {
      if (saveError) {
        setSaveError("");
      }
      handleAmountChange(rowKey, currentEffectivePaise, event);
    },
    [saveError, handleAmountChange]
  );

  const handleCancelChanges = () => {
    resetDraft();
    setSaveError("");
    setToast({
      id: Date.now(),
      type: "info",
      title: "Changes discarded",
      message: "Restored department allocations to the last saved values.",
    });
  };

  const handleSaveChanges = async () => {
    if (
      dirtyItems.length === 0 ||
      hasInputErrors ||
      isOverBudget ||
      !isBudgetConfigured ||
      isSaving
    ) {
      return;
    }

    try {
      setIsSaving(true);
      setSaveError("");
      const updatedOverview = await saveProductionBudgets(
        productionId,
        dirtyItems
      );
      if (!isMountedRef.current) {
        return;
      }
      setOverview(updatedOverview);
      applyOverviewState(updatedOverview);
      setToast({
        id: Date.now(),
        type: "success",
        title: "Budget saved",
        message: "Department allocations updated successfully.",
      });
    } catch (err) {
      if (!isMountedRef.current) {
        return;
      }
      const message = extractApiErrorMessage(
        err,
        "Unable to save budget allocations."
      );
      setSaveError(message);
      setToast({
        id: Date.now(),
        type: "error",
        title: "Save failed",
        message,
      });
    } finally {
      if (isMountedRef.current) {
        setIsSaving(false);
      }
    }
  };

    const handleCreateCustomDepartment = async (
    departmentName,
    description = ""
  ) => {
    const created = await createCustomDepartment(
      productionId,
      departmentName,
      description
    );
    if (!isMountedRef.current) {
      return;
    }

    const newRow = appendCustomDepartment(created);
    registerCustomDepartmentDraft(newRow);

    setToast({
      id: Date.now(),
      type: "success",
      title: "Custom department added",
      message: `${created.name} added to ${
        selectedProduction?.name || "this production"
      }.`,
    });
  };

    return (
    <div className="mx-auto max-w-5xl space-y-6 pb-8">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-start gap-3.5 sm:items-center">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-foreground shadow-xs"
            aria-hidden="true"
          >
            <Clapperboard size={22} />
          </div>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-xl font-bold tracking-tight sm:text-2xl">
                Production Budget
              </h1>
              <ProductionStatusBadge status={effectiveStatus} />
              {overview && (
                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${statusMeta.badgeClass}`}
                >
                  {statusMeta.label}
                </span>
              )}
            </div>

            <p className="mt-1 truncate text-sm text-muted-foreground">
              {summary?.production_name || selectedProduction.name} ·{" "}
              <span className="font-mono text-xs">
                {summary?.production_code || selectedProduction.code}
              </span>
            </p>
          </div>
        </div>

        <button
          type="button"
          disabled={isLoading || isSaving || isDirty}
          onClick={refreshOverview}
          title={
            isDirty
              ? "Save or cancel unsaved changes before refreshing"
              : "Refresh budget overview"
          }
          className="inline-flex h-9 w-fit items-center gap-2 rounded-xl border border-border bg-background px-3.5 text-sm font-medium transition-colors hover:bg-accent disabled:opacity-50"
        >
          <RefreshCw size={15} className={isLoading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {/* Loading State */}
      {isLoading && !overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {[1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-24 animate-pulse rounded-2xl border border-border bg-card p-5"
              />
            ))}
          </div>
          <div className="h-64 animate-pulse rounded-2xl border border-border bg-card" />
        </div>
      )}

      {/* Load / Refresh Error State */}
      {!isLoading && loadError && (
        <div className="rounded-2xl border border-destructive/30 bg-card p-6">
          <div className="flex items-start gap-3">
            <AlertCircle
              size={20}
              className="mt-0.5 shrink-0 text-destructive"
            />
            <div>
              <h2 className="text-sm font-semibold text-destructive">
                {overview
                  ? "Unable to refresh budget overview"
                  : "Failed to load budget overview"}
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">{loadError}</p>
              <button
                type="button"
                onClick={refreshOverview}
                className="mt-3 inline-flex h-8 items-center rounded-lg border border-border px-3 text-xs font-medium hover:bg-accent"
              >
                Try Again
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Dashboard */}
      {overview && (
        <>
          <BudgetSummaryCards
            isBudgetConfigured={isBudgetConfigured}
            totalBudgetPaise={totalBudgetPaise}
            liveTotalAllocatedPaise={liveTotalAllocatedPaise}
            liveUnallocatedPaise={liveUnallocatedPaise}
            isOverBudget={isOverBudget}
          />

          <BudgetReadOnlyBanner
            productionId={productionId}
            effectiveStatus={effectiveStatus}
            userRole={userRole}
            canEditByRole={canEditByRole}
            isStatusReadOnly={isStatusReadOnly}
            isReadOnly={isReadOnly}
            isBudgetConfigured={isBudgetConfigured}
            isOverBudget={isOverBudget}
            excessPaise={excessPaise}
            saveError={saveError}
          />

          <section className="space-y-4">
            <BudgetDepartmentToolbar
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              filterMode={filterMode}
              onFilterChange={setFilterMode}
              totalDeptCount={totalDeptCount}
              allocatedCount={allocatedCountAll}
              unallocatedCount={unallocatedCountAll}
              isReadOnly={isReadOnly}
              isSaving={isSaving}
              onOpenCustomModal={() => setIsCustomModalOpen(true)}
            />

            <BudgetDepartmentList
              allocatedRows={allocatedRows}
              unallocatedRows={unallocatedRows}
              searchQuery={searchQuery}
              filterMode={filterMode}
              isAllocationEditable={isAllocationEditable}
              isSaving={isSaving}
              registerInputRef={registerInputRef}
              onAmountChange={handleRowAmountChange}
              onAmountBlur={handleAmountBlur}
            />
          </section>

          <BudgetActionBar
            isReadOnly={isReadOnly}
            isDirty={isDirty}
            dirtyCount={dirtyItems.length}
            hasInputErrors={hasInputErrors}
            isOverBudget={isOverBudget}
            excessPaise={excessPaise}
            isBudgetConfigured={isBudgetConfigured}
            isSaving={isSaving}
            onCancel={handleCancelChanges}
            onSave={handleSaveChanges}
          />
        </>
      )}

      <AddCustomDepartmentModal
        isOpen={isCustomModalOpen}
        productionName={summary?.production_name || selectedProduction.name}
        existingDepartmentNames={existingDepartmentNames}
        onClose={() => setIsCustomModalOpen(false)}
        onCreate={handleCreateCustomDepartment}
      />

      <ProductionToast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}

export default function BudgetDashboard() {
  const { selectedProduction } = useOutletContext() || {};
  const { organization } = useAuth();
  const userRole = organization?.role || "";

  if (!selectedProduction) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-border bg-card p-8 text-center shadow-xs">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground">
            <Clapperboard size={22} />
          </div>
          <h1 className="mt-4 text-lg font-semibold">No Production Selected</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Select or create a production in Productions first to manage
            department budgets.
          </p>
          <Link
            to="/productions"
            className="mt-5 inline-flex h-9 items-center justify-center rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
          >
            Go to Productions
          </Link>
        </div>
      </div>
    );
  }

  return (
    <BudgetDashboardContent
      key={selectedProduction.id}
      selectedProduction={selectedProduction}
      userRole={userRole}
    />
  );
}