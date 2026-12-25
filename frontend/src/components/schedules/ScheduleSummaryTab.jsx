import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Layers,
  RefreshCw,
} from "lucide-react";

import {
  formatScheduleDate,
  formatScheduleInr,
  getPeriodTypeMeta,
} from "../../utils/scheduleUtils";

export default function ScheduleSummaryTab({
  schedule,
  estimateSummary,
  sharedCosts = [],
  isLoading = false,
  errorMessage = "",
  onRetry,
}) {
  const [expandedDepts, setExpandedDepts] = useState({});

  // =========================================
  // SUMMARY DATA
  // =========================================

  const summaryHeader = estimateSummary?.summary || {};

  const departments = Array.isArray(estimateSummary?.departments)
    ? estimateSummary.departments
    : [];

  const summaryShootingDays = Array.isArray(
    estimateSummary?.shooting_days
  )
    ? estimateSummary.shooting_days
    : [];

  // =========================================
  // MERGE SCHEDULE DAYS WITH ESTIMATE DATA
  // =========================================

  const scheduleDays = Array.isArray(schedule?.days)
    ? schedule.days
    : [];

  const summaryDayMap = new Map(
    summaryShootingDays.map((day) => [
      Number(day.shooting_day_id),
      day,
    ])
  );

  const scheduleDayMap = new Map(
    scheduleDays.map((day) => [
      Number(day.id),
      day,
    ])
  );

  const allDayIds = new Set([
    ...scheduleDayMap.keys(),
    ...summaryDayMap.keys(),
  ]);

  const shootingDays = Array.from(allDayIds)
    .map((dayId) => {
      const scheduleDay = scheduleDayMap.get(dayId) || {};
      const summaryDay = summaryDayMap.get(dayId) || {};

      return {
        shooting_day_id: dayId,

        day_number:
          summaryDay.day_number ??
          scheduleDay.day_number ??
          0,

        shoot_date:
          summaryDay.shoot_date ??
          scheduleDay.shoot_date ??
          null,

        is_extension: Boolean(scheduleDay.is_extension),

        original_estimate:
          summaryDay.original_estimate ?? "0.00",

        revised_estimate:
          summaryDay.revised_estimate ?? "0.00",
      };
    })
    .sort(
      (a, b) =>
        Number(a.day_number) - Number(b.day_number)
    );

  // =========================================
  // SUMMARY VALUES
  // =========================================

  const originalEstimate =
    summaryHeader.original_estimate ??
    schedule?.estimated_total ??
    "0.00";

  const revisedEstimate =
    summaryHeader.revised_estimate ??
    schedule?.estimated_total ??
    "0.00";

  const cancelledTotal = Number(
    schedule?.cancelled_historical_total || 0
  );

  const shootingDaysCount =
    schedule?.shooting_days_count ?? shootingDays.length;

  const extensionDaysCount =
    schedule?.extension_days_count ?? 0;

  const shootingDaysOrig =
    summaryHeader.shooting_days_original_estimate ?? "0.00";
  const shootingDaysRev =
    summaryHeader.shooting_days_revised_estimate ??
    schedule?.shooting_days_estimated_total ??
    "0.00";

  const periodCostsOrig =
    summaryHeader.period_costs_original_estimate ?? "0.00";
  const periodCostsRev =
    summaryHeader.period_costs_revised_estimate ??
    schedule?.period_costs_total ??
    "0.00";

  const periodCostRows = Array.isArray(estimateSummary?.period_costs)
    ? estimateSummary.period_costs
    : [];

  const sharedPackageTotal = Array.isArray(sharedCosts)
    ? sharedCosts.reduce(
        (sum, sc) => sum + Number(sc.total_amount || 0),
        0
      )
    : 0;

  // =========================================
  // DEPARTMENT ACCORDION
  // =========================================

  const toggleDept = (key) => {
    setExpandedDepts((previous) => ({
      ...previous,
      [key]: !previous[key],
    }));
  };

  // =========================================
  // LOADING STATE
  // =========================================

  if (isLoading && !estimateSummary) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((idx) => (
            <div
              key={idx}
              className="h-24 animate-pulse rounded-2xl border border-border bg-card"
            />
          ))}
        </div>

        <div className="h-64 animate-pulse rounded-2xl border border-border bg-card" />
      </div>
    );
  }

  // =========================================
  // ERROR STATE
  // =========================================

  if (errorMessage && !estimateSummary) {
    return (
      <div className="rounded-2xl border border-destructive/30 bg-card p-6 shadow-xs">
        <div className="flex items-start gap-3">
          <AlertCircle
            size={20}
            className="mt-0.5 shrink-0 text-destructive"
          />

          <div>
            <h3 className="text-sm font-semibold text-destructive">
              Unable to load estimate summary
            </h3>

            <p className="mt-1 text-sm text-muted-foreground">
              {errorMessage}
            </p>

            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="mt-3 inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
              >
                <RefreshCw size={13} />
                <span>Try Again</span>
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  // =========================================
  // MAIN SUMMARY
  // =========================================

  return (
    <div className="space-y-6">
      {/* AMBIGUOUS REVISION HISTORY WARNING */}

      {summaryHeader.has_ambiguous_history && (
        <div className="flex items-start gap-3 rounded-2xl border border-amber-500/35 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <AlertTriangle
            size={18}
            className="mt-0.5 shrink-0"
          />

          <div>
            <p className="font-semibold">
              Ambiguous Historical Revision Chain Detected
            </p>

            <p className="mt-0.5 text-xs opacity-90">
              One or more deleted items had ambiguous historical
              snapshots. Review Revision History in the Day Estimate
              Editor if original baselines appear incomplete.
            </p>
          </div>
        </div>
      )}

      {/* ESTIMATE KPI CARDS */}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/80 border-l-4 border-l-blue-600 bg-blue-500/[0.04] px-5 py-4 shadow-xs dark:border-slate-700/70 dark:border-l-blue-500">
          <p className="text-xs font-medium text-muted-foreground">
            Original Estimate
          </p>

          <p className="mt-1 text-xl font-bold tracking-tight tabular-nums text-foreground">
            {formatScheduleInr(originalEstimate)}
          </p>

          <p className="mt-0.5 text-xs text-muted-foreground">
            Includes recovered deleted items
          </p>
        </div>

        <div className="rounded-2xl border border-emerald-500/20 border-l-4 border-l-emerald-500 bg-emerald-500/[0.04] px-5 py-4 shadow-xs">
          <p className="text-xs font-medium text-muted-foreground">
            Current Revised Estimate
          </p>

          <p className="mt-1 text-xl font-bold tracking-tight tabular-nums text-foreground">
            {formatScheduleInr(revisedEstimate)}
          </p>

          <p className="mt-0.5 text-xs text-muted-foreground">
            Active schedule estimate total
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 border-l-4 border-l-sky-500 bg-sky-500/[0.04] px-5 py-4 shadow-xs dark:border-slate-700/70 dark:border-l-sky-400">
          <p className="text-xs font-medium text-muted-foreground">
            Active Departments
          </p>

          <p className="mt-1 text-xl font-bold tracking-tight tabular-nums text-foreground">
            {departments.length}
          </p>

          <p className="mt-0.5 text-xs text-muted-foreground">
            {schedule?.shared_costs_count || 0} shared cost(s)
          </p>
        </div>

        <div className="rounded-2xl border border-border border-l-4 border-l-slate-400 bg-slate-500/[0.04] px-5 py-4 shadow-xs dark:border-l-slate-500">
          <p className="text-xs font-medium text-muted-foreground">
            {cancelledTotal > 0
              ? "Cancelled Days Total"
              : "Shooting Days"}
          </p>

          <p className="mt-1 text-xl font-bold tracking-tight tabular-nums text-foreground">
            {cancelledTotal > 0
              ? formatScheduleInr(cancelledTotal)
              : shootingDaysCount}
          </p>

          <p className="mt-0.5 text-xs text-muted-foreground">
            {cancelledTotal > 0
              ? "Excluded from active totals"
              : `${extensionDaysCount} extension day(s)`}
          </p>
        </div>
      </div>

      {/* 3-LEVEL FINANCIAL SUMMARY BREAKDOWN */}

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200/90 bg-card px-5 py-4 shadow-xs dark:border-slate-800">
          <p className="text-xs font-medium text-muted-foreground">
            Shooting Day Estimates
          </p>
          <p className="mt-1 text-lg font-bold tracking-tight tabular-nums text-foreground">
            {formatScheduleInr(shootingDaysRev)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Orig: {formatScheduleInr(shootingDaysOrig)} • {shootingDaysCount} active day(s)
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/90 bg-card px-5 py-4 shadow-xs dark:border-slate-800">
          <p className="text-xs font-medium text-muted-foreground">
            Production Period Estimates
          </p>
          <p className="mt-1 text-lg font-bold tracking-tight tabular-nums text-foreground">
            {formatScheduleInr(periodCostsRev)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Orig: {formatScheduleInr(periodCostsOrig)} • {periodCostRows.length} item(s)
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200/90 bg-card px-5 py-4 shadow-xs dark:border-slate-800">
          <p className="text-xs font-medium text-muted-foreground">
            Shared Costs (Package Total)
          </p>
          <p className="mt-1 text-lg font-bold tracking-tight tabular-nums text-foreground">
            {formatScheduleInr(sharedPackageTotal)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Allocated across shooting days (not double-counted)
          </p>
        </div>

        <div className="rounded-2xl border border-blue-500/25 bg-blue-500/[0.06] px-5 py-4 shadow-xs">
          <p className="text-xs font-semibold text-blue-700 dark:text-blue-300">
            Schedule Total
          </p>
          <p className="mt-1 text-lg font-bold tracking-tight tabular-nums text-blue-700 dark:text-blue-300">
            {formatScheduleInr(revisedEstimate)}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Shooting Days + Production Period Estimates
          </p>
        </div>
      </section>

      {/* DEPARTMENT ESTIMATE BREAKDOWN */}

      <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-xs">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <h3 className="text-base font-semibold text-foreground">
              Department Estimate Breakdown
            </h3>

            <p className="text-xs text-muted-foreground">
              Click a department to inspect subcategories and estimated
              line items.
            </p>
          </div>
        </div>

        {departments.length === 0 ? (
          <div className="p-8 text-center">
            <Layers
              size={22}
              className="mx-auto text-muted-foreground"
            />

            <p className="mt-2 text-sm font-medium text-foreground">
              No department estimates added yet
            </p>

            <p className="mt-1 text-xs text-muted-foreground">
              Open any shooting day and add department estimates to
              populate this summary.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-border">
            {departments.map((dept) => {
              const isOpen = Boolean(
                expandedDepts[dept.department_key]
              );

              const panelId =
                `department-panel-${dept.department_key}`;

              return (
                <div key={dept.department_key}>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={panelId}
                    onClick={() =>
                      toggleDept(dept.department_key)
                    }
                    className="flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-accent/50"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      {isOpen ? (
                        <ChevronDown
                          size={16}
                          className="shrink-0 text-blue-600 dark:text-blue-400"
                        />
                      ) : (
                        <ChevronRight
                          size={16}
                          className="shrink-0 text-muted-foreground"
                        />
                      )}

                      <span className="truncate font-semibold text-foreground">
                        {dept.name}
                      </span>

                      <span className="rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                        {dept.is_custom ? "Custom" : "Built-in"}
                      </span>
                    </div>

                    <div className="flex shrink-0 items-center gap-6 text-right text-sm tabular-nums">
                      <div>
                        <p className="text-[11px] text-muted-foreground">
                          Original
                        </p>

                        <p className="font-medium text-foreground">
                          {formatScheduleInr(
                            dept.original_estimate
                          )}
                        </p>
                      </div>

                      <div>
                        <p className="text-[11px] text-muted-foreground">
                          Revised
                        </p>

                        <p className="font-bold text-blue-700 dark:text-blue-300">
                          {formatScheduleInr(
                            dept.revised_estimate
                          )}
                        </p>
                      </div>
                    </div>
                  </button>

                  {isOpen && (
                    <div
                      id={panelId}
                      className="space-y-3 border-t border-border/70 bg-muted/25 px-6 py-3"
                    >
                      {(dept.subcategories || []).map((sub) => (
                        <div
                          key={sub.name}
                          className="rounded-xl border border-border bg-card p-3.5"
                        >
                          <div className="flex items-center justify-between border-b border-border/60 pb-2 text-sm">
                            <span className="font-semibold text-foreground">
                              {sub.name}
                            </span>

                            <div className="flex items-center gap-4 text-xs tabular-nums">
                              <span className="text-muted-foreground">
                                Orig:{" "}
                                {formatScheduleInr(
                                  sub.original_estimate
                                )}
                              </span>

                              <span className="font-semibold text-foreground">
                                Rev:{" "}
                                {formatScheduleInr(
                                  sub.revised_estimate
                                )}
                              </span>
                            </div>
                          </div>

                          <div className="mt-2 divide-y divide-border/50 text-xs">
                            {(sub.items || []).map((item, idx) => (
                              <div
                                key={`${item.id ?? "deleted"}-${item.day_number}-${idx}`}
                                className="flex flex-wrap items-center justify-between gap-2 py-2"
                              >
                                <div className="flex min-w-0 items-center gap-2">
                                  {item.scope === "PERIOD_COST" ||
                                  item.day_number == null ? (
                                    <span className="rounded bg-blue-500/12 px-1.5 py-0.5 font-medium text-blue-700 dark:text-blue-300">
                                      Period Cost
                                    </span>
                                  ) : (
                                    <span className="rounded bg-slate-500/12 px-1.5 py-0.5 font-medium text-slate-700 dark:text-slate-300">
                                      Day {item.day_number}
                                    </span>
                                  )}

                                  <span
                                    className={`truncate font-medium ${
                                      item.is_deleted
                                        ? "text-muted-foreground line-through"
                                        : "text-foreground"
                                    }`}
                                  >
                                    {item.item_name}
                                  </span>

                                  {item.is_deleted && (
                                    <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                                      Deleted (Recovered)
                                    </span>
                                  )}
                                </div>

                                <div className="flex items-center gap-4 tabular-nums">
                                  <span className="text-muted-foreground">
                                    Orig:{" "}
                                    {formatScheduleInr(
                                      item.original_estimate
                                    )}
                                  </span>

                                  <span className="font-semibold text-foreground">
                                    Rev:{" "}
                                    {formatScheduleInr(
                                      item.revised_estimate
                                    )}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* PRODUCTION PERIOD & ONE-TIME ESTIMATES */}

      <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-xs">
        <div className="border-b border-border px-5 py-4">
          <h3 className="text-base font-semibold text-foreground">
            Production Period & One-Time Estimates
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Schedule-level subscriptions, licences, rentals, and artist/crew engagements (includes recovered deleted items in Original Estimate).
          </p>
        </div>

        {periodCostRows.length === 0 ? (
          <div className="p-8 text-center">
            <Layers size={22} className="mx-auto text-muted-foreground" />
            <p className="mt-2 text-sm font-medium text-foreground">
              No production period estimates recorded
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/40 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th className="px-5 py-3">Item Description</th>
                  <th className="px-5 py-3">Department</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Period</th>
                  <th className="px-5 py-3 text-right">Original Estimate</th>
                  <th className="px-5 py-3 text-right">Revised Estimate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {periodCostRows.map((pc, idx) => {
                  const typeMeta = getPeriodTypeMeta(pc.period_type);
                  return (
                    <tr
                      key={`${pc.id ?? "deleted-pc"}-${idx}`}
                      className="transition-colors hover:bg-accent/40"
                    >
                      <td className="px-5 py-3 font-medium text-foreground">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={
                              pc.is_deleted
                                ? "text-muted-foreground line-through"
                                : "text-foreground"
                            }
                          >
                            {pc.item_name}
                          </span>
                          {pc.is_deleted && (
                            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                              Deleted (Recovered)
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-3 text-xs text-muted-foreground">
                        {[pc.department_name, pc.subcategory_name]
                          .filter(Boolean)
                          .join(" › ")}
                      </td>
                      <td className="px-5 py-3">
                        <span
                          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${typeMeta.badgeClass}`}
                        >
                          {typeMeta.label}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-xs text-muted-foreground">
                        {pc.period_start_date && pc.period_end_date
                          ? `${formatScheduleDate(pc.period_start_date)} – ${formatScheduleDate(pc.period_end_date)}`
                          : pc.period_start_date
                            ? `From ${formatScheduleDate(pc.period_start_date)}`
                            : "—"}
                      </td>
                      <td className="px-5 py-3 text-right tabular-nums text-muted-foreground">
                        {formatScheduleInr(pc.original_estimate)}
                      </td>
                      <td className="px-5 py-3 text-right font-semibold tabular-nums text-foreground">
                        {formatScheduleInr(pc.revised_estimate)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* DAY-WISE ESTIMATE TOTALS */}

      <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-xs">
        <div className="border-b border-border px-5 py-4">
          <h3 className="text-base font-semibold text-foreground">
            Day-Wise Estimate Totals
          </h3>

          <p className="mt-0.5 text-xs text-muted-foreground">
            Includes original shooting days and extension days.
          </p>
        </div>

        {shootingDays.length === 0 ? (
          <div className="p-8 text-center">
            <Layers
              size={22}
              className="mx-auto text-muted-foreground"
            />

            <p className="mt-2 text-sm font-medium text-foreground">
              No shooting days available
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/40 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th className="px-5 py-3">Day</th>
                  <th className="px-5 py-3">Shooting Date</th>
                  <th className="px-5 py-3 text-right">
                    Original Estimate
                  </th>
                  <th className="px-5 py-3 text-right">
                    Revised Estimate
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-border">
                {shootingDays.map((day) => (
                  <tr
                    key={day.shooting_day_id}
                    className="transition-colors hover:bg-accent/40"
                  >
                    <td className="px-5 py-3 font-medium text-foreground">
                      <div className="flex items-center gap-2">
                        <span>Day {day.day_number}</span>

                        {day.is_extension && (
                          <span className="rounded-full border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-700 dark:text-blue-300">
                            Extension
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="px-5 py-3 text-muted-foreground">
                      {formatScheduleDate(
                        day.shoot_date,
                        "Not scheduled"
                      )}
                    </td>

                    <td className="px-5 py-3 text-right tabular-nums text-muted-foreground">
                      {formatScheduleInr(
                        day.original_estimate
                      )}
                    </td>

                    <td className="px-5 py-3 text-right font-semibold tabular-nums text-foreground">
                      {formatScheduleInr(
                        day.revised_estimate
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}