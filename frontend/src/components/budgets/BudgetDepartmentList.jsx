import {
  ChevronRight,
  Filter,
  Loader2,
  Search,
} from "lucide-react";

import { getDepartmentRowKey } from "../../hooks/budgets/useBudgetDraft";
import {
  formatInrWithCompactFromPaise,
  parseAmountToPaise,
} from "../../utils/budgetUtils";

/**
 * Clean 4-column Department Allocation table matching the Phase 4 Budget UI.
 * Clicking any row highlights it and opens the right-side Department Allocation panel.
 */
export default function BudgetDepartmentList({
  rows = [],
  totalDepartmentCount = 0,
  isLoading = false,
  searchQuery = "",
  onSearchChange,
  allocationFilter = "ALL",
  onFilterChange,
  selectedRowKey = null,
  onSelectRow,
  onOpenAddDepartment,
  canEdit = false,
}) {
  const showFilteredEmpty = !isLoading && rows.length === 0 && totalDepartmentCount > 0;
  const showGlobalEmpty = !isLoading && totalDepartmentCount === 0;

  return (
    <section
      aria-label="Department Allocation Table"
      className="overflow-hidden rounded-2xl border border-border/80 bg-card shadow-xs"
    >
      {/* Toolbar header */}
      <div className="flex flex-col gap-3 border-b border-border/80 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <div className="relative pb-1">
            <span className="text-sm font-semibold text-violet-700 dark:text-violet-300">
              Department Allocation
            </span>
            <span className="ml-2 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-violet-500/12 px-1.5 text-[11px] font-semibold tabular-nums text-violet-700 dark:text-violet-300">
              {rows.length}
            </span>
            <span className="absolute right-0 -bottom-[15px] left-0 h-0.5 rounded-full bg-violet-600" />
          </div>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative">
            <Search
              size={14}
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(event) => onSearchChange?.(event.target.value)}
              placeholder="Search departments..."
              aria-label="Search departments"
              className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-8.5 text-xs outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20 sm:w-52"
            />
          </div>

          <div className="relative">
            <Filter
              size={13}
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
            />
            <select
              value={allocationFilter}
              onChange={(event) => onFilterChange?.(event.target.value)}
              aria-label="Filter departments"
              className="h-9 rounded-xl border border-input bg-background pr-7 pl-8 text-xs font-medium outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20"
            >
              <option value="ALL">Filter: All</option>
              <option value="ALLOCATED">Filter: Allocated</option>
              <option value="UNALLOCATED">Filter: Not Allocated</option>
            </select>
          </div>
        </div>
      </div>

      {/* Body */}
      {isLoading ? (
        <div className="flex flex-col items-center justify-center gap-2 py-14 text-sm text-muted-foreground">
          <Loader2 size={20} className="animate-spin text-violet-600" />
          <span>Loading department allocations...</span>
        </div>
      ) : showGlobalEmpty ? (
        <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
          <p className="text-sm font-medium text-foreground">
            No departments added to this budget yet
          </p>
          <p className="mt-1 max-w-md text-xs text-muted-foreground">
            Browse built-in or production custom departments using Add
            Department to allocate amounts.
          </p>
          {canEdit && onOpenAddDepartment && (
            <button
              type="button"
              onClick={onOpenAddDepartment}
              className="mt-4 inline-flex h-9 items-center justify-center rounded-xl bg-violet-600 px-4 text-xs font-medium text-white transition-colors hover:bg-violet-700"
            >
              + Add Department
            </button>
          )}
        </div>
      ) : showFilteredEmpty ? (
        <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <p className="text-sm font-medium text-foreground">
            No matching departments found
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Adjust your search or filter criteria.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-border/70 bg-muted/35 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                <th className="w-12 py-3 pr-2 pl-5">#</th>
                <th className="py-3 pr-3">Department</th>
                <th className="w-28 py-3 pr-3">Type</th>
                <th className="py-3 pr-3 text-right sm:text-left">
                  Allocated Amount
                </th>
                <th className="w-12 py-3 pr-4">
                  <span className="sr-only">Open</span>
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border/60 text-sm">
              {rows.map((department, index) => {
                const rowKey = getDepartmentRowKey(department);
                const isSelected = Boolean(rowKey && rowKey === selectedRowKey);
                const allocatedPaise =
                  parseAmountToPaise(department.allocated_amount) ?? 0n;
                const isInactivePreserved =
                  department.is_department_active === false ||
                  department.is_active === false;

                return (
                  <tr
                    key={rowKey || `dept-row-${index}`}
                    onClick={() => onSelectRow?.(department)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onSelectRow?.(department);
                      }
                    }}
                    tabIndex={0}
                    aria-selected={isSelected}
                    className={`cursor-pointer transition-colors outline-none focus-visible:ring-2 focus-visible:ring-violet-500/40 focus-visible:ring-inset ${
                      isSelected
                        ? "bg-violet-500/[0.08] dark:bg-violet-500/15"
                        : "hover:bg-muted/40"
                    }`}
                  >
                    <td className="py-3.5 pr-2 pl-5 text-xs font-medium tabular-nums text-muted-foreground">
                      {index + 1}
                    </td>

                    <td className="py-3.5 pr-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`font-medium ${
                            isSelected
                              ? "text-violet-900 dark:text-violet-100"
                              : "text-foreground"
                          }`}
                        >
                          {department.name}
                        </span>

                        {isInactivePreserved && (
                          <span className="inline-flex items-center rounded-full bg-amber-500/12 px-2 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300">
                            Inactive
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3.5 pr-3">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                          department.is_custom
                            ? "bg-violet-500/12 text-violet-700 dark:text-violet-300"
                            : "bg-muted text-muted-foreground"
                        }`}
                      >
                        {department.is_custom ? "Custom" : "Built-in"}
                      </span>
                    </td>

                    <td className="py-3.5 pr-3 text-right font-semibold tabular-nums sm:text-left">
                      <span
                        className={
                          allocatedPaise === 0n
                            ? "text-muted-foreground"
                            : "text-foreground"
                        }
                      >
                        {formatInrWithCompactFromPaise(allocatedPaise, "₹0")}
                      </span>
                    </td>

                    <td className="py-3.5 pr-4 text-right">
                      <span
                        className={`inline-flex h-6 w-6 items-center justify-center rounded-full transition-colors ${
                          isSelected
                            ? "bg-violet-600/15 text-violet-600 dark:text-violet-300"
                            : "text-muted-foreground"
                        }`}
                      >
                        <ChevronRight size={15} />
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
