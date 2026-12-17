import {
  CheckCircle2,
  Layers,
  Users,
  Wallet,
} from "lucide-react";

import {
  formatInrWithCompactFromPaise,
  formatPercentageFromPaise,
} from "../../utils/budgetUtils";

/**
 * Compact executive KPI cards summarizing production budget, allocation,
 * remaining balance, and allocated departments.
 */
export default function BudgetSummaryCards({
  totalBudgetPaise,
  totalAllocatedPaise,
  unallocatedPaise,
  departmentCount = 0,
  activeDepartmentCount = null,
}) {
  const isBudgetConfigured =
    typeof totalBudgetPaise === "bigint" && totalBudgetPaise >= 0n;

  const isPositiveBudget =
    typeof totalBudgetPaise === "bigint" && totalBudgetPaise > 0n;

  const isOverAllocated =
    typeof unallocatedPaise === "bigint" && unallocatedPaise < 0n;

  const allocatedPercent = isPositiveBudget
    ? formatPercentageFromPaise(totalAllocatedPaise, totalBudgetPaise, "0.00%")
    : isBudgetConfigured
      ? "0.00%"
      : "—";

  const unallocatedPercent =
    isPositiveBudget && typeof unallocatedPaise === "bigint"
      ? formatPercentageFromPaise(unallocatedPaise, totalBudgetPaise, "0.00%")
      : isBudgetConfigured
        ? "0.00%"
        : "—";

  const unallocatedLabel = isOverAllocated
    ? `Over by ${unallocatedPercent.replace("-", "")}`
    : unallocatedPercent;

  return (
    <section
      aria-label="Budget summary metrics"
      className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"
    >
      {/* Card 1: Total Budget */}
      <div className="rounded-2xl border border-border/80 bg-card px-4 py-3 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Layers size={16} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium text-muted-foreground">
              Total Budget
            </p>
            <p
              className="mt-0.5 truncate text-sm font-bold tracking-tight tabular-nums text-violet-700 dark:text-violet-300"
              title={formatInrWithCompactFromPaise(
                totalBudgetPaise,
                "Not Configured"
              )}
            >
              {formatInrWithCompactFromPaise(
                totalBudgetPaise,
                "Not Configured"
              )}
            </p>
          </div>
        </div>
      </div>

      {/* Card 2: Allocated */}
      <div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/[0.04] px-4 py-3 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
            <CheckCircle2 size={16} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] font-medium text-muted-foreground">
                Allocated
              </p>
              <span className="text-[11px] font-semibold tabular-nums text-emerald-700 dark:text-emerald-300">
                {allocatedPercent}
              </span>
            </div>
            <p
              className="mt-0.5 truncate text-sm font-bold tracking-tight tabular-nums text-emerald-600 dark:text-emerald-400"
              title={formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
            >
              {formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
            </p>
          </div>
        </div>
      </div>

      {/* Card 3: Unallocated */}
      <div
        className={`rounded-2xl border px-4 py-3 shadow-xs ${
          isOverAllocated
            ? "border-destructive/30 bg-destructive/[0.04]"
            : "border-blue-500/20 bg-blue-500/[0.04]"
        }`}
      >
        <div className="flex items-center gap-3">
          <div
            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ${
              isOverAllocated
                ? "bg-destructive/12 text-destructive"
                : "bg-blue-500/12 text-blue-600 dark:text-blue-400"
            }`}
          >
            <Wallet size={16} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] font-medium text-muted-foreground">
                Remaining
              </p>
              <span
                className={`text-[11px] font-semibold tabular-nums ${
                  isOverAllocated
                    ? "text-destructive"
                    : "text-foreground/75"
                }`}
              >
                {unallocatedLabel}
              </span>
            </div>
            <p
              className={`mt-0.5 truncate text-sm font-bold tracking-tight tabular-nums ${
                isOverAllocated
                  ? "text-destructive"
                  : "text-violet-700 dark:text-violet-300"
              }`}
              title={
                typeof unallocatedPaise === "bigint"
                  ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                  : "Not Configured"
              }
            >
              {typeof unallocatedPaise === "bigint"
                ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                : "Not Configured"}
            </p>
          </div>
        </div>
      </div>

      {/* Card 4: Departments */}
      <div className="rounded-2xl border border-border/80 bg-card px-4 py-3 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Users size={16} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium text-muted-foreground">
              Allocated Depts
            </p>
            <div className="mt-0.5 flex items-baseline gap-1.5">
              <p className="text-sm font-bold tracking-tight tabular-nums text-foreground">
                {departmentCount}
              </p>
              {activeDepartmentCount !== null && (
                <span className="truncate text-[11px] text-muted-foreground">
                  / {activeDepartmentCount} active
                </span>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
