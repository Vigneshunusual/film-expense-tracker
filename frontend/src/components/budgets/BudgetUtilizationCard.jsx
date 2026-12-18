import {
  formatInrFromPaise,
  formatPercentageFromPaise,
  getClampedPercentageNumber,
} from "../../utils/budgetUtils";

/**
 * Adaptive light/dark theme Budget Utilization section:
 * - Left: Clean Allocated (emerald/destructive) vs Available (blue) donut chart + legend
 * - Right: Crisp Budget Summary panel with subtle semantic accents matching Row 1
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

  const availableAmountText =
    isBudgetConfigured && typeof liveUnallocatedPaise === "bigint"
      ? formatInrFromPaise(liveUnallocatedPaise, "₹0")
      : "Not Configured";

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
      {/* Left Card: Crisp Donut Chart + Legend */}
      <div className="flex flex-col items-center gap-6 rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xs sm:flex-row sm:justify-around lg:col-span-6">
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
              className={
                isBudgetConfigured
                  ? isOverBudget
                    ? "stroke-destructive/20"
                    : "stroke-blue-500/25 dark:stroke-blue-400/25"
                  : "stroke-muted"
              }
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
                !isBudgetConfigured
                  ? "text-muted-foreground"
                  : isOverBudget
                    ? "text-destructive"
                    : "text-emerald-600 dark:text-emerald-400"
              }`}
            >
              {centerPercentLabel}
            </span>
            <span className="text-xs font-medium text-muted-foreground">
              {isOverBudget ? "Over budget" : "Allocated"}
            </span>
          </div>
        </div>

        <div className="w-full max-w-xs divide-y divide-border/70">
          <div className="flex items-center justify-between gap-4 pb-3.5">
            <div className="flex items-center gap-2.5">
              <span
                className={`h-3 w-3 shrink-0 rounded-full ${
                  isOverBudget ? "bg-destructive" : "bg-emerald-500"
                }`}
              />
              <span className="text-sm font-medium text-foreground">
                Allocated
              </span>
            </div>
            <span className="text-right text-sm font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
              {formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}{" "}
              <span className="font-normal text-muted-foreground">
                ({allocatedPercent})
              </span>
            </span>
          </div>

          <div className="flex items-center justify-between gap-4 pt-3.5">
            <div className="flex items-center gap-2.5">
              <span
                className={`h-3 w-3 shrink-0 rounded-full ${
                  isBudgetConfigured
                    ? isOverBudget
                      ? "bg-destructive/50"
                      : "bg-blue-500"
                    : "bg-muted-foreground/40"
                }`}
              />
              <span className="text-sm font-medium text-foreground">
                Available
              </span>
            </div>
            <span
              className={`text-right text-sm font-semibold tabular-nums ${
                isOverBudget
                  ? "text-destructive"
                  : "text-blue-600 dark:text-blue-400"
              }`}
            >
              {availableAmountText}{" "}
              <span className="font-normal text-muted-foreground">
                ({availablePercent})
              </span>
            </span>
          </div>
        </div>
      </div>

      {/* Right Card: Clean Budget Summary Panel */}
      <div className="flex flex-col justify-between rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xs lg:col-span-6">
        <h2 className="text-base font-semibold tracking-tight text-foreground">
          Budget Summary
        </h2>

        <dl className="mt-3 divide-y divide-border/70 text-sm">
          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="flex items-center gap-2 text-muted-foreground">
              <span className="h-2 w-2 shrink-0 rounded-full bg-indigo-500" />
              Total Budget
            </dt>
            <dd className="font-semibold tabular-nums text-foreground">
              {isBudgetConfigured
                ? formatInrFromPaise(totalBudgetPaise, "Not Configured")
                : "Not Configured"}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="flex items-center gap-2 text-muted-foreground">
              <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
              Total Allocated
            </dt>
            <dd className="font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
              {formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 py-2.5">
            <dt className="flex items-center gap-2 font-semibold text-foreground">
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${
                  isOverBudget ? "bg-destructive" : "bg-blue-500"
                }`}
              />
              Total Available
            </dt>
            <dd
              className={`font-bold tabular-nums ${
                isOverBudget
                  ? "text-destructive"
                  : "text-blue-600 dark:text-blue-400"
              }`}
            >
              {availableAmountText}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-4 pt-2.5">
            <dt className="flex items-center gap-2 text-muted-foreground">
              <span className="h-2 w-2 shrink-0 rounded-full bg-violet-500" />
              Departments (Active / Total)
            </dt>
            <dd className="font-semibold tabular-nums text-violet-700 dark:text-violet-400">
              {activeDeptCount} / {totalDeptCount}
            </dd>
          </div>
        </dl>
      </div>
    </section>
  );
}