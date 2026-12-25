import { useEffect, useId, useMemo, useState } from "react";
import { CalendarPlus, Check, Loader2, X } from "lucide-react";

import { useApplyExtensionImpact } from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDate,
  formatScheduleInr,
  getPeriodTypeMeta,
} from "../../utils/scheduleUtils";

function buildDefaultDraft(pc, defaultDaysCount = 1) {
  const hasExtRate =
    pc.extension_unit_rate != null && Number(pc.extension_unit_rate) > 0;
  const hasBaseRate = pc.rate != null && Number(pc.rate) >= 0;
  const hasHoldRate = pc.hold_rate != null && Number(pc.hold_rate) >= 0;
  const isRateMode = pc.calculation_mode !== "FIXED";

  return {
    selected: false,
    additionalDays: isRateMode ? String(defaultDaysCount || 1) : "0",
    overrideRate: "",
    useExistingRate: isRateMode && !hasExtRate && hasBaseRate,
    additionalHoldDays: "0",
    overrideHoldRate: "",
    useExistingHoldRate: hasHoldRate,
    additionalFixedAmount: isRateMode ? "0" : "",
    newPeriodEndDate: pc.period_end_date || "",
    newReturnTravelDate: pc.return_travel_date || "",
    reason: "",
  };
}

function computeRowDelta(pc, draft) {
  if (!draft?.selected) return 0;

  const hasExtRate =
    pc.extension_unit_rate != null && Number(pc.extension_unit_rate) > 0;
  const hasBaseRate = pc.rate != null && Number(pc.rate) >= 0;
  const hasHoldRate = pc.hold_rate != null && Number(pc.hold_rate) >= 0;

  const addDays = Number(draft.additionalDays || 0);
  const resolvedRate =
    draft.overrideRate !== ""
      ? Number(draft.overrideRate)
      : hasExtRate
        ? Number(pc.extension_unit_rate)
        : draft.useExistingRate && hasBaseRate
          ? Number(pc.rate)
          : null;

  const daysAmt =
    addDays > 0 && resolvedRate != null && Number.isFinite(resolvedRate)
      ? addDays * resolvedRate
      : 0;

  const addHold = Number(draft.additionalHoldDays || 0);
  const resolvedHoldRate =
    draft.overrideHoldRate !== ""
      ? Number(draft.overrideHoldRate)
      : draft.useExistingHoldRate && hasHoldRate
        ? Number(pc.hold_rate)
        : null;

  const holdAmt =
    addHold > 0 &&
    resolvedHoldRate != null &&
    Number.isFinite(resolvedHoldRate)
      ? addHold * resolvedHoldRate
      : 0;

  const fixedAmt = Number(draft.additionalFixedAmount || 0);
  const safeFixed = Number.isFinite(fixedAmt) && fixedAmt > 0 ? fixedAmt : 0;

  return Math.round((daysAmt + holdAmt + safeFixed + Number.EPSILON) * 100) / 100;
}

