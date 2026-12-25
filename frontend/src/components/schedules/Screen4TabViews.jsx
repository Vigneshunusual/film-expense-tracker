import { useState } from "react";
import { AlertCircle, History, Link2, Plus } from "lucide-react";

import {
  useScheduleRevisions,
  useSharedCosts,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import { formatScheduleInr } from "../../utils/scheduleUtils";
import ScheduleRefreshButton from "./ScheduleRefreshButton";

export function SharedCostsTabPanel({
  productionId,
  scheduleId,
  isReadOnly = false,
  onOpenSharedCostsModal,
}) {
  const {
    data: sharedCosts = [],
    isLoading,
    isFetching,
    error,
    refetch,
  } = useSharedCosts(productionId, scheduleId);

  const totalSharedPackage = sharedCosts.reduce(
    (sum, sc) => sum + Number(sc.total_amount || 0),
    0
  );

  return (
    <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
            <Link2 size={17} />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">
              Shared Costs (Allocated Across Shooting Days)
            </h2>
            <p className="text-xs text-muted-foreground">
              Shared packages contribute to schedule totals strictly through their allocated shooting-day items (never double-counted).
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="inline-flex h-8 items-center rounded-xl border border-border bg-background px-3 text-xs font-semibold tabular-nums text-foreground">
            Total Package: {formatScheduleInr(totalSharedPackage)}
          </span>
          <ScheduleRefreshButton
            onRefresh={refetch}
            isFetching={isFetching}
            size="sm"
            ariaLabel="Refresh shared costs"
          />
          {!isReadOnly && (
            <button
              type="button"
              onClick={onOpenSharedCostsModal}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
            >
              <Plus size={14} />
              <span>Manage Shared Costs</span>
            </button>
          )}
        </div>
      </div>

      <div className="mt-4">
        {isLoading ? (
          <div className="space-y-2.5">
            {[1, 2].map((i) => (
              <div
                key={i}
                className="h-16 animate-pulse rounded-xl border border-border bg-muted/40"
              />
            ))}
          </div>
        ) : error ? (
          <div className="rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-xs text-destructive">
            {extractApiErrorMessage(error, "Unable to load shared costs.")}
          </div>
        ) : sharedCosts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center">
            <p className="text-sm font-medium text-foreground">
              No shared costs configured for this schedule
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Split a package rate (e.g., generator rental or multi-day crew package) across multiple shooting days.
            </p>
            {!isReadOnly && (
              <button
                type="button"
                onClick={onOpenSharedCostsModal}
                className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-4 text-xs font-semibold text-white hover:bg-blue-700"
              >
                <Plus size={14} />
                <span>Add Shared Cost</span>
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {sharedCosts.map((sc) => (
              <div
                key={sc.id}
                className="rounded-xl border border-slate-200/90 bg-background p-4 dark:border-slate-800"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-foreground">
                      {sc.title}
                    </h3>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {sc.department_name} › {sc.subcategory_name}
                    </p>
                  </div>
                  <span className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                    {formatScheduleInr(sc.total_amount)}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2.5 text-xs text-muted-foreground">
                  <span>
                    {sc.allocation_method === "CUSTOM"
                      ? "Custom Split"
                      : "Equal Split"}{" "}
                    • {(sc.allocations || []).length} day(s)
                  </span>
                  <button
                    type="button"
                    onClick={onOpenSharedCostsModal}
                    className="font-semibold text-blue-600 hover:underline dark:text-blue-400"
                  >
                    {isReadOnly ? "View Allocations" : "Edit / Reallocate"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

const REVISION_ACTION_STYLES = {
  INITIAL:
    "border-slate-500/25 bg-slate-500/12 text-slate-700 dark:text-slate-300",
  ITEM_CREATED:
    "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  ITEM_UPDATED:
    "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  ITEM_DELETED:
    "border-destructive/30 bg-destructive/12 text-destructive",
  DAY_CANCELLED:
    "border-amber-500/30 bg-amber-500/12 text-amber-700 dark:text-amber-300",
  DAY_RESTORED:
    "border-sky-500/25 bg-sky-500/12 text-sky-700 dark:text-sky-300",
  SHARED_COST_ALLOCATED:
    "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  SHARED_COST_UPDATED:
    "border-sky-500/25 bg-sky-500/12 text-sky-700 dark:text-sky-300",
  SHARED_COST_REMOVED:
    "border-amber-500/30 bg-amber-500/12 text-amber-700 dark:text-amber-300",
  PERIOD_COST_CREATED:
    "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  PERIOD_COST_UPDATED:
    "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  PERIOD_COST_EXTENDED:
    "border-cyan-500/25 bg-cyan-500/12 text-cyan-700 dark:text-cyan-300",
  PERIOD_COST_DELETED:
    "border-destructive/30 bg-destructive/12 text-destructive",
};

export function RevisionHistoryTabPanel({
  productionId,
  scheduleId,
  dayId,
  dayNumber,
}) {
  const [scope, setScope] = useState("all");

  const {
    data: revisions = [],
    isLoading,
    isFetching,
    error,
    refetch,
  } = useScheduleRevisions(productionId, scheduleId, {
    shootingDayId: scope === "day" ? dayId : undefined,
    enabled: true,
  });

  return (
    <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
            <History size={17} />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">
              Estimate Revision History
            </h2>
            <p className="text-xs text-muted-foreground">
              Immutable audit log across daily items, shared costs, extensions, and deleted item snapshots
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-border bg-background p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setScope("all")}
              className={`rounded-lg px-3 py-1 font-medium ${
                scope === "all"
                  ? "bg-blue-600 text-white"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Entire Schedule
            </button>
            <button
              type="button"
              onClick={() => setScope("day")}
              className={`rounded-lg px-3 py-1 font-medium ${
                scope === "day"
                  ? "bg-blue-600 text-white"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Day {dayNumber} Only
            </button>
          </div>

          <ScheduleRefreshButton
            onRefresh={refetch}
            isFetching={isFetching}
            size="sm"
            ariaLabel="Refresh revision history"
          />
        </div>
      </div>

      <div className="mt-4">
        {isLoading ? (
          <div className="space-y-2.5">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-20 animate-pulse rounded-xl border border-border bg-muted/40"
              />
            ))}
          </div>
        ) : error ? (
          <div className="flex items-center gap-2 rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-xs text-destructive">
            <AlertCircle size={15} />
            <span>
              {extractApiErrorMessage(error, "Unable to load revision history.")}
            </span>
          </div>
        ) : revisions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
            No estimate revisions recorded yet.
          </div>
        ) : (
          <div className="space-y-2.5">
            {revisions.map((rev) => {
              const badgeCls =
                REVISION_ACTION_STYLES[rev.action_type] ||
                "border-border bg-muted text-foreground";
              const isDeletedItem =
                rev.estimate_item_id === null &&
                rev.estimate_item_id_snapshot !== null;
              const isDeletedPeriod =
                rev.period_cost_id === null &&
                rev.period_cost_id_snapshot !== null;

              return (
                <div
                  key={rev.id}
                  className="rounded-xl border border-slate-200/90 bg-background p-4 text-sm dark:border-slate-800"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold text-muted-foreground">
                        #{rev.revision_number}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badgeCls}`}
                      >
                        {rev.action_type.replaceAll("_", " ")}
                      </span>
                      {rev.day_number && (
                        <span className="rounded bg-slate-500/12 px-2 py-0.5 text-xs font-medium text-foreground">
                          Day {rev.day_number}
                        </span>
                      )}
                      {(isDeletedItem || isDeletedPeriod) && (
                        <span className="text-[11px] text-muted-foreground">
                          Deleted Snapshot #{rev.estimate_item_id_snapshot ?? rev.period_cost_id_snapshot}
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {new Date(rev.created_at).toLocaleString("en-IN")}
                    </span>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                    <p className="font-medium text-foreground">
                      {[
                        rev.department_name,
                        rev.subcategory_name,
                        rev.item_name,
                      ]
                        .filter(Boolean)
                        .join(" › ")}
                    </p>
                    <div className="text-xs font-semibold tabular-nums">
                      {rev.previous_amount !== null && (
                        <span className="text-muted-foreground">
                          {formatScheduleInr(rev.previous_amount)} →{" "}
                        </span>
                      )}
                      {rev.new_amount !== null && (
                        <span className="text-blue-600 dark:text-blue-400">
                          {formatScheduleInr(rev.new_amount)}
                        </span>
                      )}
                    </div>
                  </div>

                  {(rev.reason || rev.changed_by_email) && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {rev.reason ? `Reason: ${rev.reason}` : ""}
                      {rev.reason && rev.changed_by_email ? " • " : ""}
                      {rev.changed_by_email ? `By ${rev.changed_by_email}` : ""}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
