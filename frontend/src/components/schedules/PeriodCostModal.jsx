import { useEffect, useId, useMemo, useState } from "react";
import { Calendar, Layers, Loader2, Plus, RefreshCw, Trash2, X } from "lucide-react";

import {
  useAvailableScheduleDepartments,
  useCreatePeriodCost,
  useScheduleLibrary,
  useUpdatePeriodCost,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  BASE_MODE_OPTIONS,
  CALCULATION_MODE_OPTIONS,
  CHARGEABLE_DAY_RULE_OPTIONS,
  COMPONENT_TYPE_OPTIONS,
  PERIOD_TYPE_OPTIONS,
  computePeriodCostPreview,
  formatScheduleInr,
} from "../../utils/scheduleUtils";

function toFixedOrNull(value) {
  if (value === "" || value === null || value === undefined) {
    return null;
  }
  const num = Number(value);
  if (!Number.isFinite(num)) return null;
  return num.toFixed(2);
}

function isValidNonNegative(value) {
  if (value === "" || value === null || value === undefined) {
    return false;
  }
  const num = Number(value);
  return Number.isFinite(num) && num >= 0;
}

function PeriodCostModalInner({
  productionId,
  scheduleId,
  dayId = null,
  scheduleDays = [],
  periodCost = null,
  defaultDeptSummary = null,
  onNotify,
  onClose,
}) {
  const isEdit = Boolean(periodCost);
  const titleId = useId();

  const {
    data: availableDepts = [],
    isLoading: deptsLoading,
  } = useAvailableScheduleDepartments(productionId);

  const {
    data: library = [],
    isLoading: libraryLoading,
  } = useScheduleLibrary();

  const createMutation = useCreatePeriodCost(
    productionId,
    scheduleId,
    dayId
  );
  const updateMutation = useUpdatePeriodCost(
    productionId,
    scheduleId,
    dayId
  );

  const isSubmitting =
    createMutation.isPending || updateMutation.isPending;

  const initialDeptKey = useMemo(() => {
    if (periodCost) {
      if (periodCost.department_template_id != null && !periodCost.is_custom_department) {
        return `DT:${periodCost.department_template_id}`;
      }
      if (periodCost.production_department_id != null) {
        return `PD:${periodCost.production_department_id}`;
      }
    }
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
  }, [periodCost, defaultDeptSummary]);

  const [selectedDeptKey, setSelectedDeptKey] = useState(initialDeptKey);

  const resolvedDeptKey = useMemo(() => {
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
  }, [availableDepts, defaultDeptSummary, selectedDeptKey]);

  const [subcatTemplateId, setSubcatTemplateId] = useState(
    periodCost?.subcategory_template_id != null
      ? String(periodCost.subcategory_template_id)
      : ""
  );
  const [customSubcatName, setCustomSubcatName] = useState(
    periodCost?.subcategory_template_id == null
      ? periodCost?.custom_subcategory_name ||
          periodCost?.subcategory_name ||
          ""
      : ""
  );

  const [itemName, setItemName] = useState(periodCost?.item_name || "");
  const [groupLabel, setGroupLabel] = useState(periodCost?.group_label || "");
  const [periodType, setPeriodType] = useState(
    periodCost?.period_type || "ONE_TIME_LICENCE"
  );

  const [chargeableDayRule, setChargeableDayRule] = useState(
    periodCost?.chargeable_day_rule || "MANUAL"
  );
  const [isManualQuantityOverride, setIsManualQuantityOverride] = useState(
    Boolean(periodCost?.is_manual_quantity_override)
  );
  const [recalculateOnSave, setRecalculateOnSave] = useState(false);

  const [outwardTravelDate, setOutwardTravelDate] = useState(
    periodCost?.outward_travel_date || ""
  );
  const [periodStartDate, setPeriodStartDate] = useState(
    periodCost?.period_start_date || ""
  );
  const [periodEndDate, setPeriodEndDate] = useState(
    periodCost?.period_end_date || ""
  );
  const [returnTravelDate, setReturnTravelDate] = useState(
    periodCost?.return_travel_date || ""
  );

  const [outwardTravelDays, setOutwardTravelDays] = useState(
    periodCost?.outward_travel_days != null
      ? String(periodCost.outward_travel_days)
      : "0.50"
  );
  const [engagementDays, setEngagementDays] = useState(
    periodCost?.engagement_days != null
      ? String(periodCost.engagement_days)
      : ""
  );
  const [returnTravelDays, setReturnTravelDays] = useState(
    periodCost?.return_travel_days != null
      ? String(periodCost.return_travel_days)
      : "0.50"
  );

  const [calculationMode, setCalculationMode] = useState(
    periodCost?.calculation_mode || "FIXED"
  );
  const [baseMode, setBaseMode] = useState(
    periodCost?.base_mode || "DAYS_RATE"
  );
  const [quantity, setQuantity] = useState(
    periodCost?.quantity != null ? String(periodCost.quantity) : "1"
  );
  const [unit, setUnit] = useState(periodCost?.unit || "");
  const [rate, setRate] = useState(
    periodCost?.rate != null ? String(periodCost.rate) : "0"
  );
  const [fixedAmount, setFixedAmount] = useState(
    periodCost?.fixed_amount != null ? String(periodCost.fixed_amount) : "0"
  );

  const [holdDays, setHoldDays] = useState(
    periodCost?.hold_days != null ? String(periodCost.hold_days) : ""
  );
  const [holdRate, setHoldRate] = useState(
    periodCost?.hold_rate != null ? String(periodCost.hold_rate) : ""
  );
  const [extensionUnitRate, setExtensionUnitRate] = useState(
    periodCost?.extension_unit_rate != null
      ? String(periodCost.extension_unit_rate)
      : ""
  );
  const [isExtensionCost, setIsExtensionCost] = useState(
    Boolean(periodCost?.is_extension_cost)
  );
  const [triggeredDayId, setTriggeredDayId] = useState(
    periodCost?.triggered_by_shooting_day_id != null
      ? String(periodCost.triggered_by_shooting_day_id)
      : ""
  );
  const [notes, setNotes] = useState(periodCost?.notes || "");
  const [reason, setReason] = useState("");

  const [components, setComponents] = useState(() =>
    Array.isArray(periodCost?.components) && periodCost.components.length > 0
      ? periodCost.components.map((comp) => ({
          component_type: comp.component_type || "OTHER",
          label: comp.label || "",
          amount: comp.amount != null ? String(comp.amount) : "0",
        }))
      : [{ component_type: "BATTA", label: "Crew Batta", amount: "0" }]
  );

  const [error, setError] = useState("");

  const selectedDept = useMemo(
    () =>
      availableDepts.find(
        (d) =>
          String(d.department_key) === String(resolvedDeptKey) ||
          (periodCost &&
            Number(d.production_department_id) ===
              Number(periodCost.production_department_id))
      ),
    [availableDepts, resolvedDeptKey, periodCost]
  );

  const availableSubcatTemplates = useMemo(() => {
    const templateId =
      selectedDept?.department_template_id ??
      periodCost?.department_template_id;
    if (!templateId) return [];
    const matched = library.find(
      (dept) => Number(dept.id) === Number(templateId)
    );
    return matched?.subcategories || [];
  }, [library, selectedDept, periodCost]);

  const effectiveBaseMode =
    calculationMode === "MULTI_COMPONENT" ? baseMode : calculationMode;
  const isRateMode = effectiveBaseMode !== "FIXED";

  const preview = computePeriodCostPreview({
    calculationMode,
    baseMode,
    chargeableDayRule,
    isManualQuantityOverride: isEdit
      ? isManualQuantityOverride && !recalculateOnSave
      : isManualQuantityOverride,
    periodStartDate,
    periodEndDate,
    engagementDays,
    outwardTravelDays,
    returnTravelDays,
    quantity,
    rate,
    fixedAmount,
    holdDays,
    holdRate,
    extensionAmount: periodCost?.extension_amount || 0,
    components,
  });

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [isSubmitting, onClose]);

  const handleRuleChange = (nextRule) => {
    setChargeableDayRule(nextRule);
    setError("");
    const meta = CHARGEABLE_DAY_RULE_OPTIONS.find(
      (r) => r.value === nextRule
    );
    if (meta?.defaultOutward != null) {
      setOutwardTravelDays(meta.defaultOutward);
    }
    if (meta?.defaultReturn != null) {
      setReturnTravelDays(meta.defaultReturn);
    }
    if (nextRule === "MANUAL") {
      setRecalculateOnSave(false);
    } else if (isEdit && !isManualQuantityOverride) {
      setRecalculateOnSave(true);
    }
  };

  const handleModeChange = (nextMode) => {
    setCalculationMode(nextMode);
    setError("");
    const modeMeta = CALCULATION_MODE_OPTIONS.find(
      (m) => m.value === nextMode
    );
    if (nextMode !== "FIXED" && nextMode !== "MULTI_COMPONENT" && modeMeta?.defaultUnit) {
      setUnit(modeMeta.defaultUnit);
    }
    if (
      nextMode === "DATE_RANGE_RENTAL" ||
      periodType === "DATE_RANGE_RENTAL" ||
      periodType === "ENGAGEMENT_PERIOD"
    ) {
      if (!unit && nextMode !== "FIXED") setUnit("days");
    }
  };

  const handlePeriodTypeChange = (nextType) => {
    setPeriodType(nextType);
    setError("");
    if (
      (nextType === "DATE_RANGE_RENTAL" ||
        nextType === "ENGAGEMENT_PERIOD") &&
      calculationMode === "FIXED"
    ) {
      setCalculationMode("DAYS_RATE");
      setUnit("days");
    }
  };

  const addComponent = () => {
    setComponents((prev) => [
      ...prev,
      { component_type: "OTHER", label: "", amount: "0" },
    ]);
  };

  const updateComponent = (idx, field, value) => {
    setComponents((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
    setError("");
  };

  const removeComponent = (idx) => {
    setComponents((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setError("");

    if (!itemName.trim()) {
      setError("Item description / name is required.");
      return;
    }

    if (!selectedDept && !isEdit) {
      setError("Please select a department.");
      return;
    }

    if (
      !subcatTemplateId &&
      !customSubcatName.trim() &&
      !(isEdit && periodCost?.custom_subcategory_id)
    ) {
      setError("Select a subcategory or enter a custom subcategory name.");
      return;
    }

    if (
      periodStartDate &&
      periodEndDate &&
      periodEndDate < periodStartDate
    ) {
      setError("Engagement end date cannot be earlier than start date.");
      return;
    }
    if (
      outwardTravelDate &&
      periodStartDate &&
      outwardTravelDate > periodStartDate
    ) {
      setError("Outward travel date cannot be after engagement start date.");
      return;
    }
    if (
      periodEndDate &&
      returnTravelDate &&
      returnTravelDate < periodEndDate
    ) {
      setError("Return travel date cannot be earlier than engagement end date.");
      return;
    }
    if (
      outwardTravelDate &&
      returnTravelDate &&
      returnTravelDate < outwardTravelDate
    ) {
      setError("Return travel date cannot be earlier than outward travel date.");
      return;
    }

    if (effectiveBaseMode === "FIXED") {
      if (!isValidNonNegative(fixedAmount)) {
        setError("Enter a valid non-negative fixed amount.");
        return;
      }
    } else {
      if (!unit.trim()) {
        setError("Unit is required for rate-based calculations.");
        return;
      }
      const needsManualQty =
        chargeableDayRule === "MANUAL" || isManualQuantityOverride;
      if (needsManualQty && !isValidNonNegative(quantity)) {
        setError("Enter a valid non-negative quantity / chargeable days.");
        return;
      }
      if (!needsManualQty && !engagementDays && !(periodStartDate && periodEndDate)) {
        setError(
          "Provide Engagement Days or both Engagement Start and End dates for travel-rule calculation."
        );
        return;
      }
      if (!isValidNonNegative(rate)) {
        setError("Enter a valid non-negative rate.");
        return;
      }
    }

    if (calculationMode === "MULTI_COMPONENT") {
      if (components.length === 0) {
        setError("Add at least one component for multi-component mode.");
        return;
      }
      for (const comp of components) {
        if (!comp.label.trim()) {
          setError("Each component needs a descriptive label.");
          return;
        }
        if (!isValidNonNegative(comp.amount)) {
          setError(`Enter a valid amount for component "${comp.label}".`);
          return;
        }
      }
    }

    if (
      (holdDays !== "" && !isValidNonNegative(holdDays)) ||
      (holdRate !== "" && !isValidNonNegative(holdRate))
    ) {
      setError("Hold days and hold rate must be non-negative numbers.");
      return;
    }
    if (
      holdDays !== "" &&
      Number(holdDays) > 0 &&
      (holdRate === "" || holdRate === null)
    ) {
      setError("Provide Hold Day Rate when Hold Days is greater than 0.");
      return;
    }

    const payload = {
      item_name: itemName.trim(),
      group_label: groupLabel.trim(),
      period_type: periodType,
      chargeable_day_rule: isRateMode ? chargeableDayRule : "MANUAL",
      is_manual_quantity_override: isRateMode
        ? Boolean(isManualQuantityOverride)
        : false,
      outward_travel_date: outwardTravelDate || null,
      period_start_date: periodStartDate || null,
      period_end_date: periodEndDate || null,
      return_travel_date: returnTravelDate || null,
      calculation_mode: calculationMode,
      base_mode: calculationMode === "MULTI_COMPONENT" ? baseMode : null,
      hold_days: toFixedOrNull(holdDays),
      hold_rate: toFixedOrNull(holdRate),
      extension_unit_rate: toFixedOrNull(extensionUnitRate),
      triggered_by_shooting_day_id: triggeredDayId
        ? Number(triggeredDayId)
        : null,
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

    if (!isEdit) {
      payload.is_extension_cost = Boolean(isExtensionCost);
    }

    if (selectedDept) {
      if (selectedDept.production_department_id != null) {
        payload.production_department_id = Number(
          selectedDept.production_department_id
        );
      } else if (selectedDept.department_template_id != null) {
        payload.department_template_id = Number(
          selectedDept.department_template_id
        );
      }
    }

    if (subcatTemplateId) {
      payload.subcategory_template_id = Number(subcatTemplateId);
      payload.custom_subcategory_id = null;
      payload.custom_subcategory_name = "";
    } else if (customSubcatName.trim()) {
      payload.subcategory_template_id = null;
      if (
        isEdit &&
        periodCost?.custom_subcategory_id &&
        customSubcatName.trim() ===
          (periodCost.custom_subcategory_name || periodCost.subcategory_name)
      ) {
        payload.custom_subcategory_id = Number(
          periodCost.custom_subcategory_id
        );
      } else {
        payload.custom_subcategory_name = customSubcatName.trim();
      }
    }

    if (isRateMode) {
      payload.unit = unit.trim();
      payload.rate = Number(rate).toFixed(2);
      payload.fixed_amount = null;
      payload.outward_travel_days =
        chargeableDayRule !== "MANUAL" ? toFixedOrNull(outwardTravelDays) : null;
      payload.return_travel_days =
        chargeableDayRule !== "MANUAL" ? toFixedOrNull(returnTravelDays) : null;
      payload.engagement_days =
        chargeableDayRule !== "MANUAL" ? toFixedOrNull(engagementDays) : null;

      if (isEdit) {
        if (recalculateOnSave && chargeableDayRule !== "MANUAL") {
          payload.recalculate_quantity = true;
        } else {
          payload.quantity = Number(
            isManualQuantityOverride || chargeableDayRule === "MANUAL"
              ? quantity
              : preview.resolvedQuantity
          ).toFixed(2);
        }
      } else if (
        chargeableDayRule === "MANUAL" ||
        isManualQuantityOverride
      ) {
        payload.quantity = Number(quantity).toFixed(2);
      }
    } else {
      payload.fixed_amount = Number(fixedAmount).toFixed(2);
      payload.quantity = null;
      payload.unit = "";
      payload.rate = null;
    }

    try {
      if (isEdit) {
        await updateMutation.mutateAsync({
          periodCostId: periodCost.id,
          payload,
        });
        onNotify?.({
          type: "success",
          title: "Production estimate updated",
          message: `Updated "${payload.item_name}".`,
        });
      } else {
        await createMutation.mutateAsync(payload);
        onNotify?.({
          type: "success",
          title: "Production estimate added",
          message: `Added "${payload.item_name}" to Schedule estimates.`,
        });
      }
      onClose();
    } catch (err) {
      setError(
        extractApiErrorMessage(err, "Unable to save production estimate.")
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
        className="flex max-h-[92vh] w-full max-w-3xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Layers size={18} />
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                {isEdit
                  ? "Edit Production Period / One-Time Estimate"
                  : "Add Production Period / One-Time Estimate"}
              </h2>
              <p className="text-xs text-muted-foreground">
                Schedule-level subscriptions, licences, pickup-to-return rentals, or artist engagements
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close production estimate dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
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

            {/* Edit original vs revised badge */}
            {isEdit && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200/90 bg-slate-50/70 px-4 py-2.5 text-xs dark:border-slate-800 dark:bg-slate-900/40">
                <div className="flex items-center gap-4">
                  <span>
                    Original Estimate:{" "}
                    <strong className="tabular-nums text-foreground">
                      {formatScheduleInr(periodCost.original_estimated_amount)}
                    </strong>
                  </span>
                  {Number(periodCost.extension_amount || 0) > 0 && (
                    <span className="text-cyan-700 dark:text-cyan-300">
                      Extensions Applied:{" "}
                      <strong className="tabular-nums">
                        +{formatScheduleInr(periodCost.extension_amount)}
                      </strong>
                    </span>
                  )}
                </div>
                <span className="text-muted-foreground">
                  Original estimate baseline stays preserved on revisions
                </span>
              </div>
            )}

            {/* Department & Subcategory */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="pc-dept-select"
                  className="block text-sm font-medium text-foreground"
                >
                  Department *
                </label>
                <select
                  id="pc-dept-select"
                  disabled={isSubmitting || deptsLoading}
                  value={selectedDept?.department_key || resolvedDeptKey}
                  onChange={(e) => {
                    setSelectedDeptKey(e.target.value);
                    setSubcatTemplateId("");
                    setError("");
                  }}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                >
                  {availableDepts.length === 0 ? (
                    <option value="">
                      {deptsLoading ? "Loading departments..." : "No departments available"}
                    </option>
                  ) : (
                    availableDepts.map((dept) => (
                      <option key={dept.department_key} value={dept.department_key}>
                        {dept.name} {dept.is_custom ? "(Custom)" : ""}
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div>
                <label
                  htmlFor="pc-subcat-select"
                  className="block text-sm font-medium text-foreground"
                >
                  Subcategory (Built-in or Custom) *
                </label>
                <div className="mt-1.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <select
                    id="pc-subcat-select"
                    disabled={isSubmitting || libraryLoading}
                    value={subcatTemplateId}
                    onChange={(e) => {
                      setSubcatTemplateId(e.target.value);
                      if (e.target.value) setCustomSubcatName("");
                      setError("");
                    }}
                    className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">Custom subcategory...</option>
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
                    onChange={(e) => {
                      setCustomSubcatName(e.target.value);
                      setError("");
                    }}
                    placeholder="Or type custom name..."
                    aria-label="Custom subcategory name"
                    className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
                  />
                </div>
              </div>
            </div>

            {/* Item Name & Period Type */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="pc-item-name"
                  className="block text-sm font-medium text-foreground"
                >
                  Item Description / Cost Title *
                </label>
                <input
                  id="pc-item-name"
                  type="text"
                  maxLength={200}
                  disabled={isSubmitting}
                  value={itemName}
                  onChange={(e) => {
                    setItemName(e.target.value);
                    setError("");
                  }}
                  placeholder="e.g., Adobe Premiere Pro, DaVinci Resolve Studio, Puducherry Camera Package"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="pc-period-type"
                  className="block text-sm font-medium text-foreground"
                >
                  Period / Agreement Type
                </label>
                <select
                  id="pc-period-type"
                  disabled={isSubmitting}
                  value={periodType}
                  onChange={(e) => handlePeriodTypeChange(e.target.value)}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                >
                  {PERIOD_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Optional Rental / Engagement Calendar Dates */}
            <div className="rounded-xl border border-border bg-muted/20 p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
                  <Calendar size={14} className="text-blue-600 dark:text-blue-400" />
                  <span>Period & Travel Dates (Optional — leave blank for one-time items)</span>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4">
                <div>
                  <label className="block text-xs font-medium text-muted-foreground">
                    Outward Travel Date
                  </label>
                  <input
                    type="date"
                    disabled={isSubmitting}
                    value={outwardTravelDate}
                    onChange={(e) => setOutwardTravelDate(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-muted-foreground">
                    Period / Rental Start
                  </label>
                  <input
                    type="date"
                    disabled={isSubmitting}
                    value={periodStartDate}
                    onChange={(e) => setPeriodStartDate(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-muted-foreground">
                    Period / Rental End
                  </label>
                  <input
                    type="date"
                    disabled={isSubmitting}
                    value={periodEndDate}
                    onChange={(e) => setPeriodEndDate(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-muted-foreground">
                    Return Travel Date
                  </label>
                  <input
                    type="date"
                    disabled={isSubmitting}
                    value={returnTravelDate}
                    onChange={(e) => setReturnTravelDate(e.target.value)}
                    className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                  />
                </div>
              </div>
            </div>

            {/* Calculation Mode */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="pc-calc-mode"
                  className="block text-sm font-medium text-foreground"
                >
                  Calculation Mode
                </label>
                <select
                  id="pc-calc-mode"
                  disabled={isSubmitting}
                  value={calculationMode}
                  onChange={(e) => handleModeChange(e.target.value)}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                >
                  {CALCULATION_MODE_OPTIONS.map((mode) => (
                    <option key={mode.value} value={mode.value}>
                      {mode.label}
                    </option>
                  ))}
                </select>
              </div>

              {calculationMode === "MULTI_COMPONENT" ? (
                <div>
                  <label
                    htmlFor="pc-base-mode"
                    className="block text-sm font-medium text-foreground"
                  >
                    Base Calculation Mode
                  </label>
                  <select
                    id="pc-base-mode"
                    disabled={isSubmitting}
                    value={baseMode}
                    onChange={(e) => setBaseMode(e.target.value)}
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  >
                    {BASE_MODE_OPTIONS.map((mode) => (
                      <option key={mode.value} value={mode.value}>
                        {mode.label}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div>
                  <label
                    htmlFor="pc-group-label"
                    className="block text-sm font-medium text-foreground"
                  >
                    Group Label (Optional)
                  </label>
                  <input
                    id="pc-group-label"
                    type="text"
                    disabled={isSubmitting}
                    value={groupLabel}
                    onChange={(e) => setGroupLabel(e.target.value)}
                    placeholder="e.g., Post-Production Software"
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>
              )}
            </div>

            {/* Travel & Chargeable Day Rule for Rate Modes */}
            {isRateMode && (
              <div className="space-y-3 rounded-xl border border-blue-500/25 bg-blue-500/[0.04] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-foreground">
                    Chargeable Days & Travel Rule
                  </span>
                  <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={isManualQuantityOverride}
                      onChange={(e) => {
                        setIsManualQuantityOverride(e.target.checked);
                        if (e.target.checked) setRecalculateOnSave(false);
                      }}
                      className="h-3.5 w-3.5 rounded accent-blue-600"
                    />
                    <span>Protect negotiated manual quantity</span>
                  </label>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-muted-foreground">
                      Travel-Day Rule
                    </label>
                    <select
                      disabled={isSubmitting}
                      value={chargeableDayRule}
                      onChange={(e) => handleRuleChange(e.target.value)}
                      className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                    >
                      {CHARGEABLE_DAY_RULE_OPTIONS.map((rule) => (
                        <option key={rule.value} value={rule.value}>
                          {rule.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  {chargeableDayRule !== "MANUAL" && (
                    <>
                      <div>
                        <label className="block text-xs font-medium text-muted-foreground">
                          Engagement Days
                        </label>
                        <input
                          type="number"
                          step="0.5"
                          min="0"
                          disabled={isSubmitting}
                          value={engagementDays}
                          onChange={(e) => setEngagementDays(e.target.value)}
                          placeholder={
                            preview.resolvedEngagement != null
                              ? `${preview.resolvedEngagement} (auto dates)`
                              : "e.g., 7"
                          }
                          className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                        />
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <label className="block text-[11px] font-medium text-muted-foreground">
                            Outward
                          </label>
                          <input
                            type="number"
                            step="0.25"
                            min="0"
                            disabled={
                              isSubmitting ||
                              chargeableDayRule !== "CUSTOM_TRAVEL_DAYS"
                            }
                            value={outwardTravelDays}
                            onChange={(e) =>
                              setOutwardTravelDays(e.target.value)
                            }
                            className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2 text-xs tabular-nums text-foreground outline-none focus:border-blue-600 disabled:opacity-60"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium text-muted-foreground">
                            Return
                          </label>
                          <input
                            type="number"
                            step="0.25"
                            min="0"
                            disabled={
                              isSubmitting ||
                              chargeableDayRule !== "CUSTOM_TRAVEL_DAYS"
                            }
                            value={returnTravelDays}
                            onChange={(e) =>
                              setReturnTravelDays(e.target.value)
                            }
                            className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2 text-xs tabular-nums text-foreground outline-none focus:border-blue-600 disabled:opacity-60"
                          />
                        </div>
                      </div>
                    </>
                  )}
                </div>

                {isEdit && chargeableDayRule !== "MANUAL" && (
                  <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-blue-700 dark:text-blue-300">
                    <input
                      type="checkbox"
                      checked={recalculateOnSave}
                      onChange={(e) => {
                        setRecalculateOnSave(e.target.checked);
                        if (e.target.checked) {
                          setIsManualQuantityOverride(false);
                        }
                      }}
                      className="h-3.5 w-3.5 rounded accent-blue-600"
                    />
                    <RefreshCw size={12} />
                    <span>
                      Recalculate chargeable days from travel rule / dates on save
                    </span>
                  </label>
                )}
              </div>
            )}

            {/* Amount Inputs */}
            {effectiveBaseMode === "FIXED" ? (
              <div>
                <label
                  htmlFor="pc-fixed-amount"
                  className="block text-sm font-medium text-foreground"
                >
                  Fixed Amount (₹) *
                </label>
                <input
                  id="pc-fixed-amount"
                  type="number"
                  step="0.01"
                  min="0"
                  disabled={isSubmitting}
                  value={fixedAmount}
                  onChange={(e) => setFixedAmount(e.target.value)}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="pc-quantity"
                    className="block text-sm font-medium text-foreground"
                  >
                    {chargeableDayRule !== "MANUAL" && !isManualQuantityOverride
                      ? "Calculated Chargeable Qty"
                      : "Quantity / Chargeable Days *"}
                  </label>
                  <input
                    id="pc-quantity"
                    type="number"
                    step="0.01"
                    min="0"
                    disabled={
                      isSubmitting ||
                      (chargeableDayRule !== "MANUAL" &&
                        !isManualQuantityOverride)
                    }
                    value={
                      chargeableDayRule !== "MANUAL" &&
                      !isManualQuantityOverride
                        ? String(preview.resolvedQuantity)
                        : quantity
                    }
                    onChange={(e) => setQuantity(e.target.value)}
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 disabled:opacity-70"
                  />
                </div>

                <div>
                  <label
                    htmlFor="pc-unit"
                    className="block text-sm font-medium text-foreground"
                  >
                    Unit *
                  </label>
                  <input
                    id="pc-unit"
                    type="text"
                    disabled={isSubmitting}
                    value={unit}
                    onChange={(e) => setUnit(e.target.value)}
                    placeholder="e.g., days, months"
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600"
                  />
                </div>

                <div>
                  <label
                    htmlFor="pc-rate"
                    className="block text-sm font-medium text-foreground"
                  >
                    Rate per Unit (₹) *
                  </label>
                  <input
                    id="pc-rate"
                    type="number"
                    step="0.01"
                    min="0"
                    disabled={isSubmitting}
                    value={rate}
                    onChange={(e) => setRate(e.target.value)}
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm tabular-nums text-foreground outline-none focus:border-blue-600"
                  />
                </div>
              </div>
            )}

            {/* Artist / Crew Hold Days + Extension Rate */}
            <div className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-muted/20 p-4 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Hold Days (Optional)
                </label>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  disabled={isSubmitting}
                  value={holdDays}
                  onChange={(e) => setHoldDays(e.target.value)}
                  placeholder="0"
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Hold Day Rate (₹, Optional)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  disabled={isSubmitting}
                  value={holdRate}
                  onChange={(e) => setHoldRate(e.target.value)}
                  placeholder="0.00"
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Extension Unit Rate (₹, Optional)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  disabled={isSubmitting}
                  value={extensionUnitRate}
                  onChange={(e) => setExtensionUnitRate(e.target.value)}
                  placeholder="Rate for extra days"
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                />
              </div>
            </div>

            {/* Multi-Component Section */}
            {calculationMode === "MULTI_COMPONENT" && (
              <div className="rounded-xl border border-border bg-muted/30 p-4">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-semibold text-foreground">
                      Additional Cost Components
                    </h3>
                    <p className="text-xs text-muted-foreground">
                      Include allowance, travel, overtime, setup, or insurance
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={addComponent}
                    className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-background px-2.5 text-xs font-medium hover:bg-accent"
                  >
                    <Plus size={13} />
                    <span>Add Component</span>
                  </button>
                </div>

                <div className="mt-3 space-y-2.5">
                  {components.map((comp, idx) => (
                    <div
                      key={idx}
                      className="grid grid-cols-1 gap-2 rounded-xl border border-border bg-background p-2.5 sm:grid-cols-12 sm:items-center"
                    >
                      <select
                        disabled={isSubmitting}
                        value={comp.component_type}
                        onChange={(e) =>
                          updateComponent(idx, "component_type", e.target.value)
                        }
                        className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600 sm:col-span-4"
                      >
                        {COMPONENT_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>

                      <input
                        type="text"
                        disabled={isSubmitting}
                        value={comp.label}
                        onChange={(e) =>
                          updateComponent(idx, "label", e.target.value)
                        }
                        placeholder="Component label"
                        className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600 sm:col-span-4"
                      />

                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={comp.amount}
                        onChange={(e) =>
                          updateComponent(idx, "amount", e.target.value)
                        }
                        placeholder="Amount"
                        className="h-9 rounded-lg border border-input bg-background px-2.5 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 sm:col-span-3"
                      />

                      <div className="flex justify-end sm:col-span-1">
                        <button
                          type="button"
                          disabled={isSubmitting || components.length <= 1}
                          onClick={() => removeComponent(idx)}
                          aria-label="Remove component"
                          className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-destructive/10 hover:text-destructive disabled:opacity-35"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Extension Origin & Notes */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-muted-foreground">
                  Notes (Optional)
                </label>
                <input
                  type="text"
                  disabled={isSubmitting}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Agreement terms or notes"
                  className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                />
              </div>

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
                  placeholder="e.g., Added camera package for schedule"
                  className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600"
                />
              </div>
            </div>

            {!isEdit && (
              <div className="flex flex-wrap items-center gap-4 text-xs">
                <label className="inline-flex cursor-pointer items-center gap-2 text-foreground">
                  <input
                    type="checkbox"
                    checked={isExtensionCost}
                    onChange={(e) => setIsExtensionCost(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  <span>Mark as extension-only cost (original baseline = ₹0)</span>
                </label>

                {isExtensionCost && scheduleDays.length > 0 && (
                  <select
                    value={triggeredDayId}
                    onChange={(e) => setTriggeredDayId(e.target.value)}
                    className="h-8 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground"
                  >
                    <option value="">Triggered by shooting day (optional)</option>
                    {scheduleDays.map((d) => (
                      <option key={d.id} value={String(d.id)}>
                        Day {d.day_number}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            )}

            {/* Live Breakdown Preview */}
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-blue-500/25 bg-blue-500/[0.06] p-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-muted-foreground">Base Amount</p>
                <p className="mt-0.5 text-sm font-semibold tabular-nums text-foreground">
                  {formatScheduleInr(preview.baseAmount)}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Hold / Components</p>
                <p className="mt-0.5 text-sm font-semibold tabular-nums text-foreground">
                  {formatScheduleInr(
                    preview.holdAmount + preview.componentsTotal
                  )}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Extensions</p>
                <p className="mt-0.5 text-sm font-semibold tabular-nums text-foreground">
                  {formatScheduleInr(preview.extensionAmount)}
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-blue-700 dark:text-blue-300">
                  Total Estimate
                </p>
                <p className="mt-0.5 text-lg font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(preview.estimatedAmount)}
                </p>
              </div>
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-end gap-2.5 border-t border-border px-6 py-4">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:opacity-50"
            >
              {isSubmitting && <Loader2 size={15} className="animate-spin" />}
              <span>
                {isEdit ? "Update Production Estimate" : "Add Production Estimate"}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function PeriodCostModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  const key = props.periodCost
    ? `edit-pc-${props.periodCost.id}`
    : `new-pc-${props.defaultDeptSummary?.id || "default"}`;
  return <PeriodCostModalInner key={key} {...props} />;
}
