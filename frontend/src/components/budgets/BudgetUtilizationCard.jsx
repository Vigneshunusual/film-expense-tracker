import {
  formatInrWithCompactFromPaise,
  formatPercentageFromPaise,
  getClampedPercentageNumber,
} from "../../utils/budgetUtils";

/**
 * Budget utilization donut chart paired with a concise financial summary.
 */
export default function BudgetUtilizationCard({
  totalBudgetPaise,
  totalAllocatedPaise,
  unallocatedPaise,
  departmentCount = 0,
  activeDepartmentCount = null,
}) {
  const isBudgetConfigured =
    typeof totalBudgetPaise === "bigint" && totalBudgetPaise > 0n;

  const isOverAllocated =
    typeof unallocatedPaise === "bigint" && unallocatedPaise < 0n;

  const clampedPercent = isBudgetConfigured
    ? getClampedPercentageNumber(totalAllocatedPaise, totalBudgetPaise)
    : 0;

  const centerPercentLabel = isBudgetConfigured
    ? `${Math.round(clampedPercent)}%`
    : "0%";

  const exactAllocatedPercent = isBudgetConfigured
    ? formatPercentageFromPaise(totalAllocatedPaise, totalBudgetPaise, "0.00%")
    : "0.00%";

  const size = 124;
  const strokeWidth = 14;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const arcOffset =
    circumference - (clampedPercent / 100) * circumference;

  return (
    <section
      aria-label="Budget utilization chart"
      className="rounded-2xl border border-border/80 bg-card px-5 py-4 shadow-xs"
    >
      <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        {/* Donut chart + legend */}
        <div className="flex flex-col items-start gap-5 sm:flex-row sm:items-center">
          <div className="relative h-[124px] w-[124px] shrink-0">
            <svg
              width={size}
              height={size}
              viewBox={`0 0 ${size} ${size}`}
              className="-rotate-90"
              role="img"
              aria-label={`Budget allocated ${exactAllocatedPercent}`}
            >
              <circle
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                strokeWidth={strokeWidth}
                className="stroke-violet-500/12"
              />
              {clampedPercent > 0 && (
                <circle
                  cx={size / 2}
                  cy={size / 2}
                  r={radius}
                  fill="none"
                  strokeWidth={strokeWidth}
                  strokeDasharray={circumference}
                  strokeDashoffset={arcOffset}
                  strokeLinecap={clampedPercent >= 100 ? "butt" : "round"}
                  className={
                    isOverAllocated
                      ? "stroke-destructive transition-all duration-300"
                      : "stroke-emerald-500 transition-all duration-300"
                  }
                />
              )}
            </svg>

            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span
                className={`text-xl font-bold tracking-tight tabular-nums ${
                  isOverAllocated ? "text-destructive" : "text-foreground"
                }`}
              >
                {centerPercentLabel}
              </span>
              <span className="text-[11px] font-medium text-muted-foreground">
                {isOverAllocated ? "Over budget" : "Allocated"}
              </span>
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex items-center gap-3">
              <span
                className={`h-3 w-3 shrink-0 rounded-xs ${
                  isOverAllocated ? "bg-destructive" : "bg-emerald-500"
                }`}
              />
              <span className="w-24 text-sm font-medium text-foreground">
                Allocated
              </span>
              <span className="text-sm font-semibold tabular-nums text-foreground">
                {formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
              </span>
            </div>

            <div className="flex items-center gap-3">
              <span className="h-3 w-3 shrink-0 rounded-xs bg-violet-500/18" />
              <span className="w-24 text-sm font-medium text-foreground">
                Unallocated
              </span>
              <span
                className={`text-sm font-semibold tabular-nums ${
                  isOverAllocated ? "text-destructive" : "text-foreground"
                }`}
              >
                {typeof unallocatedPaise === "bigint"
                  ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                  : "Not Configured"}
              </span>
            </div>
          </div>
        </div>

        {/* Concise right-side budget totals */}
        <div className="grid grid-cols-2 gap-x-6 gap-y-2 border-t border-border/70 pt-4 text-xs sm:flex sm:flex-wrap sm:items-center lg:border-t-0 lg:border-l lg:pt-0 lg:pl-6">
          <div>
            <p className="text-muted-foreground">Total Budget</p>
            <p className="mt-0.5 font-semibold tabular-nums text-foreground">
              {formatInrWithCompactFromPaise(
                totalBudgetPaise,
                "Not Configured"
              )}
            </p>
          </div>

          <div>
            <p className="text-muted-foreground">Total Allocated</p>
            <p className="mt-0.5 font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
              {formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
            </p>
          </div>

          <div>
            <p className="text-muted-foreground">Total Unallocated</p>
            <p
              className={`mt-0.5 font-semibold tabular-nums ${
                isOverAllocated ? "text-destructive" : "text-foreground"
              }`}
            >
              {typeof unallocatedPaise === "bigint"
                ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                : "Not Configured"}
            </p>
          </div>

          <div>
            <p className="text-muted-foreground">Departments</p>
            <p className="mt-0.5 font-semibold tabular-nums text-foreground">
              {departmentCount} allocated
              {activeDepartmentCount !== null
                ? ` / ${activeDepartmentCount} active`
                : ""}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
