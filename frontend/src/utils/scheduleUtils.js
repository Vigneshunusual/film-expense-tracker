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
//   ARCHIVED: {
//     label: "Archived",
//     badgeClass:
//       "border-amber-500/30 bg-amber-500/12 text-amber-700 dark:text-amber-300",
//   },
};

export function getScheduleStatusMeta(status) {
  return (
    SCHEDULE_STATUS_META[status] || {
      label: status || "Unknown",
      badgeClass: "border-border bg-muted text-foreground",
    }
  );
}

/**
 * Format decimal/numeric rupee amount in Indian numbering format (e.g. ₹24,50,000).
 */
export function formatScheduleInr(value, fallback = "₹0") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  const numericValue = Number(value);
  if (Number.isNaN(numericValue)) {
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
 * Format ISO YYYY-MM-DD date string safely in local calendar time.
 */
export function formatScheduleDate(dateString, fallback = "Not set") {
  if (!dateString) {
    return fallback;
  }

  const date = new Date(`${dateString}T00:00:00`);
  if (Number.isNaN(date.getTime())) {
    return fallback;
  }

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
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