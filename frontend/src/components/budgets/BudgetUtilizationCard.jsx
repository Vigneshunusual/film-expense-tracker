import {
  formatInrFromPaise,
  formatPercentageFromPaise,
  getClampedPercentageNumber,
} from "../../utils/budgetUtils";

/**
 * Adaptive light/dark theme Budget Utilization section:
 * - Left: Allocated vs Available donut chart + legend (amounts and percentages)
 * - Right: Separate Budget Summary panel (Total Budget, Total Allocated, Total Available, Departments Active/Total)
 */
export default function BudgetUtilizationCard({
  isBudgetConfigured = false,
  totalBudgetPaise = null,
  liveTotalAllocatedPaise = 0n,
  liveUnallocatedPaise = null,
  isOverBudget = false,
  activeDeptCount = 0,
  totalDeptCount = 0,
}) {
  const hasPositiveBudget =
    isBudgetConfigured &&
    typeof totalBudgetPaise === "bigint" &&
    totalBudgetPaise > 0n;

  const clampedPercent = hasPositiveBudget
    ? getClampedPercentageNumber(liveTotalAllocatedPaise, totalBudgetPaise)
    : 0;

  const centerPercentLabel = hasPositiveBudget
    ? `${Math.round(clampedPercent)}%`
    : "0%";

  const allocatedPercent = hasPositiveBudget
    ? formatPercentageFromPaise(liveTotalAllocatedPaise, totalBudgetPaise, "0.00%")
    : isBudgetConfigured
      ? "0.00%"
      : "—";

  const availablePercent =
    hasPositiveBudget && typeof liveUnallocatedPaise === "bigint"
      ? formatPercentageFromPaise(liveUnallocatedPaise, totalBudgetPaise, "0.00%")
      : isBudgetConfigured
        ? "0.00%"
        : "—";

  const size = 148;
  const strokeWidth = 18;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const arcOffset =
    circumference - (clampedPercent / 100) * circumference;

  return (
    <section
      aria-label="Budget utilization and summary"
      className="grid grid-cols-1 gap-4 lg:grid-cols-12"
    >
      {/* Left Card: Donut Chart + Legend */}
      <div className="flex flex-col items-center gap-6 rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-xs sm:flex-row sm:justify-around lg:col-span-6">
        <div className="relative h-[148px] w-[148px] shrink-0">
          <svg
            width={size}
            height={size}
            viewBox={`0 0 ${size} ${size}`}
            className="-rotate-90"
            role="img"
            aria-label={`Budget allocated ${allocatedPercent}`}
          >
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              strokeWidth={strokeWidth}
              className="stroke-muted"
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
                  isOverBudget
                    ? "stroke-destructive transition-all duration-300"
                    : "stroke-emerald-500 transition-all duration-300"
                }
              />
            )}
          </svg>

          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
            <span
              className={`text-2xl font-bold tracking-tight tabular-nums ${
                isOverBudget ? "text-destructive" : "text-foreground"
              }`}
            >
              {centerPercentLabel}
            </span>
            <span className="text-xs font-medium text-muted-foreground">
              {isOverBudget ? "Over budget" : "Allocated"}
            </span>
          </div>
        </div>

        <div className="w-full max-w-xs space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span
                className={`h-3 w-3 shrink-0 rounded-xs ${
                  isOverBudget ? "bg-destructive" : "bg-emerald-500"
                }`}
              />
              <span className="text-sm font-medium text-foreground">
                Allocated
              </span>
            </div>
            <span className="text-right text-sm font-semibold tabular-nums text-foreground">
              {formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}{" "}
              <span className="font-normal text-muted-foreground">
                ({allocatedPercent})
              </span>
            </span>
          </div>

          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="h-3 w-3 shrink-0 rounded-xs bg-muted" />
              <span className="text-sm font-medium text-foreground">
                Available
              </span>
            </div>
            <span
              className={`text-right text-sm font-semibold tabular-nums ${
                isOverBudget ? "text-destructive" : "text-foreground"
              }`}
            >
              {isBudgetConfigured && typeof liveUnallocatedPaise === "bigint"
                ? formatInrFromPaise(liveUnallocatedPaise, "₹0")
                : "Not Configured"}{" "}
              <span className="font-normal text-muted-foreground">
                ({availablePercent})
              </span>
            </span>
          </div>
        </div>
      </div>

      {/* Right Card: Separate Budget Summary Panel */}
      <div className="flex flex-col justify-between rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-xs lg:col-span-6">
        <h2 className="text-base font-semibold tracking-tight text-foreground">
          Budget Summary
        </h2>

        <dl className="mt-3 divide-y divide-border/70 text-sm">
          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="text-muted-foreground">Total Budget</dt>
            <dd className="font-semibold tabular-nums text-foreground">
              {isBudgetConfigured
                ? formatInrFromPaise(totalBudgetPaise, "Not Configured")
                : "Not Configured"}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="text-muted-foreground">Total Allocated</dt>
            <dd className="font-semibold tabular-nums text-foreground">
              {formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="font-semibold text-foreground">Total Available</dt>
            <dd
              className={`font-bold tabular-nums ${
                isOverBudget ? "text-destructive" : "text-foreground"
              }`}
            >
              {isBudgetConfigured && typeof liveUnallocatedPaise === "bigint"
                ? formatInrFromPaise(liveUnallocatedPaise, "₹0")
                : "Not Configured"}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 pt-2.5">
            <dt className="text-muted-foreground">
              Departments (Active / Total)
            </dt>
            <dd className="font-semibold tabular-nums text-foreground">
              {activeDeptCount} / {totalDeptCount}
            </dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