function ExtensionImpactModalInner({
  productionId,
  scheduleId,
  scheduleName = "",
  scheduleDays = [],
  periodCosts = [],
  defaultTriggeredDayId = null,
  defaultAddedDaysCount = 1,
  onNotify,
  onClose,
}) {
  const titleId = useId();
  const applyMutation = useApplyExtensionImpact(productionId, scheduleId);
  const isSubmitting = applyMutation.isPending;

  const [triggeredDayId, setTriggeredDayId] = useState(() => {
    if (defaultTriggeredDayId != null) return String(defaultTriggeredDayId);
    const lastExt = [...scheduleDays].reverse().find((d) => d.is_extension);
    return lastExt?.id != null ? String(lastExt.id) : "";
  });
  const [batchReason, setBatchReason] = useState("");
  const [drafts, setDrafts] = useState(() => {
    const init = {};
    for (const pc of periodCosts) {
      init[pc.id] = buildDefaultDraft(pc, defaultAddedDaysCount);
    }
    return init;
  });
  const [error, setError] = useState("");

  useEffect(() => {
    const onEsc = (e) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, [isSubmitting, onClose]);

  const toggleSelected = (pcId) => {
    setDrafts((prev) => {
      const current = prev[pcId] || { selected: false };
      return {
        ...prev,
        [pcId]: {
          ...current,
          selected: !current.selected,
        },
      };
    });
    setError("");
  };

  const updateDraftField = (pcId, field, value) => {
    setDrafts((prev) => ({
      ...prev,
      [pcId]: {
        ...(prev[pcId] || {}),
        [field]: value,
      },
    }));
    setError("");
  };

  const selectedCosts = useMemo(
    () => periodCosts.filter((pc) => drafts[pc.id]?.selected),
    [periodCosts, drafts]
  );

  const totalExtensionDelta = useMemo(
    () =>
      selectedCosts.reduce(
        (sum, pc) => sum + computeRowDelta(pc, drafts[pc.id]),
        0
      ),
    [selectedCosts, drafts]
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setError("");

    if (selectedCosts.length === 0) {
      setError(
        "Select at least one production period estimate to extend, or choose Skip / Close."
      );
      return;
    }

    const extensions = [];

    for (const pc of selectedCosts) {
      const d = drafts[pc.id];
      const addDays = Number(d.additionalDays || 0);
      const addHold = Number(d.additionalHoldDays || 0);
      const addFixed = Number(d.additionalFixedAmount || 0);

      if (!(addDays > 0) && !(addHold > 0) && !(addFixed > 0)) {
        setError(
          `Provide Additional Days, Hold Days, or Additional Fixed Amount for "${pc.item_name}".`
        );
        return;
      }

      const hasExtRate =
        pc.extension_unit_rate != null && Number(pc.extension_unit_rate) > 0;
      const hasBaseRate = pc.rate != null && Number(pc.rate) >= 0;
      const hasHoldRate = pc.hold_rate != null && Number(pc.hold_rate) >= 0;

      if (
        addDays > 0 &&
        d.overrideRate === "" &&
        !hasExtRate &&
        !(d.useExistingRate && hasBaseRate)
      ) {
        setError(
          `Provide an Extension Override Rate or enable existing rate for "${pc.item_name}".`
        );
        return;
      }

      if (
        addHold > 0 &&
        d.overrideHoldRate === "" &&
        !(d.useExistingHoldRate && hasHoldRate)
      ) {
        setError(
          `Provide an Override Hold Rate or enable existing hold rate for "${pc.item_name}".`
        );
        return;
      }

      if (
        d.newPeriodEndDate &&
        d.newReturnTravelDate &&
        d.newReturnTravelDate < d.newPeriodEndDate
      ) {
        setError(
          `Return travel date cannot be earlier than period end date for "${pc.item_name}".`
        );
        return;
      }

      const entry = {
        period_cost_id: Number(pc.id),
        additional_days: Number(addDays || 0).toFixed(2),
        additional_hold_days: Number(addHold || 0).toFixed(2),
        additional_fixed_amount: Number(addFixed || 0).toFixed(2),
        use_existing_rate: Boolean(d.useExistingRate),
        use_existing_hold_rate: Boolean(d.useExistingHoldRate),
        new_period_end_date: d.newPeriodEndDate || null,
        new_return_travel_date: d.newReturnTravelDate || null,
        reason: (d.reason || "").trim(),
      };

      if (d.overrideRate !== "") {
        entry.override_rate = Number(d.overrideRate).toFixed(2);
      }
      if (d.overrideHoldRate !== "") {
        entry.override_hold_rate = Number(d.overrideHoldRate).toFixed(2);
      }

      extensions.push(entry);
    }

    try {
      const result = await applyMutation.mutateAsync({
        triggered_by_shooting_day_id: triggeredDayId
          ? Number(triggeredDayId)
          : null,
        reason: batchReason.trim(),
        extensions,
      });
      onNotify?.({
        type: "success",
        title: "Selective extension impact applied",
        message: `Extended ${result.updated_period_costs?.length || extensions.length} production estimate(s) while preserving original baselines.`,
      });
      onClose();
    } catch (err) {
      setError(
        extractApiErrorMessage(
          err,
          "Unable to apply selected extensions. All changes were rolled back."
        )
      );
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSubmitting) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[92vh] w-full max-w-4xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <CalendarPlus size={18} />
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                Review Extension Impact on Production Costs
              </h2>
              <p className="text-xs text-muted-foreground">
                Select only the rentals, artists, or engagements extended for{" "}
                {scheduleName || "this schedule"}. Original baselines stay unchanged.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close extension impact dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-1 flex-col overflow-hidden">
          <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
            {error && (
              <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">
                {error}
              </div>
            )}

            {/* Batch Triggering Day & Reason */}
            <div className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-muted/20 p-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-foreground">
                  Triggered By Shooting Day (Optional)
                </label>
                <select
                  disabled={isSubmitting}
                  value={triggeredDayId}
                  onChange={(e) => setTriggeredDayId(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                >
                  <option value="">None specified</option>
                  {scheduleDays.map((d) => (
                    <option key={d.id} value={String(d.id)}>
                      Day {d.day_number}
                      {d.is_extension ? " (Extension)" : ""}
                      {d.shoot_date ? ` — ${formatScheduleDate(d.shoot_date)}` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-foreground">
                  Batch Revision Reason (Optional)
                </label>
                <input
                  type="text"
                  maxLength={255}
                  disabled={isSubmitting}
                  value={batchReason}
                  onChange={(e) => setBatchReason(e.target.value)}
                  placeholder="e.g., Bad weather extension — extra shoot day"
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-xs text-foreground outline-none focus:border-blue-600"
                />
              </div>
            </div>

            {periodCosts.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                No active production period estimates exist in this schedule.
              </div>
            ) : (
              <div className="space-y-3">
                {periodCosts.map((pc) => {
                  const draft = drafts[pc.id] || buildDefaultDraft(pc);
                  const typeMeta = getPeriodTypeMeta(pc.period_type);
                  const rowDelta = computeRowDelta(pc, draft);
                  const hasExtRate =
                    pc.extension_unit_rate != null &&
                    Number(pc.extension_unit_rate) > 0;
                  const hasBaseRate = pc.rate != null && Number(pc.rate) >= 0;
                  const hasHoldRate =
                    pc.hold_rate != null && Number(pc.hold_rate) >= 0;

                  return (
                    <div
                      key={pc.id}
                      className={`rounded-xl border p-4 transition-colors ${
                        draft.selected
                          ? "border-blue-600 bg-blue-500/[0.04]"
                          : "border-border bg-background"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <button
                          type="button"
                          onClick={() => toggleSelected(pc.id)}
                          className="flex items-center gap-3 text-left"
                        >
                          <span
                            className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${
                              draft.selected
                                ? "border-blue-600 bg-blue-600 text-white"
                                : "border-input bg-background"
                            }`}
                          >
                            {draft.selected && <Check size={13} />}
                          </span>

                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-sm font-semibold text-foreground">
                                {pc.item_name}
                              </span>
                              <span
                                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium ${typeMeta.badgeClass}`}
                              >
                                {typeMeta.label}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs text-muted-foreground">
                              {pc.department_name} › {pc.subcategory_name} • Original:{" "}
                              {formatScheduleInr(pc.original_estimated_amount)} • Current:{" "}
                              {formatScheduleInr(pc.estimated_amount)}
                            </p>
                          </div>
                        </button>

                        {draft.selected && (
                          <div className="text-right">
                            <span className="text-xs text-muted-foreground">
                              Added Extension
                            </span>
                            <p className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                              +{formatScheduleInr(rowDelta)}
                            </p>
                          </div>
                        )}
                      </div>

                      {draft.selected && (
                        <div className="mt-3 space-y-3 border-t border-border/70 pt-3">
                          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                            <div>
                              <label className="block text-[11px] font-medium text-muted-foreground">
                                Additional Days
                              </label>
                              <input
                                type="number"
                                step="0.5"
                                min="0"
                                disabled={isSubmitting}
                                value={draft.additionalDays}
                                onChange={(e) =>
                                  updateDraftField(
                                    pc.id,
                                    "additionalDays",
                                    e.target.value
                                  )
                                }
                                className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums outline-none focus:border-blue-600"
                              />
                            </div>

                            <div>
                              <label className="block text-[11px] font-medium text-muted-foreground">
                                Override Rate (₹)
                              </label>
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                disabled={isSubmitting}
                                value={draft.overrideRate}
                                onChange={(e) =>
                                  updateDraftField(
                                    pc.id,
                                    "overrideRate",
                                    e.target.value
                                  )
                                }
                                placeholder={
                                  hasExtRate
                                    ? `Ext: ₹${pc.extension_unit_rate}`
                                    : hasBaseRate
                                      ? `Base: ₹${pc.rate}`
                                      : "Enter rate"
                                }
                                className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums outline-none focus:border-blue-600"
                              />
                            </div>

                            <div>
                              <label className="block text-[11px] font-medium text-muted-foreground">
                                Hold Days Added
                              </label>
                              <input
                                type="number"
                                step="0.5"
                                min="0"
                                disabled={isSubmitting}
                                value={draft.additionalHoldDays}
                                onChange={(e) =>
                                  updateDraftField(
                                    pc.id,
                                    "additionalHoldDays",
                                    e.target.value
                                  )
                                }
                                className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums outline-none focus:border-blue-600"
                              />
                            </div>

                            <div>
                              <label className="block text-[11px] font-medium text-muted-foreground">
                                Additional Fixed Fee (₹)
                              </label>
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                disabled={isSubmitting}
                                value={draft.additionalFixedAmount}
                                onChange={(e) =>
                                  updateDraftField(
                                    pc.id,
                                    "additionalFixedAmount",
                                    e.target.value
                                  )
                                }
                                className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums outline-none focus:border-blue-600"
                              />
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-4 text-xs">
                            {!hasExtRate &&
                              hasBaseRate &&
                              draft.overrideRate === "" && (
                                <label className="inline-flex cursor-pointer items-center gap-1.5 text-foreground">
                                  <input
                                    type="checkbox"
                                    checked={Boolean(draft.useExistingRate)}
                                    onChange={(e) =>
                                      updateDraftField(
                                        pc.id,
                                        "useExistingRate",
                                        e.target.checked
                                      )
                                    }
                                    className="h-3.5 w-3.5 rounded accent-blue-600"
                                  />
                                  <span>
                                    Use existing rate ({formatScheduleInr(pc.rate)})
                                  </span>
                                </label>
                              )}

                            {hasHoldRate && draft.overrideHoldRate === "" && (
                              <label className="inline-flex cursor-pointer items-center gap-1.5 text-muted-foreground">
                                <input
                                  type="checkbox"
                                  checked={Boolean(draft.useExistingHoldRate)}
                                  onChange={(e) =>
                                    updateDraftField(
                                      pc.id,
                                      "useExistingHoldRate",
                                      e.target.checked
                                    )
                                  }
                                  className="h-3.5 w-3.5 rounded accent-blue-600"
                                />
                                <span>
                                  Use hold rate ({formatScheduleInr(pc.hold_rate)})
                                </span>
                              </label>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-6 py-4">
            <span className="text-xs font-semibold text-blue-700 dark:text-blue-300">
              {selectedCosts.length} Selected • Extension Impact: +
              {formatScheduleInr(totalExtensionDelta)}
            </span>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                disabled={isSubmitting}
                onClick={onClose}
                className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
              >
                Skip for Now
              </button>
              <button
                type="submit"
                disabled={isSubmitting || selectedCosts.length === 0}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:opacity-50"
              >
                {isSubmitting && <Loader2 size={15} className="animate-spin" />}
                <span>Apply Selected Extensions</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function ExtensionImpactModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <ExtensionImpactModalInner
      key={`ext-impact-${props.scheduleId}-${props.defaultTriggeredDayId || "none"}`}
      {...props}
    />
  );
}
