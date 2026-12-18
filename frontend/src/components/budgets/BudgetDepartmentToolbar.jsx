import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowUpDown,
  Check,
  ChevronDown,
  LayoutGrid,
  List,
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
  { key: "all", label: "All" },
  { key: "allocated", label: "Allocated" },
  { key: "not_allocated", label: "Unallocated" },
];

const SORT_OPTIONS = [
  { value: "default", label: "Sort: Default" },
  { value: "highest", label: "Highest Amount" },
  { value: "lowest", label: "Lowest Amount" },
  { value: "name", label: "Name A–Z" },
];

export default function BudgetDepartmentToolbar({
  searchQuery,
  onSearchChange,
  filterMode,
  onFilterChange,
  sortMode = "highest",
  onSortChange,
  viewMode = "table",
  onViewModeChange,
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
  const [isSortOpen, setIsSortOpen] = useState(false);
  const sortMenuRef = useRef(null);

  useEffect(() => {
    if (!isSortOpen) {
      return undefined;
    }

    const handlePointerDown = (event) => {
      if (sortMenuRef.current && !sortMenuRef.current.contains(event.target)) {
        setIsSortOpen(false);
      }
    };

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setIsSortOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isSortOpen]);

  const activeSortOption =
    SORT_OPTIONS.find((option) => option.value === sortMode) || SORT_OPTIONS[1];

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
    <div className="rounded-t-2xl border-b border-border bg-card p-4 sm:p-5">
      <div className="space-y-3.5">
        {/* Top row: Section Title left, Dirty Save/Cancel right */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <Wallet size={18} className="text-muted-foreground" />
            <h2 className="text-base font-semibold tracking-tight text-foreground">
              Department Allocations
            </h2>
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

        {/* Second row: Search left + Filter, Sort, and Grid/Table toggle right */}
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <div className="relative w-full xl:max-w-sm">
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
              className="h-9 w-full rounded-xl border border-input bg-background pl-9 pr-9 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 dark:border-white/10 dark:bg-white/[0.03]"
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
            {/* Segmented Filter */}
            <div className="inline-flex items-center rounded-xl border border-border bg-muted/40 p-0.5 dark:border-white/10 dark:bg-white/[0.03]">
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
                    className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors ${
                      isActive
                        ? "bg-background text-foreground shadow-xs dark:bg-white/10"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    <span>{option.label}</span>
                    <span className="rounded-md bg-muted px-1.5 py-0.5 text-[11px] tabular-nums text-muted-foreground dark:bg-white/10">
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Custom Theme-Safe Sort Dropdown */}
            {onSortChange && (
              <div ref={sortMenuRef} className="relative">
                <button
                  type="button"
                  aria-label="Sort departments"
                  aria-haspopup="listbox"
                  aria-expanded={isSortOpen}
                  onClick={() => setIsSortOpen((prev) => !prev)}
                  className={`inline-flex h-9 items-center gap-2 rounded-xl border bg-muted/40 px-3 text-xs font-medium text-foreground transition-colors hover:bg-accent dark:bg-white/[0.03] ${
                    isSortOpen
                      ? "border-emerald-500/60 ring-2 ring-emerald-500/20"
                      : "border-border dark:border-white/10"
                  }`}
                >
                  <ArrowUpDown size={13} className="text-muted-foreground" />
                  <span>{activeSortOption.label}</span>
                  <ChevronDown
                    size={13}
                    className={`text-muted-foreground transition-transform ${
                      isSortOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>

                {isSortOpen && (
                  <div
                    role="listbox"
                    aria-label="Sort order options"
                    className="absolute right-0 top-full z-30 mt-1.5 w-44 overflow-hidden rounded-xl border border-border bg-card p-1 text-card-foreground shadow-lg"
                  >
                    {SORT_OPTIONS.map((option) => {
                      const isSelected = option.value === sortMode;
                      return (
                        <button
                          key={option.value}
                          type="button"
                          role="option"
                          aria-selected={isSelected}
                          onClick={() => {
                            onSortChange(option.value);
                            setIsSortOpen(false);
                          }}
                          className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                            isSelected
                              ? "bg-primary/10 font-semibold text-primary"
                              : "font-medium text-foreground hover:bg-accent"
                          }`}
                        >
                          <span>{option.label}</span>
                          {isSelected && <Check size={13} />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Grid / Table View Switcher */}
            {onViewModeChange && (
              <div
                role="group"
                aria-label="Department view mode"
                className="inline-flex items-center rounded-xl border border-border bg-muted/40 p-0.5 dark:border-white/10 dark:bg-white/[0.03]"
              >
                <button
                  type="button"
                  aria-pressed={viewMode === "grid"}
                  onClick={() => onViewModeChange("grid")}
                  className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors ${
                    viewMode === "grid"
                      ? "bg-background text-foreground shadow-xs dark:bg-white/10"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <LayoutGrid size={13} />
                  <span>Grid</span>
                </button>
                <button
                  type="button"
                  aria-pressed={viewMode === "table"}
                  onClick={() => onViewModeChange("table")}
                  className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium transition-colors ${
                    viewMode === "table"
                      ? "bg-background text-foreground shadow-xs dark:bg-white/10"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <List size={13} />
                  <span>Table</span>
                </button>
              </div>
            )}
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