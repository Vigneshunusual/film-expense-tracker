import { useEffect, useId, useMemo, useState } from "react";
import {
  Link2,
  Loader2,
  Pencil,
  Plus,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";

import {
  useAvailableScheduleDepartments,
  useCreateSharedCost,
  useDeleteSharedCost,
  useScheduleLibrary,
  useSharedCosts,
  useUpdateSharedCost,
} from "../../hooks/schedules/useSchedules";

import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  computeSharedCostPreview,
  CUSTOM_FIELD_EFFECT_OPTIONS,
  formatScheduleInr,
  formatSharedCostPricingSummary,
  SHARED_COST_PRICING_METHOD_OPTIONS,
} from "../../utils/scheduleUtils";
import ScheduleDeleteConfirmModal from "./ScheduleDeleteConfirmModal";

const SHARED_COST_FIELD_SUGGESTIONS = [
  { label: "Transport Charges", effect: "ADDITIVE" },
  { label: "Additional Rental", effect: "ADDITIVE" },
  { label: "Discount", effect: "DEDUCTION" },
  { label: "Vendor Note", effect: "INFO" },
];

function generateSharedCustomFieldKey(label, existingFields = []) {
  const existingKeys = new Set(existingFields.map((f) => f?.key).filter(Boolean));
  const slug = String(label || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  const base = `cf_${(slug || "field").slice(0, 40)}`;
  let candidate = base;
  let suffix = 2;
  while (existingKeys.has(candidate)) {
    candidate = `${base}_${suffix}`;
    suffix += 1;
  }
  return candidate;
}

// =========================================
// HELPERS
// =========================================

function isValidAmount(value) {
  if (value === "" || value === null || value === undefined) {
    return false;
  }

  const amount = Number(value);

  return Number.isFinite(amount) && amount >= 0;
}

function isPositiveNumber(value) {
  if (value === "" || value === null || value === undefined) {
    return false;
  }

  const num = Number(value);

  return Number.isFinite(num) && num > 0;
}

function toPaise(value) {
  return Math.round(Number(value) * 100);
}

function formatAmountInput(value) {
  return Number(value).toFixed(2);
}

// =========================================
// SHARED COST MODAL
// =========================================

function SharedCostsModalInner({
  productionId,
  scheduleId,
  dayId,
  scheduleDays = [],
  isReadOnly = false,
  onNotify,
  onClose,
}) {
  const titleId = useId();

  // =========================================
  // FORM STATE
  // =========================================

  const [editingCost, setEditingCost] = useState(null);
  const [showForm, setShowForm] = useState(false);

  const [title, setTitle] = useState("");
  const [selectedDeptKey, setSelectedDeptKey] = useState("");

  const [subcatTemplateId, setSubcatTemplateId] = useState("");
  const [customSubcatName, setCustomSubcatName] = useState("");

  const [pricingMethod, setPricingMethod] = useState("TOTAL_PACKAGE");
  const [baseAmount, setBaseAmount] = useState("0");
  const [ratePerUnit, setRatePerUnit] = useState("0");
  const [chargeableDays, setChargeableDays] = useState("1");
  const [quantity, setQuantity] = useState("1");
  const [unit, setUnit] = useState("");
  const [customFields, setCustomFields] = useState([]);
  const [customFieldValues, setCustomFieldValues] = useState({});
  const [showAddFieldForm, setShowAddFieldForm] = useState(false);
  const [newFieldLabel, setNewFieldLabel] = useState("");
  const [newFieldEffect, setNewFieldEffect] = useState("ADDITIVE");

  const [allocationMethod, setAllocationMethod] =
    useState("EQUAL_SPLIT");

  const [selectedDayIds, setSelectedDayIds] = useState([]);
  const [customAllocMap, setCustomAllocMap] = useState({});

  const [notes, setNotes] = useState("");
  const [formError, setFormError] = useState("");
  const [pendingDeleteCost, setPendingDeleteCost] = useState(null);

  // =========================================
  // QUERIES
  // =========================================

  const {
    data: sharedCosts = [],
    isLoading,
    isError: sharedCostsError,
    refetch: refetchSharedCosts,
  } = useSharedCosts(productionId, scheduleId);

  const {
    data: availableDepts = [],
    isLoading: departmentsLoading,
    isError: departmentsError,
  } = useAvailableScheduleDepartments(productionId);

  const {
    data: library = [],
    isLoading: libraryLoading,
    isError: libraryError,
  } = useScheduleLibrary();

  // =========================================
  // MUTATIONS
  // =========================================

  const createMutation = useCreateSharedCost(
    productionId,
    scheduleId,
    dayId
  );

  const updateMutation = useUpdateSharedCost(
    productionId,
    scheduleId,
    dayId
  );

  const deleteMutation = useDeleteSharedCost(
    productionId,
    scheduleId,
    dayId
  );

  const busy =
    createMutation.isPending ||
    updateMutation.isPending ||
    deleteMutation.isPending;

  const formDataLoading = departmentsLoading || libraryLoading;

  // =========================================
  // ACTIVE SHOOTING DAYS
  // =========================================

  // CANCELLED days cannot receive shared cost allocations.
  const activeDays = useMemo(
    () =>
      scheduleDays.filter(
        (shootingDay) => shootingDay.status !== "CANCELLED"
      ),
    [scheduleDays]
  );

  const activeDayIds = useMemo(
    () => new Set(activeDays.map((day) => Number(day.id))),
    [activeDays]
  );

  // =========================================
  // SELECTED DEPARTMENT
  // =========================================

  const selectedDept = useMemo(
    () =>
      availableDepts.find(
        (department) =>
          String(department.department_key) === String(selectedDeptKey)
      ),
    [availableDepts, selectedDeptKey]
  );

  // =========================================
  // AVAILABLE SUBCATEGORY TEMPLATES
  // =========================================

  const availableSubcatTemplates = useMemo(() => {
    if (!selectedDept?.department_template_id) {
      return [];
    }

    const departmentTemplate = library.find(
      (department) =>
        Number(department.id) ===
        Number(selectedDept.department_template_id)
    );

    return departmentTemplate?.subcategories || [];
  }, [library, selectedDept]);

  // =========================================
  // ESCAPE KEY
  // =========================================

  useEffect(() => {
    const handleEscape = (event) => {
      if (event.key === "Escape" && !busy && !pendingDeleteCost) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("keydown", handleEscape);
    };
  }, [busy, pendingDeleteCost, onClose]);

  // =========================================
  // RESET FORM
  // =========================================

  const resetForm = () => {
    setEditingCost(null);
    setTitle("");
    setSelectedDeptKey("");
    setSubcatTemplateId("");
    setCustomSubcatName("");
    setPricingMethod("TOTAL_PACKAGE");
    setBaseAmount("0");
    setRatePerUnit("0");
    setChargeableDays("1");
    setQuantity("1");
    setUnit("");
    setCustomFields([]);
    setCustomFieldValues({});
    setShowAddFieldForm(false);
    setNewFieldLabel("");
    setNewFieldEffect("ADDITIVE");
    setAllocationMethod("EQUAL_SPLIT");
    setSelectedDayIds([]);
    setCustomAllocMap({});
    setNotes("");
    setFormError("");
  };

  // =========================================
  // OPEN CREATE FORM
  // =========================================

  const openCreateForm = () => {
    if (isReadOnly || busy) return;

    resetForm();

    const initialDayId = Number(dayId);

    if (
      Number.isFinite(initialDayId) &&
      activeDayIds.has(initialDayId)
    ) {
      setSelectedDayIds([initialDayId]);
    }

    setShowForm(true);
  };

  // =========================================
  // OPEN EDIT FORM
  // =========================================

  const openEditForm = (sharedCost) => {
    if (isReadOnly || busy) return;

    setEditingCost(sharedCost);

    setTitle(sharedCost.title || "");

    const matchingDepartment = availableDepts.find(
      (department) =>
        (sharedCost.production_department_id != null &&
          Number(department.production_department_id) ===
            Number(sharedCost.production_department_id)) ||
        (sharedCost.department_template_id != null &&
          Number(department.department_template_id) ===
            Number(sharedCost.department_template_id))
    );

    setSelectedDeptKey(
      matchingDepartment?.department_key != null
        ? String(matchingDepartment.department_key)
        : ""
    );

    setSubcatTemplateId(
      sharedCost.subcategory_template_id
        ? String(sharedCost.subcategory_template_id)
        : ""
    );

    setCustomSubcatName(
      sharedCost.custom_subcategory_name || ""
    );

    const savedPricingMethod =
      sharedCost.pricing_method || "TOTAL_PACKAGE";
    setPricingMethod(savedPricingMethod);
    setBaseAmount(
      String(sharedCost.base_amount ?? sharedCost.total_amount ?? "0")
    );
    setRatePerUnit(
      sharedCost.rate_per_unit != null
        ? String(sharedCost.rate_per_unit)
        : "0"
    );
    setChargeableDays(
      sharedCost.chargeable_days != null
        ? String(sharedCost.chargeable_days)
        : "1"
    );
    setQuantity(
      sharedCost.quantity != null ? String(sharedCost.quantity) : "1"
    );
    setUnit(sharedCost.unit || "");

    const loadedFields = Array.isArray(sharedCost.custom_fields)
      ? sharedCost.custom_fields
      : [];
    setCustomFields(loadedFields);

    const initialValues = {};
    const rawSavedValues = sharedCost.custom_field_values || {};
    for (const field of loadedFields) {
      if (field?.key && rawSavedValues[field.key] != null) {
        initialValues[field.key] = String(rawSavedValues[field.key]);
      }
    }
    setCustomFieldValues(initialValues);
    setShowAddFieldForm(false);
    setNewFieldLabel("");
    setNewFieldEffect("ADDITIVE");

    setAllocationMethod(
      sharedCost.allocation_method || "EQUAL_SPLIT"
    );

    const allocations = sharedCost.allocations || [];

    setSelectedDayIds(
      allocations.map((allocation) =>
        Number(allocation.shooting_day_id)
      )
    );

    const allocationMap = {};

    allocations.forEach((allocation) => {
      allocationMap[Number(allocation.shooting_day_id)] =
        String(allocation.allocated_amount);
    });

    setCustomAllocMap(allocationMap);

    setNotes(sharedCost.notes || "");
    setFormError("");
    setShowForm(true);
  };

  // =========================================
  // TOGGLE SHOOTING DAY
  // =========================================

  const toggleDaySelection = (targetDayId) => {
    if (busy || isReadOnly) return;

    const numericDayId = Number(targetDayId);

    if (!activeDayIds.has(numericDayId)) {
      return;
    }

    setSelectedDayIds((previous) =>
      previous.includes(numericDayId)
        ? previous.filter((id) => id !== numericDayId)
        : [...previous, numericDayId]
    );

    setFormError("");
  };

  // =========================================
  // LIVE FINANCIAL PREVIEW & ALLOCATION CHECK
  // =========================================

  const selectedDayCount = selectedDayIds.length;

  const sharedPreview = useMemo(
    () =>
      computeSharedCostPreview({
        pricingMethod,
        baseAmount,
        ratePerUnit,
        selectedShootingDaysCount: selectedDayCount,
        chargeableDays,
        quantity,
        customFields,
        customFieldValues,
      }),
    [
      pricingMethod,
      baseAmount,
      ratePerUnit,
      selectedDayCount,
      chargeableDays,
      quantity,
      customFields,
      customFieldValues,
    ]
  );

  const selectedPricingOption = useMemo(
    () =>
      SHARED_COST_PRICING_METHOD_OPTIONS.find(
        (option) => option.value === pricingMethod
      ) || SHARED_COST_PRICING_METHOD_OPTIONS[0],
    [pricingMethod]
  );

  const customAllocSumPaise = selectedDayIds.reduce(
    (sum, selectedId) => {
      const value = customAllocMap[selectedId];

      if (!isValidAmount(value)) {
        return sum;
      }

      return sum + toPaise(value);
    },
    0
  );

  const finalTotalPaise = sharedPreview.isNegativeTotal
    ? 0
    : toPaise(sharedPreview.finalAmount);

  const customAllocMatchesTotal =
    !sharedPreview.isNegativeTotal && customAllocSumPaise === finalTotalPaise;

  // =========================================
  // CUSTOM FIELD HELPERS
  // =========================================

  const handleAddCustomField = (labelOverride, effectOverride) => {
    const rawLabel = (labelOverride ?? newFieldLabel).trim();
    const effect = effectOverride ?? newFieldEffect;
    if (!rawLabel) {
      setFormError("Enter a custom field label.");
      return;
    }
    if (
      customFields.some(
        (field) =>
          String(field.label || "").trim().toLowerCase() ===
          rawLabel.toLowerCase()
      )
    ) {
      setFormError(`Custom field "${rawLabel}" already exists.`);
      return;
    }
    const key = generateSharedCustomFieldKey(rawLabel, customFields);
    setCustomFields((prev) => [...prev, { key, label: rawLabel, effect }]);
    setNewFieldLabel("");
    setNewFieldEffect("ADDITIVE");
    setShowAddFieldForm(false);
    setFormError("");
  };

  const handleRemoveCustomField = (fieldKey) => {
    setCustomFields((prev) => prev.filter((field) => field.key !== fieldKey));
    setCustomFieldValues((prev) => {
      const next = { ...prev };
      delete next[fieldKey];
      return next;
    });
    setFormError("");
  };

  const handleCustomFieldValueChange = (fieldKey, value) => {
    setCustomFieldValues((prev) => ({
      ...prev,
      [fieldKey]: value,
    }));
    setFormError("");
  };

  // =========================================
  // SAVE SHARED COST
  // =========================================

  const handleSave = async (event) => {
    event.preventDefault();

    if (busy || isReadOnly) return;

    setFormError("");

    // -----------------------------------------
    // Title validation
    // -----------------------------------------

    if (!title.trim()) {
      setFormError("Shared cost title is required.");
      return;
    }

    // -----------------------------------------
    // Department validation
    // -----------------------------------------

    if (!selectedDept) {
      setFormError("Please select a department.");
      return;
    }

    const hasProductionDepartment =
      selectedDept.production_department_id != null;

    const hasDepartmentTemplate =
      selectedDept.department_template_id != null;

    if (!hasProductionDepartment && !hasDepartmentTemplate) {
      setFormError(
        "The selected department does not have a valid department reference."
      );
      return;
    }

    // -----------------------------------------
    // Pricing & custom fields validation
    // -----------------------------------------

    if (pricingMethod === "TOTAL_PACKAGE") {
      if (!isValidAmount(baseAmount)) {
        setFormError("Enter a valid non-negative base amount.");
        return;
      }
    } else if (pricingMethod === "PER_SHOOTING_DAY") {
      if (!isValidAmount(ratePerUnit)) {
        setFormError("Enter a valid non-negative rate per shooting day.");
        return;
      }
    } else if (pricingMethod === "PER_RENTAL_DAY") {
      if (!isPositiveNumber(chargeableDays)) {
        setFormError("Chargeable rental days must be greater than zero.");
        return;
      }
      if (!isValidAmount(ratePerUnit)) {
        setFormError("Enter a valid non-negative rate per rental day.");
        return;
      }
    } else if (pricingMethod === "QUANTITY_RATE") {
      if (!isPositiveNumber(quantity)) {
        setFormError("Quantity must be greater than zero.");
        return;
      }
      if (!isValidAmount(ratePerUnit)) {
        setFormError("Enter a valid non-negative rate per unit.");
        return;
      }
    } else {
      setFormError("Select a valid pricing method.");
      return;
    }

    const normalizedCustomValues = {};
    for (const field of customFields) {
      if (!field?.key) continue;
      const rawVal = customFieldValues[field.key];
      if (
        rawVal === undefined ||
        rawVal === null ||
        String(rawVal).trim() === ""
      ) {
        continue;
      }
      if (field.effect === "ADDITIVE" || field.effect === "DEDUCTION") {
        if (!isValidAmount(rawVal)) {
          setFormError(`Enter a valid non-negative amount for "${field.label}".`);
          return;
        }
        const parsed = Number(rawVal);
        if (parsed > 0) {
          normalizedCustomValues[field.key] = parsed.toFixed(2);
        }
      } else {
        const cleaned = String(rawVal).trim();
        if (cleaned.length > 120) {
          setFormError(`"${field.label}" cannot exceed 120 characters.`);
          return;
        }
        if (cleaned) {
          normalizedCustomValues[field.key] = cleaned;
        }
      }
    }

    if (sharedPreview.isNegativeTotal) {
      setFormError(
        sharedPreview.validationError ||
          "Custom field discounts cannot exceed the shared cost base amount and additions."
      );
      return;
    }

    // -----------------------------------------
    // Shooting day validation
    // -----------------------------------------

    if (selectedDayIds.length === 0) {
      setFormError("Select at least one active shooting day.");
      return;
    }

    const uniqueDayIds = [...new Set(selectedDayIds)];

    if (uniqueDayIds.length !== selectedDayIds.length) {
      setFormError("Duplicate shooting days are not allowed.");
      return;
    }

    const hasInvalidDay = uniqueDayIds.some(
      (id) => !activeDayIds.has(Number(id))
    );

    if (hasInvalidDay) {
      setFormError(
        "Only non-cancelled shooting days can receive shared cost allocations."
      );
      return;
    }

    // -----------------------------------------
    // Subcategory validation
    // -----------------------------------------

    if (
      subcatTemplateId &&
      !availableSubcatTemplates.some(
        (subcategory) =>
          Number(subcategory.id) === Number(subcatTemplateId)
      )
    ) {
      setFormError(
        "The selected subcategory does not belong to this department."
      );
      return;
    }

    if (
      !subcatTemplateId &&
      customSubcatName.trim().length > 150
    ) {
      setFormError(
        "Custom subcategory name cannot exceed 150 characters."
      );
      return;
    }

    // =========================================
    // BUILD BASE PAYLOAD
    // =========================================

    const payload = {
      title: title.trim(),

      ...(hasProductionDepartment
        ? {
            production_department_id:
              selectedDept.production_department_id,
          }
        : {
            department_template_id:
              selectedDept.department_template_id,
          }),

      pricing_method: pricingMethod,

      ...(pricingMethod === "TOTAL_PACKAGE"
        ? {
            base_amount: formatAmountInput(baseAmount),
          }
        : pricingMethod === "PER_SHOOTING_DAY"
          ? {
              rate_per_unit: formatAmountInput(ratePerUnit),
              base_amount: formatAmountInput(sharedPreview.baseAmount),
            }
          : pricingMethod === "PER_RENTAL_DAY"
            ? {
                chargeable_days: Number(chargeableDays).toFixed(2),
                rate_per_unit: formatAmountInput(ratePerUnit),
                base_amount: formatAmountInput(sharedPreview.baseAmount),
              }
            : {
                unit: unit.trim(),
                quantity: Number(quantity).toFixed(2),
                rate_per_unit: formatAmountInput(ratePerUnit),
                base_amount: formatAmountInput(sharedPreview.baseAmount),
              }),

      total_amount: formatAmountInput(sharedPreview.finalAmount),

      custom_fields: customFields.map((field) => ({
        key: field.key,
        label: field.label,
        effect: field.effect,
      })),

      custom_field_values: normalizedCustomValues,

      allocation_method: allocationMethod,

      notes: notes.trim(),
    };

    // =========================================
    // SUBCATEGORY TARGET
    // =========================================

    if (subcatTemplateId) {
      payload.subcategory_template_id = Number(
        subcatTemplateId
      );
    } else {
      payload.custom_subcategory_name =
        customSubcatName.trim() || "Shared Allocation";
    }

    // =========================================
    // EQUAL SPLIT
    // =========================================

    if (allocationMethod === "EQUAL_SPLIT") {
      payload.shooting_day_ids = uniqueDayIds;
    }

    // =========================================
    // CUSTOM SPLIT
    // =========================================

    else if (allocationMethod === "CUSTOM") {
      const allocations = [];

      for (const selectedId of uniqueDayIds) {
        const amount = customAllocMap[selectedId];

        if (!isValidAmount(amount)) {
          setFormError(
            `Enter a valid allocation amount for Day ${
              activeDays.find(
                (day) => Number(day.id) === Number(selectedId)
              )?.day_number ?? selectedId
            }.`
          );

          return;
        }

        allocations.push({
          shooting_day_id: Number(selectedId),
          allocated_amount: formatAmountInput(amount),
        });
      }

      const allocationTotalPaise = allocations.reduce(
        (sum, allocation) =>
          sum + toPaise(allocation.allocated_amount),
        0
      );

      if (allocationTotalPaise !== finalTotalPaise) {
        setFormError(
          `Custom allocations must equal the final shared cost. Current split: ${formatScheduleInr(
            allocationTotalPaise / 100
          )}; final total: ${formatScheduleInr(finalTotalPaise / 100)}.`
        );

        return;
      }

      payload.allocations = allocations;
    } else {
      setFormError("Select a valid allocation method.");
      return;
    }

    // =========================================
    // CREATE OR UPDATE
    // =========================================

    try {
      if (editingCost) {
        await updateMutation.mutateAsync({
          sharedCostId: editingCost.id,
          payload,
        });

        onNotify?.("Shared cost updated successfully.");
      } else {
        await createMutation.mutateAsync(payload);

        onNotify?.(
          "Shared cost allocated across shooting days."
        );
      }

      setShowForm(false);
      resetForm();
    } catch (error) {
      setFormError(
        extractApiErrorMessage(
          error,
          "Unable to save shared cost."
        )
      );
    }
  };

  // =========================================
  // DELETE SHARED COST
  // =========================================

  const requestDelete = (sharedCost) => {
    if (busy || isReadOnly) return;
    setPendingDeleteCost(sharedCost);
  };

  const handleConfirmDelete = async () => {
    if (!pendingDeleteCost || busy || isReadOnly) return;

    const targetCost = pendingDeleteCost;
    setFormError("");

    try {
      await deleteMutation.mutateAsync(targetCost.id);

      setPendingDeleteCost(null);

      onNotify?.(
        `Removed shared cost "${targetCost.title}".`
      );
    } catch (error) {
      setPendingDeleteCost(null);

      setFormError(
        extractApiErrorMessage(
          error,
          "Unable to delete shared cost."
        )
      );
    }
  };

  // =========================================
  // CLOSE FORM
  // =========================================

  const closeForm = () => {
    if (busy) return;

    setShowForm(false);
    resetForm();
  };

  // =========================================
  // RENDER
  // =========================================

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(event) => {
        if (
          event.target === event.currentTarget &&
          !busy
        ) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        {/* =====================================
            HEADER
        ====================================== */}

        <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Link2 size={18} />
            </div>

            <div>
              <h2
                id={titleId}
                className="text-base font-semibold text-foreground"
              >
                Multi-Day Shared Costs
              </h2>

              <p className="text-xs text-muted-foreground">
                Split multi-day packages across shooting days without double-counting.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        {/* =====================================
            CONTENT
        ====================================== */}

        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {/* Error */}
          {formError && (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
            >
              {formError}
            </div>
          )}

          {/* =================================
              CREATE / EDIT FORM
          ================================== */}

          {showForm ? (
            <form
              onSubmit={handleSave}
              className="space-y-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-foreground">
                  {editingCost
                    ? "Edit Shared Cost"
                    : "New Shared Cost"}
                </h3>

                <button
                  type="button"
                  disabled={busy}
                  onClick={closeForm}
                  className="text-xs font-medium text-muted-foreground hover:text-foreground disabled:opacity-50"
                >
                  Back to List
                </button>
              </div>

              {/* Title */}
              <div>
                <label
                  htmlFor="shared-cost-title"
                  className="block text-xs font-semibold text-foreground"
                >
                  Title{" "}
                  <span className="text-destructive">*</span>
                </label>

                <input
                  id="shared-cost-title"
                  type="text"
                  maxLength={200}
                  required
                  disabled={busy}
                  value={title}
                  onChange={(event) => {
                    setTitle(event.target.value);
                    setFormError("");
                  }}
                  placeholder="e.g., Camera Package / Generator / Walkie Fleet"
                  className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              {/* Pricing Method & Base Calculation */}
              <div className="space-y-3 rounded-xl border border-slate-200 bg-background/80 p-3.5 dark:border-slate-800">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-foreground">
                    Pricing Method
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {selectedPricingOption.description}
                  </span>
                </div>

                <div
                  role="tablist"
                  aria-label="Shared cost pricing method"
                  className="grid grid-cols-2 gap-1.5 sm:grid-cols-4"
                >
                  {SHARED_COST_PRICING_METHOD_OPTIONS.map((option) => {
                    const active = pricingMethod === option.value;
                    return (
                      <button
                        key={option.value}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        disabled={busy}
                        onClick={() => {
                          setPricingMethod(option.value);
                          setFormError("");
                        }}
                        className={`rounded-lg border px-2.5 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
                          active
                            ? "border-blue-600 bg-blue-600/12 text-blue-700 dark:border-blue-500 dark:bg-blue-500/20 dark:text-blue-300"
                            : "border-border bg-background text-muted-foreground hover:border-slate-400 hover:text-foreground"
                        }`}
                      >
                        {option.shortLabel}
                      </button>
                    );
                  })}
                </div>

                {pricingMethod === "TOTAL_PACKAGE" && (
                  <div>
                    <label
                      htmlFor="shared-cost-total"
                      className="block text-xs font-semibold text-foreground"
                    >
                      Base Package Amount (₹){" "}
                      <span className="text-destructive">*</span>
                    </label>

                    <input
                      id="shared-cost-total"
                      type="number"
                      step="0.01"
                      min="0"
                      required
                      disabled={busy}
                      value={baseAmount}
                      onChange={(event) => {
                        setBaseAmount(event.target.value);
                        setFormError("");
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>
                )}

                {pricingMethod === "PER_SHOOTING_DAY" && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                      <label
                        htmlFor="shared-cost-shooting-rate"
                        className="block text-xs font-semibold text-foreground"
                      >
                        Rate Per Shooting Day (₹){" "}
                        <span className="text-destructive">*</span>
                      </label>
                      <input
                        id="shared-cost-shooting-rate"
                        type="number"
                        step="0.01"
                        min="0"
                        required
                        disabled={busy}
                        value={ratePerUnit}
                        onChange={(event) => {
                          setRatePerUnit(event.target.value);
                          setFormError("");
                        }}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <span className="block text-xs font-semibold text-foreground">
                        Selected Shooting Days
                      </span>
                      <div className="mt-1 flex h-9 items-center rounded-xl border border-border bg-muted/40 px-3 text-sm font-medium tabular-nums text-foreground">
                        {selectedDayCount} {selectedDayCount === 1 ? "day" : "days"}
                      </div>
                    </div>

                    <div>
                      <span className="block text-xs font-semibold text-foreground">
                        Calculated Base Amount
                      </span>
                      <div className="mt-1 flex h-9 items-center rounded-xl border border-blue-500/25 bg-blue-500/[0.06] px-3 text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                        {formatScheduleInr(sharedPreview.baseAmount)}
                      </div>
                    </div>
                  </div>
                )}

                {pricingMethod === "PER_RENTAL_DAY" && (
                  <div className="space-y-2">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label
                          htmlFor="shared-cost-rental-days"
                          className="block text-xs font-semibold text-foreground"
                        >
                          Chargeable Rental Days{" "}
                          <span className="text-destructive">*</span>
                        </label>
                        <input
                          id="shared-cost-rental-days"
                          type="number"
                          step="0.01"
                          min="0.01"
                          max="10000"
                          required
                          disabled={busy}
                          value={chargeableDays}
                          onChange={(event) => {
                            setChargeableDays(event.target.value);
                            setFormError("");
                          }}
                          placeholder="e.g., 6 or 8.5"
                          className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="shared-cost-rental-rate"
                          className="block text-xs font-semibold text-foreground"
                        >
                          Rate Per Rental Day (₹){" "}
                          <span className="text-destructive">*</span>
                        </label>
                        <input
                          id="shared-cost-rental-rate"
                          type="number"
                          step="0.01"
                          min="0"
                          required
                          disabled={busy}
                          value={ratePerUnit}
                          onChange={(event) => {
                            setRatePerUnit(event.target.value);
                            setFormError("");
                          }}
                          className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                        />
                      </div>

                      <div>
                        <span className="block text-xs font-semibold text-foreground">
                          Calculated Base Amount
                        </span>
                        <div className="mt-1 flex h-9 items-center rounded-xl border border-blue-500/25 bg-blue-500/[0.06] px-3 text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                          {formatScheduleInr(sharedPreview.baseAmount)}
                        </div>
                      </div>
                    </div>

                    <p className="text-[11px] text-muted-foreground">
                      Includes agreed rental, off, and travel days (e.g., 0.5 + 7 + 0.5 = 8 days), independent of selected shooting days below.
                    </p>
                  </div>
                )}

                {pricingMethod === "QUANTITY_RATE" && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <div>
                      <label
                        htmlFor="shared-cost-unit"
                        className="block text-xs font-semibold text-foreground"
                      >
                        Unit (Optional)
                      </label>
                      <input
                        id="shared-cost-unit"
                        type="text"
                        maxLength={40}
                        disabled={busy}
                        value={unit}
                        onChange={(event) => {
                          setUnit(event.target.value);
                          setFormError("");
                        }}
                        placeholder="e.g., Walkies / Hrs"
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="shared-cost-quantity"
                        className="block text-xs font-semibold text-foreground"
                      >
                        Quantity{" "}
                        <span className="text-destructive">*</span>
                      </label>
                      <input
                        id="shared-cost-quantity"
                        type="number"
                        step="0.01"
                        min="0.01"
                        required
                        disabled={busy}
                        value={quantity}
                        onChange={(event) => {
                          setQuantity(event.target.value);
                          setFormError("");
                        }}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="shared-cost-qty-rate"
                        className="block text-xs font-semibold text-foreground"
                      >
                        Rate Per Unit (₹){" "}
                        <span className="text-destructive">*</span>
                      </label>
                      <input
                        id="shared-cost-qty-rate"
                        type="number"
                        step="0.01"
                        min="0"
                        required
                        disabled={busy}
                        value={ratePerUnit}
                        onChange={(event) => {
                          setRatePerUnit(event.target.value);
                          setFormError("");
                        }}
                        className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                      />
                    </div>

                    <div>
                      <span className="block text-xs font-semibold text-foreground">
                        Calculated Base Amount
                      </span>
                      <div className="mt-1 flex h-9 items-center rounded-xl border border-blue-500/25 bg-blue-500/[0.06] px-3 text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                        {formatScheduleInr(sharedPreview.baseAmount)}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Department, Subcategory and Split Method */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {/* Department */}
                <div>
                  <label
                    htmlFor="shared-cost-department"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Department{" "}
                    <span className="text-destructive">*</span>
                  </label>

                  <select
                    id="shared-cost-department"
                    disabled={busy || formDataLoading}
                    value={selectedDeptKey}
                    onChange={(event) => {
                      setSelectedDeptKey(event.target.value);
                      setSubcatTemplateId("");
                      setCustomSubcatName("");
                      setFormError("");
                    }}
                    className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">
                      {formDataLoading
                        ? "Loading departments..."
                        : "Choose department..."}
                    </option>

                    {availableDepts.map((department) => (
                      <option
                        key={department.department_key}
                        value={department.department_key}
                      >
                        {department.name}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Subcategory */}
                <div>
                  <label
                    htmlFor="shared-cost-subcategory"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Subcategory
                  </label>

                  {availableSubcatTemplates.length > 0 ? (
                    <select
                      id="shared-cost-subcategory"
                      disabled={busy}
                      value={subcatTemplateId}
                      onChange={(event) => {
                        setSubcatTemplateId(event.target.value);

                        if (event.target.value) {
                          setCustomSubcatName("");
                        }
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    >
                      <option value="">
                        Custom name below...
                      </option>

                      {availableSubcatTemplates.map(
                        (subcategory) => (
                          <option
                            key={subcategory.id}
                            value={subcategory.id}
                          >
                            {subcategory.name}
                          </option>
                        )
                      )}
                    </select>
                  ) : (
                    <input
                      id="shared-cost-subcategory"
                      type="text"
                      maxLength={150}
                      disabled={busy}
                      value={customSubcatName}
                      onChange={(event) =>
                        setCustomSubcatName(event.target.value)
                      }
                      placeholder="Shared Allocation"
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  )}
                </div>

                {/* Allocation Method */}
                <div>
                  <label
                    htmlFor="shared-cost-allocation-method"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Split Method
                  </label>

                  <select
                    id="shared-cost-allocation-method"
                    disabled={busy}
                    value={allocationMethod}
                    onChange={(event) => {
                      setAllocationMethod(event.target.value);
                      setFormError("");
                    }}
                    className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="EQUAL_SPLIT">
                      Equal Split
                    </option>

                    <option value="CUSTOM">
                      Custom Split
                    </option>
                  </select>
                </div>
              </div>

              {/* Custom Subcategory Name */}
              {availableSubcatTemplates.length > 0 &&
                !subcatTemplateId && (
                  <div>
                    <label
                      htmlFor="shared-cost-custom-subcategory"
                      className="block text-xs font-semibold text-foreground"
                    >
                      Custom Subcategory Name (Optional)
                    </label>

                    <input
                      id="shared-cost-custom-subcategory"
                      type="text"
                      maxLength={150}
                      disabled={busy}
                      value={customSubcatName}
                      onChange={(event) =>
                        setCustomSubcatName(event.target.value)
                      }
                      placeholder="Shared Allocation"
                      className="mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                    />
                  </div>
                )}

              {/* =================================
                  CUSTOM FIELDS (+₹ / −₹ / INFO)
              ================================== */}
              <div className="space-y-3 rounded-xl border border-slate-200 bg-background/80 p-3.5 dark:border-slate-800">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <SlidersHorizontal
                      size={13}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <span className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                      Custom Fields ({customFields.length})
                    </span>
                  </div>

                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setShowAddFieldForm((prev) => !prev);
                      setFormError("");
                    }}
                    className="inline-flex h-7 items-center gap-1 rounded-lg border border-blue-500/35 bg-blue-500/10 px-2.5 text-xs font-semibold text-blue-700 hover:bg-blue-600 hover:text-white disabled:opacity-50 dark:text-blue-300"
                  >
                    <Plus size={12} />
                    <span>Add Field</span>
                  </button>
                </div>

                {showAddFieldForm && (
                  <div className="space-y-2.5 rounded-xl border border-border bg-slate-50/70 p-3 dark:bg-slate-900/50">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                      <div className="sm:col-span-6">
                        <label
                          htmlFor="shared-cost-new-field-label"
                          className="block text-[11px] font-medium text-foreground"
                        >
                          Field Name <span className="text-destructive">*</span>
                        </label>
                        <input
                          id="shared-cost-new-field-label"
                          type="text"
                          maxLength={60}
                          disabled={busy}
                          value={newFieldLabel}
                          onChange={(e) => {
                            setNewFieldLabel(e.target.value);
                            setFormError("");
                          }}
                          placeholder="e.g., Transport Charges / Discount"
                          className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                        />
                      </div>

                      <div className="sm:col-span-4">
                        <label
                          htmlFor="shared-cost-new-field-effect"
                          className="block text-[11px] font-medium text-foreground"
                        >
                          Effect
                        </label>
                        <select
                          id="shared-cost-new-field-effect"
                          disabled={busy}
                          value={newFieldEffect}
                          onChange={(e) => setNewFieldEffect(e.target.value)}
                          className="mt-1 h-8 w-full rounded-lg border border-input bg-background px-2 text-xs text-foreground outline-none focus:border-blue-600"
                        >
                          {CUSTOM_FIELD_EFFECT_OPTIONS.map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="flex items-end sm:col-span-2">
                        <button
                          type="button"
                          disabled={busy || !newFieldLabel.trim()}
                          onClick={() => handleAddCustomField()}
                          className="inline-flex h-8 w-full items-center justify-center rounded-lg bg-blue-600 px-3 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                        >
                          Save
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] text-muted-foreground">
                        Quick add:
                      </span>
                      {SHARED_COST_FIELD_SUGGESTIONS.filter(
                        (s) =>
                          !customFields.some(
                            (cf) =>
                              String(cf.label || "").trim().toLowerCase() ===
                              s.label.toLowerCase()
                          )
                      ).map((suggestion) => (
                        <button
                          key={suggestion.label}
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handleAddCustomField(
                              suggestion.label,
                              suggestion.effect
                            )
                          }
                          className="rounded-md border border-border bg-background px-2 py-0.5 text-[11px] font-medium text-foreground hover:border-blue-500/40 hover:text-blue-600 dark:hover:text-blue-400"
                        >
                          + {suggestion.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {customFields.length > 0 ? (
                  <div
                    className={`grid grid-cols-1 gap-3 ${
                      customFields.length === 1 ? "" : "sm:grid-cols-2"
                    }`}
                  >
                    {customFields.map((field) => {
                      const isNumeric =
                        field.effect === "ADDITIVE" ||
                        field.effect === "DEDUCTION";
                      return (
                        <div key={field.key}>
                          <div className="flex items-center justify-between gap-2">
                            <label
                              htmlFor={`shared-cf-${field.key}`}
                              className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-foreground"
                            >
                              <span className="truncate">{field.label}</span>
                              <span className="shrink-0 rounded border border-border/70 bg-muted/50 px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                                {field.effect === "DEDUCTION"
                                  ? "− ₹"
                                  : field.effect === "INFO"
                                    ? "Detail"
                                    : "+ ₹"}
                              </span>
                            </label>

                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleRemoveCustomField(field.key)}
                              aria-label={`Remove custom field ${field.label}`}
                              title="Remove field"
                              className="flex h-6 w-6 shrink-0 items-center justify-center rounded text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>

                          <input
                            id={`shared-cf-${field.key}`}
                            type={isNumeric ? "number" : "text"}
                            step={isNumeric ? "0.01" : undefined}
                            min={isNumeric ? "0" : undefined}
                            maxLength={isNumeric ? undefined : 120}
                            disabled={busy}
                            value={customFieldValues[field.key] ?? ""}
                            onChange={(e) =>
                              handleCustomFieldValueChange(
                                field.key,
                                e.target.value
                              )
                            }
                            placeholder={isNumeric ? "0.00" : "Optional detail"}
                            className={`mt-1 h-9 w-full rounded-xl border bg-background px-3 text-xs tabular-nums text-foreground outline-none focus:ring-2 ${
                              field.effect === "DEDUCTION" &&
                              sharedPreview.isNegativeTotal
                                ? "border-destructive focus:border-destructive focus:ring-destructive/20"
                                : "border-input focus:border-blue-600 focus:ring-blue-600/20"
                            }`}
                          />
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Add additive charges (e.g., Transport), deductions (e.g., Discount), or informational notes before splitting across shooting days.
                  </p>
                )}
              </div>

              {/* =================================
                  LIVE FINANCIAL PREVIEW
              ================================== */}
              <div
                className={`space-y-1.5 rounded-xl border px-4 py-3 text-xs ${
                  sharedPreview.isNegativeTotal
                    ? "border-destructive/40 bg-destructive/10"
                    : "border-blue-500/20 bg-blue-500/[0.06]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-foreground">
                      Final Shared Cost Preview
                    </p>
                    <p className="mt-0.5 tabular-nums text-muted-foreground">
                      Base {formatScheduleInr(sharedPreview.baseAmount)}
                      {sharedPreview.additionsTotal > 0
                        ? ` + Additions ${formatScheduleInr(sharedPreview.additionsTotal)}`
                        : ""}
                      {sharedPreview.deductionsTotal > 0
                        ? ` − Deductions ${formatScheduleInr(sharedPreview.deductionsTotal)}`
                        : ""}
                    </p>
                  </div>

                  <span
                    className={`text-lg font-bold tabular-nums ${
                      sharedPreview.isNegativeTotal
                        ? "text-destructive"
                        : "text-blue-700 dark:text-blue-300"
                    }`}
                  >
                    {formatScheduleInr(sharedPreview.finalAmount)}
                  </span>
                </div>

                {sharedPreview.isNegativeTotal && sharedPreview.validationError && (
                  <p role="alert" className="font-medium text-destructive">
                    {sharedPreview.validationError} (Max allowed deduction:{" "}
                    {formatScheduleInr(sharedPreview.maxAllowedDeduction)})
                  </p>
                )}
              </div>

              {/* =================================
                  SHOOTING DAY ALLOCATIONS
              ================================== */}

              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-semibold text-foreground">
                    Allocated Shooting Days
                  </label>

                  {allocationMethod === "CUSTOM" && (
                    <span
                      className={`text-xs font-medium tabular-nums ${
                        customAllocMatchesTotal
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-amber-600 dark:text-amber-400"
                      }`}
                    >
                      Split Sum:{" "}
                      {formatScheduleInr(
                        customAllocSumPaise / 100
                      )}{" "}
                      / {formatScheduleInr(sharedPreview.finalAmount)}
                    </span>
                  )}
                </div>

                {activeDays.length === 0 ? (
                  <div className="mt-2 rounded-lg border border-dashed border-border p-4 text-center text-xs text-muted-foreground">
                    No eligible shooting days are available.
                  </div>
                ) : (
                  <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {activeDays.map((shootingDay) => {
                      const numericId = Number(shootingDay.id);

                      const checked =
                        selectedDayIds.includes(numericId);

                      return (
                        <div
                          key={shootingDay.id}
                          className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2 text-xs"
                        >
                          <label className="flex cursor-pointer items-center gap-2">
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={busy}
                              onChange={() =>
                                toggleDaySelection(numericId)
                              }
                              className="h-3.5 w-3.5 accent-blue-600"
                            />

                            <span className="font-medium text-foreground">
                              Day {shootingDay.day_number}
                            </span>

                            {shootingDay.status === "COMPLETED" && (
                              <span className="text-[10px] text-muted-foreground">
                                Completed
                              </span>
                            )}
                          </label>

                          {checked &&
                            allocationMethod === "CUSTOM" && (
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                aria-label={`Allocation amount for Day ${shootingDay.day_number}`}
                                disabled={busy}
                                value={
                                  customAllocMap[numericId] ?? ""
                                }
                                onChange={(event) => {
                                  setCustomAllocMap((previous) => ({
                                    ...previous,
                                    [numericId]: event.target.value,
                                  }));

                                  setFormError("");
                                }}
                                placeholder="0.00"
                                className="h-7 w-28 rounded border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                              />
                            )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {allocationMethod === "EQUAL_SPLIT" && (
                  <p className="mt-2 text-[11px] text-muted-foreground">
                    The backend distributes the final shared cost ({formatScheduleInr(sharedPreview.finalAmount)}) across the selected days, including any paise remainder.
                  </p>
                )}

                {allocationMethod === "CUSTOM" && (
                  <p className="mt-2 text-[11px] text-muted-foreground">
                    Enter an amount for every selected day. The allocation total must exactly match the final shared cost ({formatScheduleInr(sharedPreview.finalAmount)}).
                  </p>
                )}
              </div>

              {/* Notes */}
              <div>
                <label
                  htmlFor="shared-cost-notes"
                  className="block text-xs font-semibold text-foreground"
                >
                  Notes (Optional)
                </label>

                <textarea
                  id="shared-cost-notes"
                  rows={2}
                  disabled={busy}
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                  className="mt-1 w-full resize-y rounded-xl border border-input bg-background px-3 py-2 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              {/* Form Actions */}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={closeForm}
                  className="inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground hover:bg-accent disabled:opacity-50"
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  disabled={
                    busy ||
                    isReadOnly ||
                    formDataLoading ||
                    activeDays.length === 0 ||
                    sharedPreview.isNegativeTotal
                  }
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-4 text-xs font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {busy && (
                    <Loader2
                      size={13}
                      className="animate-spin"
                    />
                  )}

                  <span>
                    {editingCost
                      ? "Update Shared Cost"
                      : "Save Shared Cost"}
                  </span>
                </button>
              </div>
            </form>
          ) : (
            <>
              {/* =================================
                  LIST HEADER
              ================================== */}

              <div className="flex items-center justify-between">
                <p className="text-xs text-muted-foreground">
                  {sharedCosts.length} shared cost(s) in this schedule
                </p>

                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={openCreateForm}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 text-xs font-semibold text-white hover:bg-blue-700"
                  >
                    <Plus size={14} />
                    <span>Add Shared Cost</span>
                  </button>
                )}
              </div>

              {/* =================================
                  LIST STATES
              ================================== */}

              {isLoading ? (
                <div className="h-32 animate-pulse rounded-xl bg-muted/50" />
              ) : sharedCostsError ? (
                <div className="rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
                  <p>Unable to load shared costs.</p>

                  <button
                    type="button"
                    onClick={() => refetchSharedCosts()}
                    className="mt-2 text-xs font-semibold underline"
                  >
                    Try again
                  </button>
                </div>
              ) : sharedCosts.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                  No shared costs created for this schedule yet.
                </div>
              ) : (
                <div className="space-y-3">
                  {sharedCosts.map((sharedCost) => (
                    <div
                      key={sharedCost.id}
                      className="rounded-xl border border-slate-200/90 bg-background p-4 dark:border-slate-800"
                    >
                      {/* Cost Header */}
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h4 className="font-semibold text-foreground">
                              {sharedCost.title}
                            </h4>
                            <span className="rounded-md border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[10px] font-semibold text-blue-700 dark:text-blue-300">
                              {formatSharedCostPricingSummary(sharedCost)}
                            </span>
                          </div>

                          <p className="text-xs text-muted-foreground">
                            {sharedCost.department_name} ›{" "}
                            {sharedCost.subcategory_name} •{" "}
                            {sharedCost.allocation_method ===
                            "EQUAL_SPLIT"
                              ? "Equal Split"
                              : "Custom Split"}
                          </p>
                        </div>

                        <div className="flex items-center gap-2">
                          <span className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                            {formatScheduleInr(
                              sharedCost.total_amount
                            )}
                          </span>

                          {!isReadOnly && (
                            <>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() =>
                                  openEditForm(sharedCost)
                                }
                                aria-label={`Edit ${sharedCost.title}`}
                                className="flex h-7 w-7 items-center justify-center rounded-lg border border-border text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
                              >
                                <Pencil size={13} />
                              </button>

                              <button
                                type="button"
                                disabled={busy}
                                onClick={() =>
                                  requestDelete(sharedCost)
                                }
                                aria-label={`Delete ${sharedCost.title}`}
                                className="flex h-7 w-7 items-center justify-center rounded-lg border border-border text-destructive hover:bg-destructive/10 disabled:opacity-50"
                              >
                                {deleteMutation.isPending &&
                                deleteMutation.variables ===
                                  sharedCost.id ? (
                                  <Loader2
                                    size={13}
                                    className="animate-spin"
                                  />
                                ) : (
                                  <Trash2 size={13} />
                                )}
                              </button>
                            </>
                          )}
                        </div>
                      </div>

                      {/* Breakdown & Custom Fields Summary (when present) */}
                      {(Number(sharedCost.additions_total || 0) > 0 ||
                        Number(sharedCost.deductions_total || 0) > 0 ||
                        (sharedCost.custom_fields || []).length > 0) && (
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                          <span className="tabular-nums">
                            Base {formatScheduleInr(sharedCost.base_amount ?? sharedCost.total_amount)}
                            {Number(sharedCost.additions_total || 0) > 0
                              ? ` + Additions ${formatScheduleInr(sharedCost.additions_total)}`
                              : ""}
                            {Number(sharedCost.deductions_total || 0) > 0
                              ? ` − Deductions ${formatScheduleInr(sharedCost.deductions_total)}`
                              : ""}
                          </span>
                          {(sharedCost.custom_fields || []).map((cf) => {
                            const rawVal = sharedCost.custom_field_values?.[cf.key];
                            if (rawVal === undefined || rawVal === null || rawVal === "") {
                              return null;
                            }
                            return (
                              <span
                                key={cf.key}
                                className="rounded border border-border bg-muted/40 px-2 py-0.5 text-[10px] text-foreground"
                              >
                                {cf.label}:{" "}
                                {cf.effect === "INFO"
                                  ? rawVal
                                  : formatScheduleInr(rawVal)}
                              </span>
                            );
                          })}
                        </div>
                      )}

                      {/* Allocations */}
                      <div className="mt-2.5 flex flex-wrap gap-2">
                        {(sharedCost.allocations || []).map(
                          (allocation) => (
                            <span
                              key={allocation.id}
                              className="rounded-lg border border-border bg-muted/50 px-2.5 py-1 text-xs tabular-nums"
                            >
                              Day {allocation.day_number}:{" "}
                              <strong>
                                {formatScheduleInr(
                                  allocation.allocated_amount
                                )}
                              </strong>
                            </span>
                          )
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          {/* Department / Library query errors */}
          {(departmentsError || libraryError) && showForm && (
            <div
              role="alert"
              className="rounded-xl border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300"
            >
              Some department or subcategory options could not be loaded. Please retry before saving.
            </div>
          )}
        </div>

        {/* =====================================
            FOOTER
        ====================================== */}

        <div className="flex justify-end border-t border-border px-6 py-3.5">
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-50"
          >
            Close
          </button>
        </div>
      </div>

      <ScheduleDeleteConfirmModal
        isOpen={Boolean(pendingDeleteCost)}
        title={`Delete "${pendingDeleteCost?.title || ""}"?`}
        subtitle={
          pendingDeleteCost
            ? `Multi-day shared cost • ${formatScheduleInr(
                pendingDeleteCost.total_amount
              )}`
            : ""
        }
        description={`Are you sure you want to delete "${pendingDeleteCost?.title || ""}"? This will remove its allocations from all linked shooting days.`}
        confirmLabel="Delete Shared Cost"
        isProcessing={deleteMutation.isPending}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleteMutation.isPending) {
            setPendingDeleteCost(null);
          }
        }}
      />
    </div>
  );
}

// =========================================
// MODAL WRAPPER
// =========================================

export default function SharedCostsModal({
  isOpen,
  ...props
}) {
  if (!isOpen) return null;

  return (
    <SharedCostsModalInner
      key={`shared-costs-${props.scheduleId}`}
      {...props}
    />
  );
}