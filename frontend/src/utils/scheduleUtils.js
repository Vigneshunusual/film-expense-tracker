export const SCHEDULE_STATUS_META = {
  DRAFT: {
    label: "Draft",
    badgeClass: "border-border bg-muted text-muted-foreground",
  },
  PLANNED: {
    label: "Planned",
    badgeClass:
      "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  },
  ACTIVE: {
    label: "Active",
    badgeClass:
      "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  },
  COMPLETED: {
    label: "Completed",
    badgeClass:
      "border-slate-500/25 bg-slate-500/12 text-slate-700 dark:text-slate-300",
  },
};

export function getScheduleStatusMeta(status) {
  return (
    SCHEDULE_STATUS_META[status] || {
      label: status || "Unknown",
      badgeClass: "border-border bg-muted text-foreground",
    }
  );
}

export const SHOOTING_DAY_STATUS_META = {
  PLANNED: {
    label: "Planned",
    badgeClass:
      "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  },
  IN_PROGRESS: {
    label: "In Progress",
    badgeClass:
      "border-sky-500/25 bg-sky-500/12 text-sky-700 dark:text-sky-300",
  },
  COMPLETED: {
    label: "Completed",
    badgeClass:
      "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  },
  CANCELLED: {
    label: "Cancelled",
    badgeClass:
      "border-amber-500/30 bg-amber-500/12 text-amber-700 dark:text-amber-300",
  },
};

export function getShootingDayStatusMeta(status) {
  return (
    SHOOTING_DAY_STATUS_META[status] || {
      label: status || "Unknown",
      badgeClass: "border-border bg-muted text-foreground",
    }
  );
}

// =========================================
// SCREEN 4 — ESTIMATE CALCULATION OPTIONS
// =========================================

export const CALCULATION_MODE_OPTIONS = [
  {
    value: "FIXED",
    label: "Fixed Amount",
    shortLabel: "Fixed",
    defaultUnit: "",
  },
  {
    value: "QUANTITY_RATE",
    label: "Quantity × Rate",
    shortLabel: "Qty × Rate",
    defaultUnit: "units",
  },
  {
    value: "DAYS_RATE",
    label: "Days × Rate",
    shortLabel: "Days × Rate",
    defaultUnit: "days",
  },
  {
    value: "HOURS_RATE",
    label: "Hours × Rate",
    shortLabel: "Hours × Rate",
    defaultUnit: "hours",
  },
  {
    value: "CALL_SHEET_RATE",
    label: "Call Sheet × Rate",
    shortLabel: "Call Sheet × Rate",
    defaultUnit: "call sheets",
  },
  {
    value: "MULTI_COMPONENT",
    label: "Multi-Component",
    shortLabel: "Multi-Component",
    defaultUnit: "",
  },
];

export const BASE_MODE_OPTIONS = CALCULATION_MODE_OPTIONS.filter(
  (mode) => mode.value !== "MULTI_COMPONENT"
);

export const STANDARD_CALCULATION_MODE_OPTIONS = CALCULATION_MODE_OPTIONS.filter(
  (mode) =>
    ["FIXED", "QUANTITY_RATE", "DAYS_RATE", "HOURS_RATE"].includes(mode.value)
);

export const SUBCATEGORY_LAYOUT_OPTIONS = [
  {
    value: "HIRE",
    label: "Hire",
    description: "Equipment & rentals (Unit, Quantity, Rate)",
  },
  {
    value: "BATTA",
    label: "Batta",
    description: "Crew & artist allowances (Call Sheets, Rate, Conveyance)",
  },
  {
    value: "STANDARD",
    label: "Standard",
    description: "General expenses (Fixed, Qty × Rate, Days × Rate, Hours × Rate)",
  },
];

export const COMPONENT_TYPE_OPTIONS = [
  { value: "CONVEYANCE", label: "Conveyance" },
  { value: "BREAKFAST", label: "Breakfast" },
  { value: "LUNCH", label: "Lunch" },
  { value: "DINNER", label: "Dinner" },
  { value: "COFFEE_TEA", label: "Coffee & Tea" },
  { value: "SNACKS", label: "Snacks" },
  { value: "ALLOWANCE", label: "Allowance" },
  { value: "BATTA", label: "Batta" },
  { value: "BASE_ADJUSTMENT", label: "Base Adjustment" },
  { value: "OTHER", label: "Other" },
];

export const CUSTOM_FIELD_EFFECT_OPTIONS = [
  {
    value: "ADDITIVE",
    label: "Add to Total (₹)",
    shortLabel: "+ ₹",
  },
  {
    value: "DEDUCTION",
    label: "Subtract Discount (₹)",
    shortLabel: "− ₹",
  },
  {
    value: "INFO",
    label: "Detail / Note (No ₹ change)",
    shortLabel: "Detail",
  },
];

export const BATTA_STANDARD_ALLOWANCES = [
  {
    key: "conveyance",
    component_type: "CONVEYANCE",
    label: "Conveyance",
    shortHeader: "Conveyance (₹)",
  },
];

export function detectSubcategoryLayout(subcategory) {
  if (!subcategory) return "STANDARD";
  if (
    subcategory.effective_layout === "HIRE" ||
    subcategory.effective_layout === "BATTA" ||
    subcategory.effective_layout === "STANDARD"
  ) {
    return subcategory.effective_layout;
  }
  if (
    subcategory.layout_type === "HIRE" ||
    subcategory.layout_type === "BATTA" ||
    subcategory.layout_type === "STANDARD"
  ) {
    return subcategory.layout_type;
  }
  const nameLower = String(subcategory.name || "").trim().toLowerCase();
  const codeLower = String(subcategory.code || "").trim().toLowerCase();
  if (nameLower.includes("batta") || codeLower.includes("batta")) {
    return "BATTA";
  }
  if (
    nameLower.includes("hire") ||
    codeLower.includes("hire") ||
    nameLower.includes("rental") ||
    codeLower.includes("rental")
  ) {
    return "HIRE";
  }
  return "STANDARD";
}

export function extractBattaAllowances(components = []) {
  const list = Array.isArray(components) ? components : [];
  const matchedIndices = new Set();

  const findMatch = (type, aliases) => {
    const idx = list.findIndex((comp, i) => {
      if (matchedIndices.has(i)) return false;
      const compType = String(comp?.component_type || "").toUpperCase();
      const compLabel = String(comp?.label || "").trim().toLowerCase();
      return (
        compType === type ||
        aliases.some((alias) => compLabel === alias || compLabel.includes(alias))
      );
    });
    if (idx === -1) return "0";
    matchedIndices.add(idx);
    const num = Number(list[idx]?.amount || 0);
    return Number.isFinite(num) ? String(num) : "0";
  };

  const conveyance = findMatch("CONVEYANCE", ["conveyance"]);

  // Preserve any non-zero additional/legacy allowance components without forcing removed BF/L/DIN fields
  const extraComponents = list.filter((comp, i) => {
    if (matchedIndices.has(i)) return false;
    const amt = Number(comp?.amount || 0);
    return Number.isFinite(amt) && amt > 0;
  });

  return {
    conveyance,
    extraComponents,
  };
}

export function buildBattaComponentsPayload({
  conveyance = 0,
  extraComponents = [],
}) {
  const normalizeAmount = (value) => {
    const parsed = Number(value || 0);
    if (!Number.isFinite(parsed) || parsed < 0) return "0.00";
    return parsed.toFixed(2);
  };

  const standard = [
    {
      component_type: "CONVEYANCE",
      label: "Conveyance",
      amount: normalizeAmount(conveyance),
      sort_order: 10,
    },
  ];

  const extras = (Array.isArray(extraComponents) ? extraComponents : []).map(
    (comp, index) => ({
      component_type: comp?.component_type || "OTHER",
      label: String(comp?.label || "Allowance").trim() || "Allowance",
      amount: normalizeAmount(comp?.amount),
      sort_order: (index + 2) * 10,
    })
  );

  return [...standard, ...extras];
}

export function getCalculationModeLabel(mode) {
  const found = CALCULATION_MODE_OPTIONS.find(
    (option) => option.value === mode
  );

  return found ? found.shortLabel : mode || "Fixed";
}

/**
 * Compute client-side preview total in rupees.
 *
 * The backend remains authoritative for all financial calculations.
 *
 * MULTI_COMPONENT:
 * estimatedAmount = baseAmount + componentsTotal
 */
export function computeEstimateItemPreview({
  calculationMode,
  baseMode = "FIXED",
  quantity = 0,
  rate = 0,
  fixedAmount = 0,
  components = [],
  customFields = [],
  customFieldValues = {},
}) {
  const effectiveMode =
    calculationMode === "MULTI_COMPONENT"
      ? baseMode
      : calculationMode;

  let baseAmount;

  if (effectiveMode === "FIXED") {
    baseAmount = Number(fixedAmount || 0);
  } else {
    baseAmount = Number(quantity || 0) * Number(rate || 0);
  }

  if (!Number.isFinite(baseAmount) || baseAmount < 0) {
    baseAmount = 0;
  }

  const componentsTotal =
    calculationMode === "MULTI_COMPONENT"
      ? (Array.isArray(components) ? components : []).reduce(
          (sum, component) => {
            const value = Number(component?.amount || 0);

            return (
              sum +
              (!Number.isFinite(value) || value < 0 ? 0 : value)
            );
          },
          0
        )
      : 0;

  let customAdditions = 0;
  let customDeductions = 0;
  if (Array.isArray(customFields) && customFieldValues && typeof customFieldValues === "object") {
    for (const field of customFields) {
      if (!field?.key) continue;
      if (field.effect !== "ADDITIVE" && field.effect !== "DEDUCTION") continue;
      const numeric = Number(customFieldValues[field.key] || 0);
      if (!Number.isFinite(numeric) || numeric < 0) continue;
      if (field.effect === "DEDUCTION") {
        customDeductions += numeric;
      } else {
        customAdditions += numeric;
      }
    }
  }

  const round2 = (value) => {
    const rounded = Math.round((value + Number.EPSILON) * 100) / 100;
    return Object.is(rounded, -0) ? 0 : rounded;
  };

  const roundedBaseAmount = round2(baseAmount);
  const roundedComponentsTotal = round2(componentsTotal);
  const roundedCustomAdditions = round2(customAdditions);
  const roundedCustomDeductions = round2(customDeductions);
  const roundedCustomFieldsDelta = round2(
    roundedCustomAdditions - roundedCustomDeductions
  );

  const maxAllowedDeduction = round2(
    roundedBaseAmount + roundedComponentsTotal + roundedCustomAdditions
  );
  const rawEstimated = round2(
    roundedBaseAmount + roundedComponentsTotal + roundedCustomFieldsDelta
  );
  const isNegativeTotal = rawEstimated < 0;

  let validationError = null;
  if (isNegativeTotal) {
    if (calculationMode === "MULTI_COMPONENT") {
      validationError =
        roundedCustomAdditions > 0
          ? "Custom field discounts cannot exceed the base amount, allowances, and additions."
          : "Custom field discounts cannot exceed the base amount and allowances.";
    } else {
      validationError =
        roundedCustomAdditions > 0
          ? "Custom field discounts cannot exceed the base estimate amount and additions."
          : "Custom field discounts cannot exceed the base estimate amount.";
    }
  }

  return {
    baseAmount: roundedBaseAmount,
    componentsTotal: roundedComponentsTotal,
    customAdditions: roundedCustomAdditions,
    customDeductions: roundedCustomDeductions,
    customFieldsDelta: roundedCustomFieldsDelta,
    maxAllowedDeduction,
    estimatedAmount: rawEstimated,
    isNegativeTotal,
    validationError,
  };
}

export const SHARED_COST_PRICING_METHOD_OPTIONS = [
  {
    value: "TOTAL_PACKAGE",
    label: "Total Package Amount",
    shortLabel: "Package",
    description: "Enter one complete package amount across the selected days.",
  },
  {
    value: "PER_SHOOTING_DAY",
    label: "Per Shooting Day",
    shortLabel: "Per Shooting Day",
    description: "Daily rate × count of selected active shooting days.",
  },
  {
    value: "PER_RENTAL_DAY",
    label: "Per Rental Day",
    shortLabel: "Per Rental Day",
    description: "Rental day rate × actual chargeable rental/travel days.",
  },
  {
    value: "QUANTITY_RATE",
    label: "Quantity × Rate",
    shortLabel: "Qty × Rate",
    description: "Number of units (e.g., walkies, generators, hours) × rate.",
  },
];

export function formatSharedCostPricingSummary(sharedCost) {
  const method = sharedCost?.pricing_method || "TOTAL_PACKAGE";
  if (method === "PER_SHOOTING_DAY") {
    const rate = sharedCost?.rate_per_unit;
    const count = Array.isArray(sharedCost?.allocations)
      ? sharedCost.allocations.length
      : 0;
    if (rate != null && count > 0) {
      return `${formatScheduleInr(rate)} × ${count} shooting ${count === 1 ? "day" : "days"}`;
    }
    return "Per Shooting Day";
  }
  if (method === "PER_RENTAL_DAY") {
    const rate = sharedCost?.rate_per_unit;
    const days = sharedCost?.chargeable_days;
    if (rate != null && days != null) {
      const numDays = Number(days);
      const dayLabel = Number.isInteger(numDays) ? String(numDays) : String(days);
      return `${dayLabel} rental ${numDays === 1 ? "day" : "days"} × ${formatScheduleInr(rate)}`;
    }
    return "Per Rental Day";
  }
  if (method === "QUANTITY_RATE") {
    const qty = sharedCost?.quantity;
    const rate = sharedCost?.rate_per_unit;
    const unit = (sharedCost?.unit || "").trim();
    if (qty != null && rate != null) {
      const numQty = Number(qty);
      const qtyLabel = Number.isInteger(numQty) ? String(numQty) : String(qty);
      return `${qtyLabel}${unit ? ` ${unit}` : " units"} × ${formatScheduleInr(rate)}`;
    }
    return "Quantity × Rate";
  }
  return "Total Package";
}

/**
 * Compute client-side preview for a Multi-Day Shared Cost with 4 pricing methods and custom fields.
 * Backend remains authoritative for final calculation and allocation slicing.
 */
export function computeSharedCostPreview({
  pricingMethod = "TOTAL_PACKAGE",
  baseAmount = 0,
  ratePerUnit = 0,
  selectedShootingDaysCount = 0,
  chargeableDays = 0,
  quantity = 0,
  customFields = [],
  customFieldValues = {},
}) {
  const toNonNeg = (value) => {
    const parsed = Number(value || 0);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  };

  let effectiveBase;
  if (pricingMethod === "PER_SHOOTING_DAY") {
    const safeRate = toNonNeg(ratePerUnit);
    const safeDays = Math.max(
      0,
      Math.trunc(Number(selectedShootingDaysCount) || 0)
    );
    effectiveBase = safeRate * safeDays;
  } else if (pricingMethod === "PER_RENTAL_DAY") {
    effectiveBase = toNonNeg(ratePerUnit) * toNonNeg(chargeableDays);
  } else if (pricingMethod === "QUANTITY_RATE") {
    effectiveBase = toNonNeg(quantity) * toNonNeg(ratePerUnit);
  } else {
    effectiveBase = toNonNeg(baseAmount);
  }

  effectiveBase = Math.round((effectiveBase + Number.EPSILON) * 100) / 100;

  const result = computeEstimateItemPreview({
    calculationMode: "FIXED",
    fixedAmount: effectiveBase,
    customFields,
    customFieldValues,
  });

  return {
    pricingMethod,
    baseAmount: result.baseAmount,
    additionsTotal: result.customAdditions,
    deductionsTotal: result.customDeductions,
    finalAmount: result.estimatedAmount,
    maxAllowedDeduction: result.maxAllowedDeduction,
    isNegativeTotal: result.isNegativeTotal,
    validationError: result.isNegativeTotal
      ? "Custom field discounts cannot exceed the shared cost base amount and additions."
      : null,
  };
}

// =========================================
// EXISTING DATE UTILITIES — PRESERVED
// =========================================

function parseScheduleDate(dateString) {
  if (
    typeof dateString !== "string" ||
    !/^\d{4}-\d{2}-\d{2}$/.test(dateString)
  ) {
    return null;
  }

  const [year, month, day] = dateString.split("-").map(Number);

  const date = new Date(year, month - 1, day);

  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }

  return date;
}

/**
 * Format decimal/numeric rupee amount in Indian numbering format.
 */
export function formatScheduleInr(value, fallback = "₹0") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  const numericValue = Number(value);

  if (!Number.isFinite(numericValue)) {
    return fallback;
  }

  return numericValue.toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
}

/**
 * Format ISO YYYY-MM-DD date safely.
 */
export function formatScheduleDate(dateString, fallback = "Not set") {
  const date = parseScheduleDate(dateString);

  if (!date) {
    return fallback;
  }

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

/**
 * Format ISO YYYY-MM-DD date with weekday.
 * Example: 10 Jan 2027 (Sun)
 */
export function formatScheduleDateWithWeekday(
  dateString,
  fallback = "Date not scheduled"
) {
  const date = parseScheduleDate(dateString);

  if (!date) {
    return fallback;
  }

  const formatted = date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const weekday = date.toLocaleDateString("en-IN", {
    weekday: "short",
  });

  return `${formatted} (${weekday})`;
}

/**
 * Format schedule start-to-end date range.
 */
export function formatScheduleDateRange(startDate, endDate) {
  if (!startDate && !endDate) {
    return "Dates not scheduled";
  }

  if (startDate && endDate) {
    return `${formatScheduleDate(startDate)} – ${formatScheduleDate(endDate)}`;
  }

  if (startDate) {
    return `Starts ${formatScheduleDate(startDate)}`;
  }

  return `Ends ${formatScheduleDate(endDate)}`;
}