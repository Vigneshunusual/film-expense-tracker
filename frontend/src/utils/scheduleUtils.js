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

  const roundedBaseAmount =
    Math.round((baseAmount + Number.EPSILON) * 100) / 100;

  const roundedComponentsTotal =
    Math.round((componentsTotal + Number.EPSILON) * 100) / 100;

  return {
    baseAmount: roundedBaseAmount,
    componentsTotal: roundedComponentsTotal,
    estimatedAmount:
      Math.round(
        (roundedBaseAmount + roundedComponentsTotal + Number.EPSILON) *
          100
      ) / 100,
  };
}

// =========================================
// PHASE 1 / 1B — PERIOD & ONE-TIME COST OPTIONS
// =========================================

export const PERIOD_TYPE_OPTIONS = [
  {
    value: "FIXED_SUBSCRIPTION",
    label: "Fixed Subscription",
    badgeClass:
      "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  },
  {
    value: "MONTHLY_SUBSCRIPTION",
    label: "Monthly Subscription",
    badgeClass:
      "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  },
  {
    value: "ANNUAL_SUBSCRIPTION",
    label: "Annual Subscription",
    badgeClass:
      "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  },
  {
    value: "ONE_TIME_LICENCE",
    label: "One-Time Licence",
    badgeClass:
      "border-amber-500/25 bg-amber-500/12 text-amber-700 dark:text-amber-300",
  },
  {
    value: "DATE_RANGE_RENTAL",
    label: "Date-Range Rental",
    badgeClass:
      "border-sky-500/25 bg-sky-500/12 text-sky-700 dark:text-sky-300",
  },
  {
    value: "NEGOTIATED_PACKAGE",
    label: "Negotiated Package",
    badgeClass:
      "border-slate-500/25 bg-slate-500/12 text-slate-700 dark:text-slate-300",
  },
  {
    value: "ENGAGEMENT_PERIOD",
    label: "Artist / Crew Engagement",
    badgeClass:
      "border-cyan-500/25 bg-cyan-500/12 text-cyan-700 dark:text-cyan-300",
  },
  {
    value: "FLAT_RETAINER",
    label: "Flat Project / Retainer",
    badgeClass:
      "border-slate-500/25 bg-slate-500/12 text-slate-700 dark:text-slate-300",
  },
  {
    value: "OTHER",
    label: "Other Production Cost",
    badgeClass: "border-border bg-muted text-muted-foreground",
  },
];

export function getPeriodTypeMeta(periodType) {
  return (
    PERIOD_TYPE_OPTIONS.find((item) => item.value === periodType) || {
      value: periodType,
      label: periodType || "Period Cost",
      badgeClass: "border-border bg-muted text-foreground",
    }
  );
}

export const CHARGEABLE_DAY_RULE_OPTIONS = [
  {
    value: "MANUAL",
    label: "Manual / Agreed Quantity",
    shortLabel: "Manual Qty",
    defaultOutward: null,
    defaultReturn: null,
  },
  {
    value: "HALF_TRAVEL_DAYS",
    label: "Outward (0.5) + Engagement + Return (0.5)",
    shortLabel: "0.5 + Days + 0.5",
    defaultOutward: "0.50",
    defaultReturn: "0.50",
  },
  {
    value: "FULL_TRAVEL_DAYS",
    label: "Outward (1.0) + Engagement + Return (1.0)",
    shortLabel: "1.0 + Days + 1.0",
    defaultOutward: "1.00",
    defaultReturn: "1.00",
  },
  {
    value: "CUSTOM_TRAVEL_DAYS",
    label: "Custom Travel + Engagement Days",
    shortLabel: "Custom Travel",
    defaultOutward: "0.00",
    defaultReturn: "0.00",
  },
];

export function getChargeableDayRuleLabel(rule) {
  return (
    CHARGEABLE_DAY_RULE_OPTIONS.find((item) => item.value === rule)?.label ||
    rule ||
    "Manual"
  );
}

export function computeInclusiveDays(startDate, endDate) {
  const start = parseScheduleDate(startDate);
  const end = parseScheduleDate(endDate);
  if (!start || !end || end < start) return null;
  const msPerDay = 24 * 60 * 60 * 1000;
  return Math.round((end.getTime() - start.getTime()) / msPerDay) + 1;
}

export function computePeriodCostPreview({
  calculationMode,
  baseMode = "FIXED",
  chargeableDayRule = "MANUAL",
  isManualQuantityOverride = false,
  periodStartDate = "",
  periodEndDate = "",
  engagementDays = "",
  outwardTravelDays = "",
  returnTravelDays = "",
  quantity = 0,
  rate = 0,
  fixedAmount = 0,
  holdDays = 0,
  holdRate = 0,
  extensionAmount = 0,
  components = [],
}) {
  const effectiveMode =
    calculationMode === "MULTI_COMPONENT" ? baseMode : calculationMode;
  const isRateMode = effectiveMode !== "FIXED";

  const ruleMeta = CHARGEABLE_DAY_RULE_OPTIONS.find(
    (opt) => opt.value === chargeableDayRule
  );

  const resolvedOutward =
    outwardTravelDays !== "" && outwardTravelDays != null
      ? Number(outwardTravelDays)
      : Number(ruleMeta?.defaultOutward ?? 0);

  const resolvedReturn =
    returnTravelDays !== "" && returnTravelDays != null
      ? Number(returnTravelDays)
      : Number(ruleMeta?.defaultReturn ?? 0);

  const dateSpanDays = computeInclusiveDays(periodStartDate, periodEndDate);
  const resolvedEngagement =
    engagementDays !== "" && engagementDays != null
      ? Number(engagementDays)
      : dateSpanDays;

  let resolvedQuantity = Number(quantity || 0);
  if (
    isRateMode &&
    chargeableDayRule !== "MANUAL" &&
    !isManualQuantityOverride &&
    resolvedEngagement != null &&
    Number.isFinite(resolvedEngagement)
  ) {
    resolvedQuantity =
      (Number.isFinite(resolvedOutward) ? resolvedOutward : 0) +
      resolvedEngagement +
      (Number.isFinite(resolvedReturn) ? resolvedReturn : 0);
  }

  const itemPreview = computeEstimateItemPreview({
    calculationMode,
    baseMode,
    quantity: resolvedQuantity,
    rate,
    fixedAmount,
    components,
  });

  const safeHoldDays = Number(holdDays || 0);
  const safeHoldRate = Number(holdRate || 0);
  const rawHold =
    Number.isFinite(safeHoldDays) &&
    safeHoldDays >= 0 &&
    Number.isFinite(safeHoldRate) &&
    safeHoldRate >= 0
      ? safeHoldDays * safeHoldRate
      : 0;
  const holdAmount = Math.round((rawHold + Number.EPSILON) * 100) / 100;

  const safeExt = Number(extensionAmount || 0);
  const extAmount =
    Number.isFinite(safeExt) && safeExt >= 0
      ? Math.round((safeExt + Number.EPSILON) * 100) / 100
      : 0;

  return {
    resolvedQuantity:
      Math.round((resolvedQuantity + Number.EPSILON) * 100) / 100,
    resolvedEngagement,
    baseAmount: itemPreview.baseAmount,
    componentsTotal: itemPreview.componentsTotal,
    holdAmount,
    extensionAmount: extAmount,
    estimatedAmount:
      Math.round(
        (itemPreview.estimatedAmount + holdAmount + extAmount + Number.EPSILON) *
          100
      ) / 100,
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