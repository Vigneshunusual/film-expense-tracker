import {
  AlertCircle,
  RotateCcw,
  Save,
  Search,
  Wallet,
  X,
} from "lucide-react";

import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

const FILTER_OPTIONS = [
  { key: "all", label: "All Departments" },
  { key: "allocated", label: "With Allocation" },
  { key: "not_allocated", label: "Without Allocation" },
];

export default function BudgetDepartmentToolbar({
  searchQuery,
  onSearchChange,
  filterMode,
  onFilterChange,
  totalDeptCount,
  allocatedCount,
  unallocatedCount,
  isReadOnly,
  isDirty,
  dirtyCount,
  hasInputErrors,
  isOverBudget,
  excessPaise,
  isBudgetConfigured,
  isSaving,
  onCancel,
  onSave,
}) {
  const showSaveControls = !isReadOnly && isDirty;
  const isSaveDisabled =
    !isDirty ||
    dirtyCount === 0 ||
    hasInputErrors ||
    isOverBudget ||
    !isBudgetConfigured ||
    isSaving;

  let statusBanner = null;
  if (!isReadOnly) {
    if (hasInputErrors) {
      statusBanner = {
        tone: "error",
        text: "Fix highlighted input errors before saving.",
      };
    } else if (isOverBudget) {
      statusBanner = {
        tone: "error",
        text: `Total exceeds budget by ${formatInrFromPaise(excessPaise)} (${formatAbbreviatedInrFromPaise(excessPaise)}). Adjust allocations before saving.`,
      };
    } else if (!isBudgetConfigured && isDirty) {
      statusBanner = {
        tone: "warning",
        text: "Configure total production budget before saving allocations.",
      };
    }
  }

  return (
    <div className="border-b border-border bg-card p-4 sm:p-5">
      <div className="space-y-3.5">
        {/* Top row: Section Title + Count left, Dirty Save/Cancel right */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2">
              <Wallet size={18} className="text-muted-foreground" />
              <h2 className="text-base font-semibold tracking-tight text-foreground">
                Department Allocations
              </h2>
            </div>

            <span className="inline-flex items-center rounded-full border border-border bg-muted/60 px-2.5 py-0.5 text-xs font-medium tabular-nums text-muted-foreground">
              {totalDeptCount}{" "}
              {totalDeptCount === 1 ? "department" : "departments"}
            </span>
          </div>

          {showSaveControls && (
            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                disabled={isSaving}
                onClick={onCancel}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl border border-border bg-background px-3.5 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
              >
                <RotateCcw size={13} />
                Cancel
              </button>

              <button
                type="button"
                disabled={isSaveDisabled}
                onClick={onSave}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-emerald-600 dark:hover:bg-emerald-500"
              >
                <Save size={13} />
                {isSaving
                  ? "Saving..."
                  : dirtyCount > 0
                    ? `Save Changes (${dirtyCount})`
                    : "Save Changes"}
              </button>
            </div>
          )}
        </div>

        {/* Second row: Search input paired directly with Filter pills */}
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative w-full lg:max-w-sm">
            <Search
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Search departments..."
              aria-label="Search departments"
              className="h-10 w-full rounded-xl border border-input bg-background pl-9 pr-9 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20"
            />
            {searchQuery && (
              <button
                type="button"
                aria-label="Clear department search"
                onClick={() => onSearchChange("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {FILTER_OPTIONS.map((option) => {
              const count =
                option.key === "all"
                  ? totalDeptCount
                  : option.key === "allocated"
                    ? allocatedCount
                    : unallocatedCount;
              const isActive = filterMode === option.key;

              return (
                <button
                  key={option.key}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => onFilterChange(option.key)}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                    isActive
                      ? "border-primary/30 bg-primary/10 text-primary"
                      : "border-border bg-muted/50 text-muted-foreground hover:bg-accent hover:text-foreground"
                  }`}
                >
                  <span>{option.label}</span>
                  <span className="tabular-nums opacity-75">{count}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Compact Validation / Over-Budget Strip */}
        {statusBanner && (
          <div
            role="alert"
            className={`flex items-center gap-2 rounded-xl border px-3.5 py-2.5 text-xs font-medium ${
              statusBanner.tone === "error"
                ? "border-destructive/30 bg-destructive/10 text-destructive"
                : "border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-200"
            }`}
          >
            <AlertCircle size={15} className="shrink-0" />
            <span>{statusBanner.text}</span>
          </div>
        )}
      </div>
    </div>
  );
}
