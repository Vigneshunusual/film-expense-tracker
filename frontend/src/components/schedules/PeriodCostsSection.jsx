import { useMemo, useState } from "react";
import {
  CalendarPlus,
  History,
  Layers,
  Pencil,
  Plus,
  Search,
  Trash2,
} from "lucide-react";

import {
  useDeletePeriodCost,
  usePeriodCosts,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDate,
  formatScheduleInr,
  getChargeableDayRuleLabel,
  getPeriodTypeMeta,
} from "../../utils/scheduleUtils";
import ExtendPeriodCostModal from "./ExtendPeriodCostModal";
import PeriodCostModal from "./PeriodCostModal";
import ScheduleDeleteConfirmModal from "./ScheduleDeleteConfirmModal";
import ScheduleRevisionsModal from "./ScheduleRevisionsModal";

export default function PeriodCostsSection({
  productionId,
  scheduleId,
  dayId = null,
  scheduleName = "",
  scheduleDays = [],
  periodCostsTotal = "0.00",
  isReadOnly = false,
  expanded = false,
  defaultDeptSummary = null,
  externalCreateSignal = 0,
  onNotify,
}) {
  const {
    data: periodCosts = [],
    isLoading,
    error,
    refetch,
  } = usePeriodCosts(productionId, scheduleId);

  const deleteMutation = useDeletePeriodCost(productionId, scheduleId, dayId);

  const [searchQuery, setSearchQuery] = useState("");
  const [modalState, setModalState] = useState(null);
  const [lastSignal, setLastSignal] = useState(externalCreateSignal);
  const [extendTarget, setExtendTarget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [revisionsTarget, setRevisionsTarget] = useState(null);

  if (externalCreateSignal !== lastSignal) {
    setLastSignal(externalCreateSignal);
    if (!isReadOnly && externalCreateSignal > 0) {
      setModalState({ mode: "create", periodCost: null });
    }
  }

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const filteredPeriodCosts = useMemo(() => {
    if (!expanded || !normalizedQuery) return periodCosts;
    return periodCosts.filter(
      (pc) =>
        (pc.item_name || "").toLowerCase().includes(normalizedQuery) ||
        (pc.department_name || "").toLowerCase().includes(normalizedQuery) ||
        (pc.subcategory_name || "").toLowerCase().includes(normalizedQuery) ||
        (pc.group_label || "").toLowerCase().includes(normalizedQuery)
    );
  }, [periodCosts, expanded, normalizedQuery]);

  const computedTotal = useMemo(() => {
    if (periodCosts.length === 0 && periodCostsTotal != null) {
      return Number(periodCostsTotal || 0);
    }
    return periodCosts.reduce(
      (sum, pc) => sum + Number(pc.estimated_amount || 0),
      0
    );
  }, [periodCosts, periodCostsTotal]);

  const originalTotal = useMemo(
    () =>
      periodCosts.reduce(
        (sum, pc) => sum + Number(pc.original_estimated_amount || 0),
        0
      ),
    [periodCosts]
  );

  const extensionTotal = useMemo(
    () =>
      periodCosts.reduce(
        (sum, pc) => sum + Number(pc.extension_amount || 0),
        0
      ),
    [periodCosts]
  );

  const handleConfirmDelete = async () => {
    if (!deleteTarget || deleteMutation.isPending) return;
    try {
      await deleteMutation.mutateAsync({
        periodCostId: deleteTarget.id,
      });
      onNotify?.({
        type: "success",
        title: "Production estimate deleted",
        message: `Removed "${deleteTarget.item_name}" (revision snapshot preserved).`,
      });
      setDeleteTarget(null);
    } catch (err) {
      setDeleteTarget(null);
      onNotify?.({
        type: "error",
        title: "Unable to delete production estimate",
        message: extractApiErrorMessage(
          err,
          "Failed to delete production estimate."
        ),
      });
    }
  };

  const renderPeriodDetails = (pc) => {
    const parts = [];
    if (pc.period_start_date && pc.period_end_date) {
      parts.push(
        `${formatScheduleDate(pc.period_start_date)} – ${formatScheduleDate(
          pc.period_end_date
        )}`
      );
    } else if (pc.period_start_date) {
      parts.push(`From ${formatScheduleDate(pc.period_start_date)}`);
    } else if (pc.period_end_date) {
      parts.push(`Until ${formatScheduleDate(pc.period_end_date)}`);
    }

    if (pc.calculation_mode !== "FIXED" && pc.quantity != null) {
      parts.push(`${Number(pc.quantity)} ${pc.unit || "units"}`);
    }

    if (pc.chargeable_day_rule && pc.chargeable_day_rule !== "MANUAL") {
      parts.push(getChargeableDayRuleLabel(pc.chargeable_day_rule));
    }

    if (pc.hold_days && Number(pc.hold_days) > 0) {
      parts.push(`Hold: ${Number(pc.hold_days)}d`);
    }

    if (parts.length === 0) return "—";
    return parts.join(" • ");
  };

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200/90 bg-card shadow-xs dark:border-slate-800">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-slate-50/70 px-5 py-4 dark:bg-slate-900/40">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-500/20 bg-blue-500/10 text-blue-600 dark:text-blue-400">
            <Layers size={17} />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-foreground sm:text-base">
              Production Period & One-time Estimates
              {scheduleName ? ` (${scheduleName})` : ""}
            </h2>
            <p className="text-xs text-muted-foreground">
              Costs not tied to a specific shooting day (e.g., software, subscriptions, office rent, travel-day rentals)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex h-8 items-center rounded-xl border border-border bg-background px-3 text-xs font-semibold tabular-nums text-foreground">
            Total: {formatScheduleInr(computedTotal)}
          </span>

          {!isReadOnly && (
            <button
              type="button"
              onClick={() => setModalState({ mode: "create", periodCost: null })}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
            >
              <Plus size={14} />
              <span>Add Production Estimate</span>
            </button>
          )}
        </div>
      </div>

      {/* Expanded mode bar (on Production Estimates tab) */}
      {expanded && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background/60 px-5 py-3">
          <div className="relative w-full sm:max-w-xs">
            <Search
              size={14}
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search production estimates..."
              aria-label="Search production estimates"
              className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-8 text-xs text-foreground outline-none focus:border-blue-600"
            />
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs">
            <span className="text-muted-foreground">
              Original Baseline:{" "}
              <strong className="tabular-nums text-foreground">
                {formatScheduleInr(originalTotal)}
              </strong>
            </span>
            <span className="text-cyan-700 dark:text-cyan-300">
              Extensions:{" "}
              <strong className="tabular-nums">
                +{formatScheduleInr(extensionTotal)}
              </strong>
            </span>
            <span className="font-semibold text-blue-700 dark:text-blue-300">
              Total:{" "}
              <strong className="tabular-nums">
                {formatScheduleInr(computedTotal)}
              </strong>
            </span>
          </div>
        </div>
      )}

      {/* Body */}
      <div className="p-4 sm:p-5">
        {isLoading ? (
          <div className="space-y-2.5">
            {[1, 2].map((i) => (
              <div
                key={i}
                className="h-12 animate-pulse rounded-xl border border-border bg-muted/40"
              />
            ))}
          </div>
        ) : error ? (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive">
            <span>
              {extractApiErrorMessage(
                error,
                "Unable to load production period estimates."
              )}
            </span>
            <button
              type="button"
              onClick={() => refetch()}
              className="rounded-lg border border-destructive/30 px-2.5 py-1 font-semibold hover:bg-destructive/10"
            >
              Retry
            </button>
          </div>
        ) : filteredPeriodCosts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-6 text-center text-xs text-muted-foreground">
            {normalizedQuery
              ? `No production estimates matched "${searchQuery.trim()}".`
              : "No production period or one-time estimates added to this schedule yet."}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-border text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  <th className="py-2 pr-3">Item Description</th>
                  <th className="py-2 pr-3">Department</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Period / Details</th>
                  <th className="py-2 pr-3 text-right">Amount (₹)</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredPeriodCosts.map((pc) => {
                  const typeMeta = getPeriodTypeMeta(pc.period_type);
                  const hasExt = Number(pc.extension_amount || 0) > 0;

                  return (
                    <tr
                      key={pc.id}
                      className="border-b border-border/50 last:border-none hover:bg-muted/20"
                    >
                      <td className="min-w-[180px] py-2.5 pr-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-medium text-foreground">
                            {pc.item_name}
                          </span>
                          {pc.is_extension_cost && (
                            <span className="rounded-full border border-cyan-500/30 bg-cyan-500/12 px-2 py-0.5 text-[10px] font-semibold text-cyan-700 dark:text-cyan-300">
                              Extension Item
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {[pc.subcategory_name, pc.group_label || pc.notes]
                            .filter(Boolean)
                            .join(" • ")}
                        </p>
                      </td>

                      <td className="whitespace-nowrap py-2.5 pr-3 text-xs text-foreground">
                        {pc.department_name}
                      </td>

                      <td className="whitespace-nowrap py-2.5 pr-3">
                        <span
                          className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${typeMeta.badgeClass}`}
                        >
                          {typeMeta.label}
                        </span>
                      </td>

                      <td className="max-w-[220px] py-2.5 pr-3 text-xs text-muted-foreground">
                        {renderPeriodDetails(pc)}
                      </td>

                      <td className="whitespace-nowrap py-2.5 pr-3 text-right">
                        <span className="font-semibold tabular-nums text-foreground">
                          {formatScheduleInr(pc.estimated_amount)}
                        </span>
                        {hasExt && (
                          <p className="text-[11px] tabular-nums text-muted-foreground">
                            Orig: {formatScheduleInr(pc.original_estimated_amount)}
                          </p>
                        )}
                      </td>

                      <td className="whitespace-nowrap py-2.5 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => setRevisionsTarget(pc)}
                            title="View item revisions"
                            aria-label={`View revisions for ${pc.item_name}`}
                            className="flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground"
                          >
                            <History size={13} />
                          </button>

                          {!isReadOnly && (
                            <>
                              <button
                                type="button"
                                onClick={() => setExtendTarget(pc)}
                                title="Extend period / rate without altering original baseline"
                                aria-label={`Extend ${pc.item_name}`}
                                className="flex h-7 w-7 items-center justify-center rounded-lg text-cyan-600 hover:bg-cyan-500/10 dark:text-cyan-400"
                              >
                                <CalendarPlus size={13} />
                              </button>

                              <button
                                type="button"
                                onClick={() =>
                                  setModalState({
                                    mode: "edit",
                                    periodCost: pc,
                                  })
                                }
                                title="Edit production estimate"
                                aria-label={`Edit ${pc.item_name}`}
                                className="flex h-7 w-7 items-center justify-center rounded-lg text-blue-600 hover:bg-blue-500/10 dark:text-blue-400"
                              >
                                <Pencil size={13} />
                              </button>

                              <button
                                type="button"
                                onClick={() => setDeleteTarget(pc)}
                                title="Delete production estimate"
                                aria-label={`Delete ${pc.item_name}`}
                                className="flex h-7 w-7 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10"
                              >
                                <Trash2 size={13} />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create / Edit Modal */}
      <PeriodCostModal
        isOpen={Boolean(modalState)}
        productionId={productionId}
        scheduleId={scheduleId}
        dayId={dayId}
        scheduleDays={scheduleDays}
        periodCost={modalState?.periodCost || null}
        defaultDeptSummary={defaultDeptSummary}
        onNotify={onNotify}
        onClose={() => setModalState(null)}
      />

      {/* Extend Modal */}
      <ExtendPeriodCostModal
        isOpen={Boolean(extendTarget)}
        productionId={productionId}
        scheduleId={scheduleId}
        dayId={dayId}
        scheduleDays={scheduleDays}
        periodCost={extendTarget}
        onNotify={onNotify}
        onClose={() => setExtendTarget(null)}
      />

      {/* Item Revisions Modal */}
      <ScheduleRevisionsModal
        isOpen={Boolean(revisionsTarget)}
        productionId={productionId}
        scheduleId={scheduleId}
        periodCostId={revisionsTarget?.id}
        title={
          revisionsTarget
            ? `Revisions — ${revisionsTarget.item_name}`
            : "Estimate Revisions"
        }
        onClose={() => setRevisionsTarget(null)}
      />

      {/* Delete Confirm Modal */}
      <ScheduleDeleteConfirmModal
        isOpen={Boolean(deleteTarget)}
        title={deleteTarget ? `Delete "${deleteTarget.item_name}"?` : ""}
        subtitle={
          deleteTarget
            ? `${deleteTarget.department_name} • ${formatScheduleInr(
                deleteTarget.estimated_amount
              )}`
            : ""
        }
        description={
          deleteTarget
            ? `Are you sure you want to remove "${deleteTarget.item_name}" from production period estimates? Its revision history snapshot will remain preserved.`
            : ""
        }
        confirmLabel="Delete Production Estimate"
        isProcessing={deleteMutation.isPending}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleteMutation.isPending) setDeleteTarget(null);
        }}
      />
    </section>
  );
}
