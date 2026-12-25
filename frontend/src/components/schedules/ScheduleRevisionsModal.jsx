import { useEffect, useId } from "react";
import { AlertCircle, History, X } from "lucide-react";

import ScheduleRefreshButton from "./ScheduleRefreshButton";
import { useScheduleRevisions } from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import { formatScheduleInr } from "../../utils/scheduleUtils";

const ACTION_BADGE_MAP = {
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

function ScheduleRevisionsModalInner({
  productionId,
  scheduleId,
  shootingDayId,
  periodCostId,
  title = "Estimate Revision History",
  onClose,
}) {
  const titleId = useId();

  const {
    data: revisions = [],
    isLoading,
    isFetching,
    error,
    refetch,
  } = useScheduleRevisions(productionId, scheduleId, {
    shootingDayId,
    periodCostId,
    enabled: true,
  });

  useEffect(() => {
    const handleEsc = (e) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleEsc);
    return () => document.removeEventListener("keydown", handleEsc);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <History size={18} />
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                {title}
              </h2>
              <p className="text-xs text-muted-foreground">
                Immutable estimate audit trail
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <ScheduleRefreshButton
              onRefresh={refetch}
              isFetching={isFetching}
              size="sm"
              surface="background"
              ariaLabel="Refresh revisions"
            />
            <button
              type="button"
              onClick={onClose}
              aria-label="Close revisions dialog"
              className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {isLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div
                  key={i}
                  className="h-20 animate-pulse rounded-xl border border-border bg-muted/40"
                />
              ))}
            </div>
          ) : error ? (
            <div className="flex items-start gap-2.5 rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
              <AlertCircle size={18} className="mt-0.5 shrink-0" />
              <span>
                {extractApiErrorMessage(error, "Unable to load revisions.")}
              </span>
            </div>
          ) : revisions.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              No estimate revisions recorded yet.
            </div>
          ) : (
            <div className="space-y-3">
              {revisions.map((rev) => {
                const badgeCls =
                  ACTION_BADGE_MAP[rev.action_type] ||
                  "border-border bg-muted text-foreground";
                const isDeletedItem =
                  rev.estimate_item_id === null &&
                  rev.estimate_item_id_snapshot !== null;
                const isPeriodCost =
                  rev.period_cost_id !== null ||
                  rev.period_cost_id_snapshot !== null;
                const isDeletedPeriodCost =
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
                        {isPeriodCost && (
                          <span className="rounded bg-blue-500/12 px-2 py-0.5 text-xs font-medium text-blue-700 dark:text-blue-300">
                            Production Estimate
                          </span>
                        )}
                        {isDeletedItem && (
                          <span className="text-[11px] text-muted-foreground">
                            Snapshot ID #{rev.estimate_item_id_snapshot}
                          </span>
                        )}
                        {isDeletedPeriodCost && (
                          <span className="text-[11px] text-muted-foreground">
                            Period Cost Snapshot #{rev.period_cost_id_snapshot}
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
                      <p className="mt-1.5 text-xs text-muted-foreground">
                        {rev.reason ? `Reason: ${rev.reason}` : ""}
                        {rev.reason && rev.changed_by_email ? " • " : ""}
                        {rev.changed_by_email
                          ? `By ${rev.changed_by_email}`
                          : ""}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="flex justify-end border-t border-border px-6 py-3.5">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ScheduleRevisionsModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <ScheduleRevisionsModalInner
      key={`rev-${props.scheduleId}-${props.shootingDayId || "all"}-${props.periodCostId || "all"}`}
      {...props}
    />
  );
}