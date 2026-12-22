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