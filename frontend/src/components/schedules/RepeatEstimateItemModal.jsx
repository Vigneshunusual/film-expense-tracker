import { useEffect, useId, useMemo, useState } from "react";
import { CalendarDays, Copy, Loader2, Plus, Trash2, X } from "lucide-react";

import {
  useAvailableScheduleDepartments,
  useBulkRepeatEstimateItem,
  useScheduleLibrary,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  BASE_MODE_OPTIONS,
  buildBattaComponentsPayload,
  CALCULATION_MODE_OPTIONS,
  COMPONENT_TYPE_OPTIONS,
  computeEstimateItemPreview,
  detectSubcategoryLayout,
  formatScheduleDate,
  formatScheduleInr,
  getCalculationModeLabel,
} from "../../utils/scheduleUtils";

function isValidNonNegative(value) {
  if (value === "" || value === null || value === undefined) return false;
  const num = Number(value);
  return Number.isFinite(num) && num >= 0;
}

function RepeatEstimateItemModalInner({
  productionId,
  scheduleId,
  dayId,
  scheduleDays = [],
  sourceItem = null,
  sourceDepartmentName = "",
  sourceSubcategoryName = "",
  defaultDeptSummary = null,
  defaultSubcategory = null,
  onNotify,
  onClose,
}) {
  const isWorkflowB = Boolean(sourceItem);
  const titleId = useId();

  const bulkRepeatMutation = useBulkRepeatEstimateItem(
    productionId,
    scheduleId,
    dayId
  );
  const isSubmitting = bulkRepeatMutation.isPending;

  const { data: availableDepts = [], isLoading: deptsLoading } =
    useAvailableScheduleDepartments(productionId);
  const { data: library = [], isLoading: libraryLoading } =
    useScheduleLibrary();

  const activeDays = useMemo(
    () =>
      scheduleDays.filter((d) => {
        if (d.status === "CANCELLED") return false;
        if (isWorkflowB && Number(d.id) === Number(dayId)) return false;
        return true;
      }),
    [scheduleDays, isWorkflowB, dayId]
  );

  // Target selection state (shared by Workflow A and Workflow B)
  const [selectionMode, setSelectionMode] = useState("specific");
  const [selectedDayIds, setSelectedDayIds] = useState(() => {
    if (!isWorkflowB && dayId != null) {
      return [Number(dayId)];
    }
    return [];
  });
  const [startingDayId, setStartingDayId] = useState(() => {
    if (isWorkflowB) {
      return activeDays[0]?.id != null ? String(activeDays[0].id) : "";
    }
    return dayId != null ? String(dayId) : activeDays[0]?.id ? String(activeDays[0].id) : "";
  });
  const [repeatCount, setRepeatCount] = useState("3");
  const [includeAmounts, setIncludeAmounts] = useState(true);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  // Workflow A item creation state
  const [selectedDeptKey, setSelectedDeptKey] = useState(() => {
    if (defaultDeptSummary) {
      if (
        defaultDeptSummary.department_template_id != null &&
        !defaultDeptSummary.is_custom
      ) {
        return `DT:${defaultDeptSummary.department_template_id}`;
      }
      if (defaultDeptSummary.production_department_id != null) {
        return `PD:${defaultDeptSummary.production_department_id}`;
      }
    }
    return "";
  });

  const resolvedDeptKey = useMemo(() => {
    if (isWorkflowB) return "";
    if (selectedDeptKey) return selectedDeptKey;
    if (availableDepts.length === 0) return "";
    const matched =
      (defaultDeptSummary &&
        availableDepts.find(
          (d) =>
            (defaultDeptSummary.production_department_id != null &&
              Number(d.production_department_id) ===
                Number(defaultDeptSummary.production_department_id)) ||
            (defaultDeptSummary.department_template_id != null &&
              Number(d.department_template_id) ===
                Number(defaultDeptSummary.department_template_id))
        )) ||
      availableDepts[0];
    return matched?.department_key || "";
  }, [availableDepts, defaultDeptSummary, isWorkflowB, selectedDeptKey]);

  const [subcatTemplateId, setSubcatTemplateId] = useState(
    defaultSubcategory?.subcategory_template_id != null
      ? String(defaultSubcategory.subcategory_template_id)
      : ""
  );
  const [customSubcatName, setCustomSubcatName] = useState(
    defaultSubcategory?.subcategory_template_id == null
      ? defaultSubcategory?.name || ""
      : ""
  );
  const isDefaultBatta = detectSubcategoryLayout(defaultSubcategory) === "BATTA";
  const [itemName, setItemName] = useState("");
  const [groupLabel, setGroupLabel] = useState("");
  const [calculationMode, setCalculationMode] = useState(
    isDefaultBatta ? "MULTI_COMPONENT" : "DAYS_RATE"
  );
  const [baseMode, setBaseMode] = useState(
    isDefaultBatta ? "CALL_SHEET_RATE" : "FIXED"
  );
  const [quantity, setQuantity] = useState("1");
  const [unit, setUnit] = useState(isDefaultBatta ? "call sheet" : "days");
  const [rate, setRate] = useState("0");
  const [fixedAmount, setFixedAmount] = useState("0");
  const [isExtensionCost, setIsExtensionCost] = useState(false);
  const [notes, setNotes] = useState("");
  const [components, setComponents] = useState(() =>
    isDefaultBatta
      ? buildBattaComponentsPayload({})
      : [{ component_type: "BATTA", label: "Crew Batta", amount: "0" }]
  );

  const selectedDept = useMemo(
    () =>
      availableDepts.find(
        (d) => String(d.department_key) === String(resolvedDeptKey)
      ),
    [availableDepts, resolvedDeptKey]
  );

  const availableSubcatTemplates = useMemo(() => {
    if (!selectedDept?.department_template_id) return [];
    const matched = library.find(
      (d) => Number(d.id) === Number(selectedDept.department_template_id)
    );
    return matched?.subcategories || [];
  }, [library, selectedDept]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [isSubmitting, onClose]);

  const toggleDayId = (targetId) => {
    const idNum = Number(targetId);
    setSelectedDayIds((prev) =>
      prev.includes(idNum)
        ? prev.filter((id) => id !== idNum)
        : [...prev, idNum]
    );
    setError("");
  };

  const targetCount = useMemo(() => {
    if (selectionMode === "specific") return selectedDayIds.length;
    const countNum = Number(repeatCount);
    if (!Number.isInteger(countNum) || countNum < 1) return 0;
    const startIdx = activeDays.findIndex(
      (d) => Number(d.id) === Number(startingDayId)
    );
    if (startIdx < 0) return 0;
    return Math.min(countNum, activeDays.length - startIdx);
  }, [selectionMode, selectedDayIds, repeatCount, activeDays, startingDayId]);

  const effectiveBaseMode =
    calculationMode === "MULTI_COMPONENT" ? baseMode : calculationMode;

  const perDayAmount = isWorkflowB
    ? includeAmounts
      ? Number(sourceItem.estimated_amount || 0)
      : 0
    : computeEstimateItemPreview({
        calculationMode,
        baseMode,
        quantity,
        rate,
        fixedAmount,
        components,
      }).estimatedAmount;

  const totalCreatedPreview =
    Math.round((perDayAmount * targetCount + Number.EPSILON) * 100) / 100;

  const handleModeChange = (nextMode) => {
    setCalculationMode(nextMode);
    setError("");
    const meta = CALCULATION_MODE_OPTIONS.find((m) => m.value === nextMode);
    if (nextMode !== "FIXED" && nextMode !== "MULTI_COMPONENT" && meta?.defaultUnit) {
      setUnit(meta.defaultUnit);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setError("");

    if (selectionMode === "specific" && selectedDayIds.length === 0) {
      setError("Select at least one target shooting day.");
      return;
    }

    if (selectionMode === "range") {
      const parsedCount = Number(repeatCount);
      if (!startingDayId) {
        setError("Choose a starting shooting day.");
        return;
      }
      if (!Number.isInteger(parsedCount) || parsedCount < 1 || parsedCount > 100) {
        setError("Repeat count must be a whole number between 1 and 100.");
        return;
      }
    }

    let payload;

    if (isWorkflowB) {
      // Workflow B: ONLY send source_estimate_item_id + target days + include_amounts + reason.
      // Never reconstruct source item's calculation data on frontend.
      payload = {
        source_estimate_item_id: Number(sourceItem.id),
        include_amounts: Boolean(includeAmounts),
        reason: reason.trim(),
      };
    } else {
      if (!selectedDept) {
        setError("Select a department.");
        return;
      }
      if (
        !subcatTemplateId &&
        !customSubcatName.trim() &&
        !defaultSubcategory?.custom_subcategory_id
      ) {
        setError("Select a subcategory or enter a custom subcategory name.");
        return;
      }
      if (!itemName.trim()) {
        setError("Item description / name is required.");
        return;
      }
      if (effectiveBaseMode === "FIXED") {
        if (!isValidNonNegative(fixedAmount)) {
          setError("Enter a valid non-negative fixed amount.");
          return;
        }
      } else {
        if (!unit.trim()) {
          setError("Unit is required for rate-based mode.");
          return;
        }
        if (!isValidNonNegative(quantity) || !isValidNonNegative(rate)) {
          setError("Quantity and rate must be valid non-negative numbers.");
          return;
        }
      }
      if (calculationMode === "MULTI_COMPONENT") {
        if (components.length === 0) {
          setError("Add at least one component.");
          return;
        }
        for (const comp of components) {
          if (!comp.label.trim() || !isValidNonNegative(comp.amount)) {
            setError("Every component needs a label and non-negative amount.");
            return;
          }
        }
      }

      payload = {
        source_subcategory_id: defaultSubcategory?.id
          ? Number(defaultSubcategory.id)
          : undefined,
        item_name: itemName.trim(),
        group_label: groupLabel.trim(),
        calculation_mode: calculationMode,
        base_mode: calculationMode === "MULTI_COMPONENT" ? baseMode : null,
        quantity:
          effectiveBaseMode === "FIXED" ? null : Number(quantity).toFixed(2),
        unit: effectiveBaseMode === "FIXED" ? "" : unit.trim(),
        rate: effectiveBaseMode === "FIXED" ? null : Number(rate).toFixed(2),
        fixed_amount:
          effectiveBaseMode === "FIXED"
            ? Number(fixedAmount).toFixed(2)
            : null,
        is_extension_cost: Boolean(isExtensionCost),
        notes: notes.trim(),
        reason: reason.trim(),
        components:
          calculationMode === "MULTI_COMPONENT"
            ? components.map((comp, idx) => ({
                component_type: comp.component_type,
                label: comp.label.trim(),
                amount: Number(comp.amount).toFixed(2),
                sort_order: (idx + 1) * 10,
              }))
            : [],
      };

      if (selectedDept.production_department_id != null) {
        payload.production_department_id = Number(
          selectedDept.production_department_id
        );
      } else if (selectedDept.department_template_id != null) {
        payload.department_template_id = Number(
          selectedDept.department_template_id
        );
      }

      if (subcatTemplateId) {
        payload.subcategory_template_id = Number(subcatTemplateId);
      } else if (
        defaultSubcategory?.custom_subcategory_id &&
        customSubcatName.trim() === defaultSubcategory.name
      ) {
        payload.custom_subcategory_id = Number(
          defaultSubcategory.custom_subcategory_id
        );
      } else {
        payload.custom_subcategory_name = customSubcatName.trim();
      }
    }

    if (selectionMode === "specific") {
      payload.shooting_day_ids = selectedDayIds;
    } else if (isWorkflowB) {
      const startIdx = activeDays.findIndex(
        (d) => Number(d.id) === Number(startingDayId)
      );
      const rangeTargetIds =
        startIdx >= 0
          ? activeDays
              .slice(startIdx, startIdx + Number(repeatCount))
              .map((d) => Number(d.id))
          : [];
      if (rangeTargetIds.length === 0) {
        setError("No valid target shooting days available for that range.");
        return;
      }
      payload.shooting_day_ids = rangeTargetIds;
    } else {
      payload.starting_day_id = Number(startingDayId);
      payload.repeat_count = Number(repeatCount);
    }

    try {
      const result = await bulkRepeatMutation.mutateAsync(payload);
      onNotify?.({
        type: "success",
        title: isWorkflowB
          ? "Item repeated to shooting days"
          : "Multi-day estimate items added",
        message: `Created ${result.created_count} independent daily estimate record(s) totaling ${formatScheduleInr(result.total_created_amount)}.`,
      });
      onClose();
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Unable to repeat estimate across days.")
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
        className="flex max-h-[92vh] w-full max-w-2xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              {isWorkflowB ? <Copy size={18} /> : <CalendarDays size={18} />}
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                {isWorkflowB
                  ? "Repeat Item to Other Shooting Days"
                  : "Add Estimate Item for Multiple Days"}
              </h2>
              <p className="text-xs text-muted-foreground">
                Creates independent daily estimate items (editable individually without altering other days)
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close repeat estimate dialog"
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

            {isWorkflowB ? (
              <div className="rounded-xl border border-blue-500/25 bg-blue-500/[0.05] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs font-medium text-muted-foreground">
                      {[sourceDepartmentName, sourceSubcategoryName]
                        .filter(Boolean)
                        .join(" › ")}
                    </p>
                    <p className="mt-0.5 text-sm font-semibold text-foreground">
                      {sourceItem.item_name}
                    </p>
                    <span className="mt-1 inline-block rounded bg-slate-500/12 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:text-slate-300">
                      {getCalculationModeLabel(sourceItem.calculation_mode)}
                    </span>
                  </div>
                  <div className="text-right">
                    <p className="text-xs text-muted-foreground">Source Amount</p>
                    <p className="text-base font-bold tabular-nums text-blue-700 dark:text-blue-300">
                      {formatScheduleInr(sourceItem.estimated_amount)}
                    </p>
                  </div>
                </div>

                <label className="mt-3 inline-flex cursor-pointer items-center gap-2 text-xs text-foreground">
                  <input
                    type="checkbox"
                    checked={includeAmounts}
                    onChange={(e) => setIncludeAmounts(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  <span>
                    Include existing rates, quantities & component amounts (uncheck to copy structure with ₹0 amounts)
                  </span>
                </label>
              </div>
            ) : (
              /* Workflow A: New Item Details */
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Department *
                    </label>
                    <select
                      disabled={isSubmitting || deptsLoading}
                      value={selectedDept?.department_key || resolvedDeptKey}
                      onChange={(e) => {
                        setSelectedDeptKey(e.target.value);
                        setSubcatTemplateId("");
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                    >
                      {availableDepts.map((d) => (
                        <option key={d.department_key} value={d.department_key}>
                          {d.name} {d.is_custom ? "(Custom)" : ""}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Subcategory *
                    </label>
                    <div className="mt-1 grid grid-cols-2 gap-2">
                      <select
                        disabled={isSubmitting || libraryLoading}
                        value={subcatTemplateId}
                        onChange={(e) => {
                          setSubcatTemplateId(e.target.value);
                          if (e.target.value) setCustomSubcatName("");
                        }}
                        className="h-9 w-full rounded-xl border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                      >
                        <option value="">Custom...</option>
                        {availableSubcatTemplates.map((sub) => (
                          <option key={sub.id} value={String(sub.id)}>
                            {sub.name}
                          </option>
                        ))}
                      </select>

                      <input
                        type="text"
                        disabled={isSubmitting || Boolean(subcatTemplateId)}
                        value={customSubcatName}
                        onChange={(e) => setCustomSubcatName(e.target.value)}
                        placeholder="Custom name..."
                        className="h-9 w-full rounded-xl border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600 disabled:opacity-50"
                      />
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Item Description / Name *
                    </label>
                    <input
                      type="text"
                      disabled={isSubmitting}
                      value={itemName}
                      onChange={(e) => setItemName(e.target.value)}
                      placeholder="e.g., Insta360 X6 Camera"
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Group Label (Optional)
                    </label>
                    <input
                      type="text"
                      disabled={isSubmitting}
                      value={groupLabel}
                      onChange={(e) => setGroupLabel(e.target.value)}
                      placeholder="e.g., Action Unit"
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Calculation Mode
                    </label>
                    <select
                      disabled={isSubmitting}
                      value={calculationMode}
                      onChange={(e) => handleModeChange(e.target.value)}
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                    >
                      {CALCULATION_MODE_OPTIONS.map((m) => (
                        <option key={m.value} value={m.value}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  {calculationMode === "MULTI_COMPONENT" && (
                    <div>
                      <label className="block text-xs font-medium text-foreground">
                        Base Calculation Mode
                      </label>
                      <select
                        disabled={isSubmitting}
                        value={baseMode}
                        onChange={(e) => setBaseMode(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                      >
                        {BASE_MODE_OPTIONS.map((m) => (
                          <option key={m.value} value={m.value}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                {effectiveBaseMode === "FIXED" ? (
                  <div>
                    <label className="block text-xs font-medium text-foreground">
                      Per-Day Fixed Amount (₹) *
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      disabled={isSubmitting}
                      value={fixedAmount}
                      onChange={(e) => setFixedAmount(e.target.value)}
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                    />
                  </div>
                ) : (
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-foreground">
                        Per-Day Qty *
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={quantity}
                        onChange={(e) => setQuantity(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-foreground">
                        Unit *
                      </label>
                      <input
                        type="text"
                        disabled={isSubmitting}
                        value={unit}
                        onChange={(e) => setUnit(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-foreground">
                        Rate (₹) *
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={rate}
                        onChange={(e) => setRate(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>
                  </div>
                )}

                {calculationMode === "MULTI_COMPONENT" && (
                  <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-foreground">
                        Per-Day Components
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setComponents((prev) => [
                            ...prev,
                            { component_type: "OTHER", label: "", amount: "0" },
                          ])
                        }
                        className="inline-flex h-7 items-center gap-1 rounded-lg border border-border bg-background px-2 text-xs font-medium hover:bg-accent"
                      >
                        <Plus size={12} /> Add
                      </button>
                    </div>
                    {components.map((c, idx) => (
                      <div key={idx} className="grid grid-cols-12 items-center gap-2">
                        <select
                          value={c.component_type}
                          onChange={(e) =>
                            setComponents((prev) =>
                              prev.map((row, i) =>
                                i === idx
                                  ? { ...row, component_type: e.target.value }
                                  : row
                              )
                            )
                          }
                          className="col-span-4 h-8 rounded-lg border border-input bg-background px-2 text-xs"
                        >
                          {COMPONENT_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                        <input
                          type="text"
                          value={c.label}
                          onChange={(e) =>
                            setComponents((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, label: e.target.value } : row
                              )
                            )
                          }
                          placeholder="Label"
                          className="col-span-4 h-8 rounded-lg border border-input bg-background px-2 text-xs"
                        />
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          value={c.amount}
                          onChange={(e) =>
                            setComponents((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, amount: e.target.value } : row
                              )
                            )
                          }
                          className="col-span-3 h-8 rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums"
                        />
                        <button
                          type="button"
                          disabled={components.length <= 1}
                          onClick={() =>
                            setComponents((prev) =>
                              prev.filter((_, i) => i !== idx)
                            )
                          }
                          className="col-span-1 flex h-8 items-center justify-center text-muted-foreground hover:text-destructive disabled:opacity-35"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-foreground">
                  <input
                    type="checkbox"
                    checked={isExtensionCost}
                    onChange={(e) => setIsExtensionCost(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  <span>Mark created items as extension costs (original baseline = ₹0)</span>
                </label>
              </div>
            )}

            {/* Target Shooting Days Selector */}
            <div className="rounded-xl border border-border bg-muted/20 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-foreground">
                  Target Shooting Days ({activeDays.length} available)
                </span>
                <div className="inline-flex rounded-lg border border-border bg-background p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setSelectionMode("specific")}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      selectionMode === "specific"
                        ? "bg-blue-600 text-white"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    Select Days
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelectionMode("range")}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      selectionMode === "range"
                        ? "bg-blue-600 text-white"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    Starting Day + Count
                  </button>
                </div>
              </div>

              {activeDays.length === 0 ? (
                <p className="mt-3 text-xs text-muted-foreground">
                  No other active shooting days available in this schedule.
                </p>
              ) : selectionMode === "specific" ? (
                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {activeDays.map((d) => {
                    const checked = selectedDayIds.includes(Number(d.id));
                    return (
                      <button
                        key={d.id}
                        type="button"
                        onClick={() => toggleDayId(d.id)}
                        className={`flex items-center justify-between rounded-xl border px-3 py-2 text-left text-xs transition-colors ${
                          checked
                            ? "border-blue-600 bg-blue-500/10 text-foreground"
                            : "border-border bg-background text-muted-foreground hover:bg-accent"
                        }`}
                      >
                        <div>
                          <span className="font-semibold text-foreground">
                            Day {d.day_number}
                          </span>
                          <p className="text-[11px] text-muted-foreground">
                            {formatScheduleDate(d.shoot_date, "Unscheduled")}
                          </p>
                        </div>
                        <span
                          className={`h-4 w-4 rounded border text-center text-[10px] leading-4 ${
                            checked
                              ? "border-blue-600 bg-blue-600 text-white"
                              : "border-input bg-background"
                          }`}
                        >
                          {checked ? "✓" : ""}
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground">
                      Starting From
                    </label>
                    <select
                      value={startingDayId}
                      onChange={(e) => setStartingDayId(e.target.value)}
                      className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                    >
                      {activeDays.map((d) => (
                        <option key={d.id} value={String(d.id)}>
                          Day {d.day_number} (
                          {formatScheduleDate(d.shoot_date, "Unscheduled")})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground">
                      Number of Days (1–100)
                    </label>
                    <input
                      type="number"
                      min="1"
                      max="100"
                      value={repeatCount}
                      onChange={(e) => setRepeatCount(e.target.value)}
                      className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                    />
                  </div>
                </div>
              )}
            </div>

            {!isWorkflowB && (
              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Notes (Optional)
                </label>
                <input
                  type="text"
                  disabled={isSubmitting}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-muted-foreground">
                Revision Reason (Optional)
              </label>
              <input
                type="text"
                maxLength={255}
                disabled={isSubmitting}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g., Added camera hire across shoot days"
                className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-500/25 bg-blue-500/[0.06] px-4 py-3">
              <div className="text-xs text-muted-foreground">
                Per Day:{" "}
                <strong className="tabular-nums text-foreground">
                  {formatScheduleInr(perDayAmount)}
                </strong>{" "}
                × {targetCount} day{targetCount === 1 ? "" : "s"}
              </div>
              <div className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                Total Created: {formatScheduleInr(totalCreatedPreview)}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-border px-6 py-4">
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
              disabled={isSubmitting || activeDays.length === 0}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:opacity-50"
            >
              {isSubmitting && <Loader2 size={15} className="animate-spin" />}
              <span>
                {isWorkflowB
                  ? `Repeat to ${targetCount} Day${targetCount === 1 ? "" : "s"}`
                  : `Create on ${targetCount} Day${targetCount === 1 ? "" : "s"}`}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function RepeatEstimateItemModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  const key = props.sourceItem
    ? `repeat-src-${props.sourceItem.id}`
    : `repeat-new-${props.defaultDeptSummary?.id || "default"}-${props.defaultSubcategory?.id || "none"}`;
  return <RepeatEstimateItemModalInner key={key} {...props} />;
}
