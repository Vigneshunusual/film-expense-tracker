import {
  formatInrWithCompactFromPaise,
  formatPercentageFromPaise,
  getClampedPercentageNumber,
} from "../../utils/budgetUtils";

/**
 * Slim executive utilization bar with compact donut ring so the
 * Department Allocation table remains above the fold.
 */
export default function BudgetUtilizationCard({
  totalBudgetPaise,
  totalAllocatedPaise,
  unallocatedPaise,
}) {
  const isPositiveBudget =
    typeof totalBudgetPaise === "bigint" && totalBudgetPaise > 0n;

  const isOverAllocated =
    typeof unallocatedPaise === "bigint" && unallocatedPaise < 0n;

  const clampedPercent = isPositiveBudget
    ? getClampedPercentageNumber(totalAllocatedPaise, totalBudgetPaise)
    : 0;

  const centerPercentLabel = isPositiveBudget
    ? `${Math.round(clampedPercent)}%`
    : "0%";

  const exactAllocatedPercent = isPositiveBudget
    ? formatPercentageFromPaise(totalAllocatedPaise, totalBudgetPaise, "0.00%")
    : "0.00%";

  const size = 56;
  const strokeWidth = 7;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const arcOffset =
    circumference - (clampedPercent / 100) * circumference;

  return (
    <section
      aria-label="Budget utilization summary"
      className="rounded-2xl border border-border/80 bg-card px-4 py-3 shadow-xs"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {/* Mini donut + progress bar */}
        <div className="flex min-w-0 flex-1 items-center gap-3.5">
          <div className="relative h-14 w-14 shrink-0">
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

            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span
                className={`text-xs font-bold tabular-nums ${
                  isOverAllocated ? "text-destructive" : "text-foreground"
                }`}
              >
                {centerPercentLabel}
              </span>
            </div>
          </div>

          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-foreground">
                Budget Utilization{" "}
                <span className="font-normal text-muted-foreground">
                  ({exactAllocatedPercent} allocated)
                </span>
              </span>
              <span className="font-medium tabular-nums text-muted-foreground">
                {formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")} /{" "}
                {formatInrWithCompactFromPaise(
                  totalBudgetPaise,
                  "Not Configured"
                )}
              </span>
            </div>

            <div className="h-2 w-full overflow-hidden rounded-full bg-violet-500/12">
              <div
                style={{ width: `${Math.min(100, Math.max(0, clampedPercent))}%` }}
                className={`h-full rounded-full transition-all duration-300 ${
                  isOverAllocated ? "bg-destructive" : "bg-emerald-500"
                }`}
              />
            </div>
          </div>
        </div>

        {/* Remaining pill */}
        <div className="flex shrink-0 items-center gap-3 border-t border-border/70 pt-2 text-xs sm:border-t-0 sm:border-l sm:pt-0 sm:pl-4">
          <div>
            <p className="text-[11px] text-muted-foreground">Remaining Balance</p>
            <p
              className={`font-bold tabular-nums ${
                isOverAllocated
                  ? "text-destructive"
                  : "text-emerald-600 dark:text-emerald-400"
              }`}
            >
              {typeof unallocatedPaise === "bigint"
                ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                : "Not Configured"}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
