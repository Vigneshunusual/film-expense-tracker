import { useEffect, useId, useState } from "react";
import { Loader2, Plus, SlidersHorizontal, Trash2, Users, Wrench, X } from "lucide-react";

import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  BASE_MODE_OPTIONS,
  buildBattaComponentsPayload,
  CALCULATION_MODE_OPTIONS,
  COMPONENT_TYPE_OPTIONS,
  computeEstimateItemPreview,
  detectSubcategoryLayout,
  extractBattaAllowances,
  formatScheduleInr,
} from "../../utils/scheduleUtils";

const HIRE_UNIT_PRESETS = ["units", "days", "hours", "fixed"];

function EstimateItemModalInner({
  departmentName = "",
  subcategoryName = "",
  subcategory = null,
  item = null,
  isSubmitting = false,
  onSubmit,
  onOpenCustomFields,
  onClose,
}) {
  const isEdit = Boolean(item);
  const titleId = useId();
  const layout = detectSubcategoryLayout(
    subcategory || { name: subcategoryName }
  );
  const isBattaLayout = layout === "BATTA";
  const customFields = Array.isArray(subcategory?.custom_fields)
    ? subcategory.custom_fields
    : [];

  const initialBatta = extractBattaAllowances(item?.components);

  // Use dedicated Person Batta entry unless editing an existing non-callsheet custom item
  const [battaAdvancedMode, setBattaAdvancedMode] = useState(
    Boolean(
      isBattaLayout &&
        isEdit &&
        item?.calculation_mode !== "MULTI_COMPONENT" &&
        item?.calculation_mode !== "CALL_SHEET_RATE"
    )
  );

  // =========================================
  // FORM STATE
  // =========================================

  const [itemName, setItemName] = useState(item?.item_name || "");
  const [groupLabel, setGroupLabel] = useState(item?.group_label || "");

  const [calculationMode, setCalculationMode] = useState(() => {
    if (item?.calculation_mode) return item.calculation_mode;
    return isBattaLayout ? "MULTI_COMPONENT" : "QUANTITY_RATE";
  });

  const [baseMode, setBaseMode] = useState(() => {
    if (item?.base_mode) return item.base_mode;
    return isBattaLayout ? "CALL_SHEET_RATE" : "FIXED";
  });

  const [quantity, setQuantity] = useState(
    item?.quantity != null ? String(item.quantity) : "1"
  );

  const [unit, setUnit] = useState(() => {
    if (item?.unit) return item.unit;
    if (isBattaLayout) return "call sheet";
    return (
      CALCULATION_MODE_OPTIONS.find(
        (mode) => mode.value === (item?.calculation_mode || "QUANTITY_RATE")
      )?.defaultUnit || "units"
    );
  });

  const [rate, setRate] = useState(
    item?.rate != null ? String(item.rate) : "0"
  );

  const [fixedAmount, setFixedAmount] = useState(
    item?.fixed_amount != null ? String(item.fixed_amount) : "0"
  );

  // Batta dedicated allowance fields
  const [conveyance, setConveyance] = useState(initialBatta.conveyance);
  const [bfWithout, setBfWithout] = useState(initialBatta.bfWithout);
  const [lWithout, setLWithout] = useState(initialBatta.lWithout);
  const [dinWithout, setDinWithout] = useState(initialBatta.dinWithout);
  const [extraBattaComponents] = useState(initialBatta.extraComponents);

  // Custom field values map { [field.key]: value }
  const [customFieldValues, setCustomFieldValues] = useState(() => {
    const initial = {};
    const sourceValues = item?.custom_field_values || {};
    for (const field of customFields) {
      if (field?.key && sourceValues[field.key] != null) {
        initial[field.key] = String(sourceValues[field.key]);
      }
    }
    return initial;
  });

  const [notes, setNotes] = useState(item?.notes || "");
  const [reason, setReason] = useState("");

  // Generic MULTI_COMPONENT state (used on Hire if user switches to MULTI_COMPONENT or advanced Batta)
  const [components, setComponents] = useState(() =>
    Array.isArray(item?.components) && item.components.length > 0
      ? item.components.map((component) => ({
          component_type: component.component_type || "OTHER",
          label: component.label || "",
          amount:
            component.amount != null ? String(component.amount) : "0",
        }))
      : [{ component_type: "OTHER", label: "Additional Charge", amount: "0" }]
  );

  const [error, setError] = useState("");

  const showDedicatedBattaForm = isBattaLayout && !battaAdvancedMode;

  // =========================================
  // ESCAPE KEY HANDLING
  // =========================================

  useEffect(() => {
    const handleEsc = (event) => {
      if (event.key === "Escape" && !isSubmitting) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEsc);
    return () => document.removeEventListener("keydown", handleEsc);
  }, [isSubmitting, onClose]);

  // =========================================
  // CALCULATION PREVIEW
  // =========================================

  const effectiveCalculationMode = showDedicatedBattaForm
    ? "MULTI_COMPONENT"
    : calculationMode;
  const effectiveBaseMode = showDedicatedBattaForm
    ? "CALL_SHEET_RATE"
    : calculationMode === "MULTI_COMPONENT"
      ? baseMode
      : calculationMode;

  const activeComponentsForPreview = showDedicatedBattaForm
    ? buildBattaComponentsPayload({
        conveyance,
        bfWithout,
        lWithout,
        dinWithout,
        extraComponents: extraBattaComponents,
      })
    : components;

  const preview = computeEstimateItemPreview({
    calculationMode: effectiveCalculationMode,
    baseMode: effectiveBaseMode,
    quantity,
    rate,
    fixedAmount,
    components: activeComponentsForPreview,
    customFields,
    customFieldValues,
  });

  // =========================================
  // HELPERS
  // =========================================

  const isValidNonNegativeNumber = (value) => {
    if (value === "" || value === null || value === undefined) {
      return false;
    }
    const numericValue = Number(value);
    return Number.isFinite(numericValue) && numericValue >= 0;
  };

  const handleModeChange = (nextMode) => {
    setCalculationMode(nextMode);
    setError("");
    if (nextMode !== "FIXED" && nextMode !== "MULTI_COMPONENT") {
      const modeMeta = CALCULATION_MODE_OPTIONS.find(
        (mode) => mode.value === nextMode
      );
      if (modeMeta?.defaultUnit) {
        setUnit(modeMeta.defaultUnit);
      }
    }
  };

  const addComponent = () => {
    setComponents((previous) => [
      ...previous,
      { component_type: "OTHER", label: "", amount: "0" },
    ]);
  };

  const updateComponent = (index, field, value) => {
    setComponents((previous) =>
      previous.map((component, componentIndex) =>
        componentIndex === index
          ? { ...component, [field]: value }
          : component
      )
    );
    setError("");
  };

  const removeComponent = (index) => {
    setComponents((previous) =>
      previous.filter((_, componentIndex) => componentIndex !== index)
    );
  };

  const updateCustomFieldValue = (key, value) => {
    setCustomFieldValues((prev) => ({
      ...prev,
      [key]: value,
    }));
    setError("");
  };

  // =========================================
  // FORM SUBMISSION
  // =========================================

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setError("");

    if (!itemName.trim()) {
      setError(
        showDedicatedBattaForm
          ? "Person / role name is required."
          : "Equipment / item description is required."
      );
      return;
    }

    // Validate custom field values according to field.effect
    const normalizedCustomValues = {};
    for (const field of customFields) {
      if (!field?.key) continue;
      const rawVal = customFieldValues[field.key];
      if (rawVal === undefined || rawVal === null || String(rawVal).trim() === "") {
        continue;
      }
      if (field.effect === "ADDITIVE" || field.effect === "DEDUCTION") {
        if (!isValidNonNegativeNumber(rawVal)) {
          setError(`Enter a valid non-negative amount for "${field.label}".`);
          return;
        }
        const num = Number(rawVal);
        if (num > 0) {
          normalizedCustomValues[field.key] = num.toFixed(2);
        }
      } else {
        normalizedCustomValues[field.key] = String(rawVal).trim();
      }
    }

    const payload = {
      item_name: itemName.trim(),
      group_label: groupLabel.trim(),
      notes: notes.trim(),
      reason: reason.trim(),
      custom_field_values: normalizedCustomValues,
    };

    if (showDedicatedBattaForm) {
      if (!isValidNonNegativeNumber(quantity)) {
        setError("Enter a valid non-negative Call Sheets count.");
        return;
      }
      if (!isValidNonNegativeNumber(rate)) {
        setError("Enter a valid non-negative Per Call Sheet rate.");
        return;
      }
      for (const [labelText, raw] of [
        ["Conveyance", conveyance],
        ["BF Without", bfWithout],
        ["L Without", lWithout],
        ["DIN Without", dinWithout],
      ]) {
        if (raw !== "" && !isValidNonNegativeNumber(raw)) {
          setError(`Enter a valid non-negative amount for ${labelText}.`);
          return;
        }
      }

      payload.calculation_mode = "MULTI_COMPONENT";
      payload.base_mode = "CALL_SHEET_RATE";
      payload.quantity = Number(quantity).toFixed(2);
      payload.rate = Number(rate).toFixed(2);
      payload.unit = "call sheet";
      payload.fixed_amount = null;
      payload.components = buildBattaComponentsPayload({
        conveyance: conveyance === "" ? 0 : conveyance,
        bfWithout: bfWithout === "" ? 0 : bfWithout,
        lWithout: lWithout === "" ? 0 : lWithout,
        dinWithout: dinWithout === "" ? 0 : dinWithout,
        extraComponents: extraBattaComponents,
      });
    } else if (calculationMode === "MULTI_COMPONENT") {
      if (!components.length) {
        setError("MULTI_COMPONENT requires at least one component.");
        return;
      }
      if (baseMode === "FIXED") {
        if (!isValidNonNegativeNumber(fixedAmount)) {
          setError("Enter a valid non-negative base fixed amount.");
          return;
        }
      } else {
        if (!isValidNonNegativeNumber(quantity)) {
          setError("Enter a valid non-negative quantity.");
          return;
        }
        if (!isValidNonNegativeNumber(rate)) {
          setError("Enter a valid non-negative rate.");
          return;
        }
        if (!unit.trim()) {
          setError("Unit is required for this calculation mode.");
          return;
        }
      }
      for (let index = 0; index < components.length; index += 1) {
        const component = components[index];
        if (!component.label.trim()) {
          setError(`Component #${index + 1} must have a label.`);
          return;
        }
        if (!isValidNonNegativeNumber(component.amount)) {
          setError(
            `Component #${index + 1} requires a valid non-negative amount.`
          );
          return;
        }
      }
      payload.calculation_mode = "MULTI_COMPONENT";
      payload.base_mode = baseMode;
      if (baseMode === "FIXED") {
        payload.fixed_amount = Number(fixedAmount).toFixed(2);
        payload.quantity = null;
        payload.rate = null;
        payload.unit = "";
      } else {
        payload.quantity = Number(quantity).toFixed(2);
        payload.rate = Number(rate).toFixed(2);
        payload.unit = unit.trim();
        payload.fixed_amount = null;
      }
      payload.components = components.map((component, index) => ({
        component_type: component.component_type,
        label: component.label.trim(),
        amount: Number(component.amount).toFixed(2),
        sort_order: (index + 1) * 10,
      }));
    } else if (calculationMode === "FIXED") {
      if (!isValidNonNegativeNumber(fixedAmount)) {
        setError("Enter a valid non-negative fixed amount.");
        return;
      }
      payload.calculation_mode = "FIXED";
      payload.fixed_amount = Number(fixedAmount).toFixed(2);
      payload.quantity = null;
      payload.rate = null;
      payload.unit = "";
      payload.base_mode = null;
    } else {
      if (!isValidNonNegativeNumber(quantity)) {
        setError("Enter a valid non-negative quantity.");
        return;
      }
      if (!isValidNonNegativeNumber(rate)) {
        setError("Enter a valid non-negative rate.");
        return;
      }
      if (!unit.trim()) {
        setError("Unit is required.");
        return;
      }
      payload.calculation_mode = calculationMode;
      payload.quantity = Number(quantity).toFixed(2);
      payload.rate = Number(rate).toFixed(2);
      payload.unit = unit.trim();
      payload.fixed_amount = null;
      payload.base_mode = null;
    }

    try {
      await onSubmit(payload);
    } catch (submitError) {
      setError(
        extractApiErrorMessage(submitError, "Unable to save estimate item.")
      );
    }
  };

  // =========================================
  // RENDER
  // =========================================

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(event) => {
        if (event.target === event.currentTarget && !isSubmitting) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[90vh] w-full max-w-2xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              {isBattaLayout ? <Users size={17} /> : <Wrench size={17} />}
            </div>
            <div>
              <h2 id={titleId} className="text-lg font-semibold text-foreground">
                {isEdit
                  ? isBattaLayout
                    ? "Edit Batta Entry"
                    : "Edit Equipment / Item"
                  : isBattaLayout
                    ? "Add Batta Entry"
                    : "Add Equipment / Item"}
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {departmentName} › {subcategoryName || subcategory?.name}
                <span className="ml-2 inline-flex rounded-full border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[10px] font-semibold text-blue-700 dark:text-blue-300">
                  {isBattaLayout ? "Person Batta Layout" : "Equipment Hire Layout"}
                </span>
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
            {error && (
              <div
                role="alert"
                className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
              >
                {error}
              </div>
            )}

            {/* Description & Optional Group */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="estimate-item-name"
                  className="block text-sm font-medium text-foreground"
                >
                  {showDedicatedBattaForm
                    ? "Person / Role Description"
                    : "Equipment / Item Description"}{" "}
                  <span className="text-destructive">*</span>
                </label>
                <input
                  id="estimate-item-name"
                  type="text"
                  maxLength={200}
                  disabled={isSubmitting}
                  value={itemName}
                  onChange={(event) => {
                    setItemName(event.target.value);
                    setError("");
                  }}
                  placeholder={
                    showDedicatedBattaForm
                      ? "e.g., Focus Puller"
                      : "e.g., Arri Alexa Mini LF"
                  }
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="estimate-group-label"
                  className="block text-sm font-medium text-foreground"
                >
                  Group (Optional)
                </label>
                <input
                  id="estimate-group-label"
                  type="text"
                  maxLength={100}
                  disabled={isSubmitting}
                  value={groupLabel}
                  onChange={(event) => setGroupLabel(event.target.value)}
                  placeholder={showDedicatedBattaForm ? "e.g., Unit A" : "e.g., A-Cam"}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>

            {/* ======================================= */}
            {/* DEDICATED PERSON BATTA ENTRY FORM */}
            {/* ======================================= */}
            {showDedicatedBattaForm ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="batta-call-sheets"
                      className="block text-sm font-medium text-foreground"
                    >
                      Call Sheets <span className="text-destructive">*</span>
                    </label>
                    <input
                      id="batta-call-sheets"
                      type="number"
                      step="0.01"
                      min="0"
                      disabled={isSubmitting}
                      value={quantity}
                      onChange={(event) => {
                        setQuantity(event.target.value);
                        setError("");
                      }}
                      placeholder="1.5"
                      className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="batta-rate"
                      className="block text-sm font-medium text-foreground"
                    >
                      Per Call Sheet (₹) <span className="text-destructive">*</span>
                    </label>
                    <input
                      id="batta-rate"
                      type="number"
                      step="0.01"
                      min="0"
                      disabled={isSubmitting}
                      value={rate}
                      onChange={(event) => {
                        setRate(event.target.value);
                        setError("");
                      }}
                      placeholder="4000"
                      className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>
                </div>

                {/* Built-in Batta Allowances (additive, never multiplied by call sheets) */}
                <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/40">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                      Allowances (Added Once — Not Multiplied by Call Sheets)
                    </h3>

                    {onOpenCustomFields && subcategory && (
                      <button
                        type="button"
                        disabled={isSubmitting}
                        onClick={() => onOpenCustomFields(subcategory)}
                        className="inline-flex h-7 items-center gap-1 rounded-lg border border-blue-500/35 bg-blue-500/10 px-2.5 text-xs font-semibold text-blue-700 hover:bg-blue-600 hover:text-white dark:text-blue-300"
                      >
                        <Plus size={12} />
                        <span>Add Field</span>
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div>
                      <label
                        htmlFor="batta-conveyance"
                        className="block text-xs font-medium text-foreground"
                      >
                        Conveyance (₹)
                      </label>
                      <input
                        id="batta-conveyance"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={conveyance}
                        onChange={(e) => {
                          setConveyance(e.target.value);
                          setError("");
                        }}
                        className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="batta-bf-without"
                        className="block text-xs font-medium text-foreground"
                      >
                        BF Without (₹)
                      </label>
                      <input
                        id="batta-bf-without"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={bfWithout}
                        onChange={(e) => {
                          setBfWithout(e.target.value);
                          setError("");
                        }}
                        className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="batta-l-without"
                        className="block text-xs font-medium text-foreground"
                      >
                        L Without (₹)
                      </label>
                      <input
                        id="batta-l-without"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={lWithout}
                        onChange={(e) => {
                          setLWithout(e.target.value);
                          setError("");
                        }}
                        className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="batta-din-without"
                        className="block text-xs font-medium text-foreground"
                      >
                        DIN Without (₹)
                      </label>
                      <input
                        id="batta-din-without"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={dinWithout}
                        onChange={(e) => {
                          setDinWithout(e.target.value);
                          setError("");
                        }}
                        className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                      />
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              /* ======================================= */
              /* EQUIPMENT HIRE / STANDARD FORM */
              /* ======================================= */
              <>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="estimate-calculation-mode"
                      className="block text-sm font-medium text-foreground"
                    >
                      Calculation Mode
                    </label>
                    <select
                      id="estimate-calculation-mode"
                      value={calculationMode}
                      disabled={isSubmitting}
                      onChange={(event) => handleModeChange(event.target.value)}
                      className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    >
                      {CALCULATION_MODE_OPTIONS.map((mode) => (
                        <option key={mode.value} value={mode.value}>
                          {mode.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  {calculationMode === "MULTI_COMPONENT" && (
                    <div>
                      <label
                        htmlFor="estimate-base-mode"
                        className="block text-sm font-medium text-foreground"
                      >
                        Base Calculation Mode
                      </label>
                      <select
                        id="estimate-base-mode"
                        value={baseMode}
                        disabled={isSubmitting}
                        onChange={(event) => setBaseMode(event.target.value)}
                        className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      >
                        {BASE_MODE_OPTIONS.map((mode) => (
                          <option key={mode.value} value={mode.value}>
                            {mode.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                {effectiveBaseMode === "FIXED" ? (
                  <div>
                    <label
                      htmlFor="estimate-fixed-amount"
                      className="block text-sm font-medium text-foreground"
                    >
                      {calculationMode === "MULTI_COMPONENT"
                        ? "Base Fixed Amount (₹)"
                        : "Fixed Amount (₹)"}{" "}
                      <span className="text-destructive">*</span>
                    </label>
                    <input
                      id="estimate-fixed-amount"
                      type="number"
                      step="0.01"
                      min="0"
                      disabled={isSubmitting}
                      value={fixedAmount}
                      onChange={(event) => {
                        setFixedAmount(event.target.value);
                        setError("");
                      }}
                      className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                    <div>
                      <div className="flex items-center justify-between gap-1">
                        <label
                          htmlFor="estimate-unit"
                          className="block text-sm font-medium text-foreground"
                        >
                          Unit
                        </label>
                        <div className="flex gap-1">
                          {HIRE_UNIT_PRESETS.slice(0, 3).map((preset) => (
                            <button
                              key={preset}
                              type="button"
                              onClick={() => setUnit(preset)}
                              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                unit.toLowerCase() === preset
                                  ? "bg-blue-600 text-white"
                                  : "bg-muted text-muted-foreground hover:text-foreground"
                              }`}
                            >
                              {preset}
                            </button>
                          ))}
                        </div>
                      </div>
                      <input
                        id="estimate-unit"
                        type="text"
                        maxLength={40}
                        disabled={isSubmitting}
                        value={unit}
                        onChange={(event) => setUnit(event.target.value)}
                        placeholder="Units / Days / Hrs"
                        className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="estimate-quantity"
                        className="block text-sm font-medium text-foreground"
                      >
                        Quantity <span className="text-destructive">*</span>
                      </label>
                      <input
                        id="estimate-quantity"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={quantity}
                        onChange={(event) => {
                          setQuantity(event.target.value);
                          setError("");
                        }}
                        className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="estimate-rate"
                        className="block text-sm font-medium text-foreground"
                      >
                        Rate (₹) <span className="text-destructive">*</span>
                      </label>
                      <input
                        id="estimate-rate"
                        type="number"
                        step="0.01"
                        min="0"
                        disabled={isSubmitting}
                        value={rate}
                        onChange={(event) => {
                          setRate(event.target.value);
                          setError("");
                        }}
                        className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>
                  </div>
                )}

                {calculationMode === "MULTI_COMPONENT" && (
                  <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/40">
                    <div className="flex items-center justify-between">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                        Structured Components
                      </h3>
                      <button
                        type="button"
                        disabled={isSubmitting}
                        onClick={addComponent}
                        className="inline-flex h-7 items-center gap-1 rounded-lg border border-blue-500/35 bg-blue-500/10 px-2.5 text-xs font-semibold text-blue-700 hover:bg-blue-600 hover:text-white disabled:opacity-50 dark:text-blue-300"
                      >
                        <Plus size={13} />
                        Add Component
                      </button>
                    </div>

                    {components.map((component, index) => (
                      <div
                        key={index}
                        className="grid grid-cols-1 gap-2 sm:grid-cols-12 sm:items-center"
                      >
                        <select
                          aria-label={`Component ${index + 1} type`}
                          disabled={isSubmitting}
                          value={component.component_type}
                          onChange={(event) =>
                            updateComponent(
                              index,
                              "component_type",
                              event.target.value
                            )
                          }
                          className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground sm:col-span-4"
                        >
                          {COMPONENT_TYPE_OPTIONS.map((type) => (
                            <option key={type.value} value={type.value}>
                              {type.label}
                            </option>
                          ))}
                        </select>

                        <input
                          type="text"
                          maxLength={100}
                          aria-label={`Component ${index + 1} label`}
                          disabled={isSubmitting}
                          value={component.label}
                          onChange={(event) =>
                            updateComponent(index, "label", event.target.value)
                          }
                          placeholder="Label"
                          className="h-9 rounded-lg border border-input bg-background px-3 text-xs text-foreground sm:col-span-4"
                        />

                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          aria-label={`Component ${index + 1} amount`}
                          disabled={isSubmitting}
                          value={component.amount}
                          onChange={(event) =>
                            updateComponent(index, "amount", event.target.value)
                          }
                          placeholder="Amount"
                          className="h-9 rounded-lg border border-input bg-background px-3 text-xs text-foreground sm:col-span-3"
                        />

                        <button
                          type="button"
                          disabled={isSubmitting || components.length <= 1}
                          onClick={() => removeComponent(index)}
                          aria-label={`Remove component ${index + 1}`}
                          className="flex h-9 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10 disabled:opacity-40 sm:col-span-1"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {/* Dynamic Persistent Subcategory Custom Fields */}
            {(customFields.length > 0 || (!showDedicatedBattaForm && onOpenCustomFields && subcategory)) && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/40">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <SlidersHorizontal
                      size={13}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                      Custom Columns ({customFields.length})
                    </h3>
                  </div>
                  {onOpenCustomFields && subcategory && (
                    <button
                      type="button"
                      disabled={isSubmitting}
                      onClick={() => onOpenCustomFields(subcategory)}
                      className="inline-flex h-7 items-center gap-1 rounded-lg border border-blue-500/35 bg-blue-500/10 px-2.5 text-xs font-semibold text-blue-700 hover:bg-blue-600 hover:text-white dark:text-blue-300"
                    >
                      <Plus size={12} />
                      <span>Add Field</span>
                    </button>
                  )}
                </div>

                {customFields.length > 0 ? (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {customFields.map((field) => {
                      const isNumeric =
                        field.effect === "ADDITIVE" ||
                        field.effect === "DEDUCTION";
                      return (
                        <div key={field.key}>
                          <label
                            htmlFor={`estimate-cf-${field.key}`}
                            className="flex items-center justify-between gap-1 text-xs font-medium text-foreground"
                          >
                            <span className="truncate">{field.label}</span>
                            <span className="shrink-0 text-[10px] font-normal text-muted-foreground">
                              {field.effect === "DEDUCTION"
                                ? "− ₹"
                                : field.effect === "INFO"
                                  ? "Detail"
                                  : "+ ₹"}
                            </span>
                          </label>
                          <input
                            id={`estimate-cf-${field.key}`}
                            type={isNumeric ? "number" : "text"}
                            step={isNumeric ? "0.01" : undefined}
                            min={isNumeric ? "0" : undefined}
                            maxLength={isNumeric ? undefined : 120}
                            disabled={isSubmitting}
                            value={customFieldValues[field.key] ?? ""}
                            onChange={(event) =>
                              updateCustomFieldValue(
                                field.key,
                                event.target.value
                              )
                            }
                            placeholder={isNumeric ? "0.00" : "Optional value"}
                            className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-xs text-foreground outline-none focus:border-blue-600"
                          />
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Add optional columns like Rental Days, Transport, Discount, or Additional Charges.
                  </p>
                )}
              </div>
            )}

            {/* Toggle link when Batta needs custom calculation mode */}
            {isBattaLayout && (
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => setBattaAdvancedMode((prev) => !prev)}
                  className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
                >
                  {battaAdvancedMode
                    ? "Switch back to Person Batta Layout"
                    : "Need Fixed / Custom Calculation Mode?"}
                </button>
              </div>
            )}

            {/* Calculated Preview */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-500/20 bg-blue-500/[0.06] px-4 py-3 text-sm">
              <span className="font-medium text-foreground">
                {showDedicatedBattaForm ? "Batta Total Preview" : "Estimated Amount Preview"}
                {(effectiveCalculationMode === "MULTI_COMPONENT" ||
                  preview.customFieldsDelta !== 0) &&
                  ` (Base ${formatScheduleInr(preview.baseAmount)}${
                    preview.componentsTotal > 0
                      ? ` + Allowances ${formatScheduleInr(preview.componentsTotal)}`
                      : ""
                  }${
                    preview.customFieldsDelta !== 0
                      ? ` ${preview.customFieldsDelta >= 0 ? "+" : "−"} Custom ${formatScheduleInr(
                          Math.abs(preview.customFieldsDelta)
                        )}`
                      : ""
                  })`}
              </span>

              <span className="text-lg font-bold tabular-nums text-blue-700 dark:text-blue-300">
                {formatScheduleInr(preview.estimatedAmount)}
              </span>
            </div>

            {/* Notes and Revision Reason */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="estimate-notes"
                  className="block text-sm font-medium text-foreground"
                >
                  Notes (Optional)
                </label>
                <input
                  id="estimate-notes"
                  type="text"
                  disabled={isSubmitting}
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor="estimate-revision-reason"
                  className="block text-sm font-medium text-foreground"
                >
                  Revision Reason (Optional)
                </label>
                <input
                  id="estimate-revision-reason"
                  type="text"
                  maxLength={255}
                  disabled={isSubmitting}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder="e.g., Adjusted call sheet allowance"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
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
              <span>{isEdit ? "Update Item" : "Add Estimate Item"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function EstimateItemModal({ isOpen, ...props }) {
  if (!isOpen) return null;

  const key = props.item
    ? `edit-item-${props.item.id}`
    : `new-item-${props.subcategory?.id || props.subcategoryName}`;

  return <EstimateItemModalInner key={key} {...props} />;
}
