import { useEffect, useId, useState } from "react";
import { CalendarPlus, Loader2, X } from "lucide-react";

import { useExtendPeriodCost } from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import { formatScheduleInr } from "../../utils/scheduleUtils";

function ExtendPeriodCostModalInner({
  productionId,
  scheduleId,
  dayId = null,
  scheduleDays = [],
  periodCost,
  onNotify,
  onClose,
}) {
  const titleId = useId();
  const extendMutation = useExtendPeriodCost(productionId, scheduleId, dayId);
  const isSubmitting = extendMutation.isPending;

  const hasStoredExtRate =
    periodCost.extension_unit_rate != null &&
    Number(periodCost.extension_unit_rate) > 0;
  const hasBaseRate =
    periodCost.rate != null && Number(periodCost.rate) >= 0;
  const hasHoldRate =
    periodCost.hold_rate != null && Number(periodCost.hold_rate) >= 0;

  const [additionalDays, setAdditionalDays] = useState("1");
  const [overrideRate, setOverrideRate] = useState("");
  const [useExistingRate, setUseExistingRate] = useState(
    !hasStoredExtRate && hasBaseRate
  );

  const [additionalHoldDays, setAdditionalHoldDays] = useState("0");
  const [overrideHoldRate, setOverrideHoldRate] = useState("");
  const [useExistingHoldRate, setUseExistingHoldRate] = useState(hasHoldRate);

  const [additionalFixedAmount, setAdditionalFixedAmount] = useState("0");
  const [newPeriodEndDate, setNewPeriodEndDate] = useState(
    periodCost.period_end_date || ""
  );
  const [newReturnTravelDate, setNewReturnTravelDate] = useState(
    periodCost.return_travel_date || ""
  );
  const [triggeredDayId, setTriggeredDayId] = useState(
    dayId != null ? String(dayId) : ""
  );
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [isSubmitting, onClose]);

  const parsedAddDays = Number(additionalDays || 0);
  const parsedAddHold = Number(additionalHoldDays || 0);
  const parsedAddFixed = Number(additionalFixedAmount || 0);

  const resolvedUnitRate =
    overrideRate !== ""
      ? Number(overrideRate)
      : hasStoredExtRate
        ? Number(periodCost.extension_unit_rate)
        : useExistingRate && hasBaseRate
          ? Number(periodCost.rate)
          : null;

  const resolvedHoldRate =
    overrideHoldRate !== ""
      ? Number(overrideHoldRate)
      : useExistingHoldRate && hasHoldRate
        ? Number(periodCost.hold_rate)
        : null;

  const previewAddedDaysAmount =
    parsedAddDays > 0 && resolvedUnitRate != null && Number.isFinite(resolvedUnitRate)
      ? parsedAddDays * resolvedUnitRate
      : 0;
  const previewAddedHoldAmount =
    parsedAddHold > 0 && resolvedHoldRate != null && Number.isFinite(resolvedHoldRate)
      ? parsedAddHold * resolvedHoldRate
      : 0;
  const previewDelta =
    Math.round(
      (previewAddedDaysAmount +
        previewAddedHoldAmount +
        (Number.isFinite(parsedAddFixed) && parsedAddFixed > 0
          ? parsedAddFixed
          : 0) +
        Number.EPSILON) *
        100
    ) / 100;

  const currentEstimated = Number(periodCost.estimated_amount || 0);
  const previewRevisedTotal =
    Math.round((currentEstimated + previewDelta + Number.EPSILON) * 100) / 100;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setError("");

    if (
      !(parsedAddDays > 0) &&
      !(parsedAddHold > 0) &&
      !(parsedAddFixed > 0)
    ) {
      setError(
        "Enter positive Additional Days, Additional Hold Days, or Additional Fixed Amount."
      );
      return;
    }

    if (parsedAddDays > 0 && resolvedUnitRate == null) {
      setError(
        "Provide an Extension Override Rate or enable 'Use existing rate'."
      );
      return;
    }

    if (parsedAddHold > 0 && resolvedHoldRate == null) {
      setError(
        "Provide an Override Hold Rate or enable 'Use existing hold rate'."
      );
      return;
    }

    if (
      newPeriodEndDate &&
      newReturnTravelDate &&
      newReturnTravelDate < newPeriodEndDate
    ) {
      setError(
        "New return travel date cannot be earlier than period end date."
      );
      return;
    }

    const payload = {
      additional_days: Number(parsedAddDays || 0).toFixed(2),
      additional_hold_days: Number(parsedAddHold || 0).toFixed(2),
      additional_fixed_amount: Number(parsedAddFixed || 0).toFixed(2),
      use_existing_rate: Boolean(useExistingRate),
      use_existing_hold_rate: Boolean(useExistingHoldRate),
      new_period_end_date: newPeriodEndDate || null,
      new_return_travel_date: newReturnTravelDate || null,
      triggered_by_shooting_day_id: triggeredDayId
        ? Number(triggeredDayId)
        : null,
      reason: reason.trim(),
    };

    if (overrideRate !== "") {
      payload.override_rate = Number(overrideRate).toFixed(2);
    }
    if (overrideHoldRate !== "") {
      payload.override_hold_rate = Number(overrideHoldRate).toFixed(2);
    }

    try {
      await extendMutation.mutateAsync({
        periodCostId: periodCost.id,
        payload,
      });
      onNotify?.({
        type: "success",
        title: "Production estimate extended",
        message: `Extended "${periodCost.item_name}" by ${formatScheduleInr(previewDelta)} while preserving original baseline.`,
      });
      onClose();
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Unable to apply extension to this item.")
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
        className="flex max-h-[90vh] w-full max-w-xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <CalendarPlus size={18} />
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                Extend Production Estimate
              </h2>
              <p className="text-xs text-muted-foreground">
                {periodCost.item_name} • {periodCost.department_name}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close extension dialog"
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

            {/* Baseline Guarantee Banner */}
            <div className="grid grid-cols-3 gap-3 rounded-xl border border-slate-200/90 bg-slate-50/80 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-900/40">
              <div>
                <span className="text-muted-foreground">Original Estimate</span>
                <p className="mt-0.5 text-sm font-bold tabular-nums text-foreground">
                  {formatScheduleInr(periodCost.original_estimated_amount)}
                </p>
              </div>
              <div>
                <span className="text-muted-foreground">Current Revised</span>
                <p className="mt-0.5 text-sm font-bold tabular-nums text-foreground">
                  {formatScheduleInr(periodCost.estimated_amount)}
                </p>
              </div>
              <div>
                <span className="text-blue-700 dark:text-blue-300">
                  After Extension
                </span>
                <p className="mt-0.5 text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(previewRevisedTotal)}
                </p>
              </div>
            </div>

            {/* Additional Rental / Shooting Days */}
            <div className="space-y-3 rounded-xl border border-border p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Additional Chargeable Days
              </h3>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Additional Days
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    min="0"
                    disabled={isSubmitting}
                    value={additionalDays}
                    onChange={(e) => setAdditionalDays(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Override Rate (₹, Optional)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    disabled={isSubmitting}
                    value={overrideRate}
                    onChange={(e) => setOverrideRate(e.target.value)}
                    placeholder={
                      hasStoredExtRate
                        ? `Stored ext rate: ₹${periodCost.extension_unit_rate}`
                        : hasBaseRate
                          ? `Base rate: ₹${periodCost.rate}`
                          : "Enter negotiated rate"
                    }
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                  />
                </div>
              </div>

              {!hasStoredExtRate && hasBaseRate && overrideRate === "" && (
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-foreground">
                  <input
                    type="checkbox"
                    checked={useExistingRate}
                    onChange={(e) => setUseExistingRate(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  <span>
                    Use existing item rate (
                    {formatScheduleInr(periodCost.rate)}) for extension days
                  </span>
                </label>
              )}
            </div>

            {/* Hold Days + Fixed Delta */}
            <div className="grid grid-cols-1 gap-3 rounded-xl border border-border p-4 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-foreground">
                  Additional Hold Days
                </label>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  disabled={isSubmitting}
                  value={additionalHoldDays}
                  onChange={(e) => setAdditionalHoldDays(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-foreground">
                  Override Hold Rate (₹)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  disabled={isSubmitting}
                  value={overrideHoldRate}
                  onChange={(e) => setOverrideHoldRate(e.target.value)}
                  placeholder={
                    hasHoldRate ? `Current: ₹${periodCost.hold_rate}` : "Hold rate"
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-foreground">
                  Additional Fixed Fee (₹)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  disabled={isSubmitting}
                  value={additionalFixedAmount}
                  onChange={(e) => setAdditionalFixedAmount(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>

              {hasHoldRate && overrideHoldRate === "" && (
                <label className="col-span-full inline-flex cursor-pointer items-center gap-2 text-xs text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={useExistingHoldRate}
                    onChange={(e) => setUseExistingHoldRate(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  <span>
                    Use existing hold rate ({formatScheduleInr(periodCost.hold_rate)})
                  </span>
                </label>
              )}
            </div>

            {/* Optional Updated Dates & Reason */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  New Period End Date (Optional)
                </label>
                <input
                  type="date"
                  disabled={isSubmitting}
                  value={newPeriodEndDate}
                  onChange={(e) => setNewPeriodEndDate(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  New Return Travel Date (Optional)
                </label>
                <input
                  type="date"
                  disabled={isSubmitting}
                  value={newReturnTravelDate}
                  onChange={(e) => setNewReturnTravelDate(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-muted-foreground">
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
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Extension Reason (Optional)
                </label>
                <input
                  type="text"
                  maxLength={255}
                  disabled={isSubmitting}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g., Weather delay extension"
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-xs text-foreground outline-none focus:border-blue-600"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 border-t border-border px-6 py-4">
            <span className="text-xs font-semibold text-blue-700 dark:text-blue-300">
              Extension Delta: +{formatScheduleInr(previewDelta)}
            </span>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                disabled={isSubmitting}
                onClick={onClose}
                className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:opacity-50"
              >
                {isSubmitting && <Loader2 size={15} className="animate-spin" />}
                <span>Apply Extension</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function ExtendPeriodCostModal({ isOpen, ...props }) {
  if (!isOpen || !props.periodCost) return null;
  return (
    <ExtendPeriodCostModalInner
      key={`extend-pc-${props.periodCost.id}`}
      {...props}
    />
  );
}
