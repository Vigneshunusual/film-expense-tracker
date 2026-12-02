
 // ================================
 // PRODUCTION STATUS CONFIGURATION
 // ================================

// Stores the display information for each production status.
// This avoids writing different status labels and CSS classes
// separately in ProductionList, ProductionDetails and other components.

export const PRODUCTION_STATUS_CONFIG = {
  PLANNED: {
    label: "Planned",
    className: "planned",
    description: "Scheduled and waiting to begin",
  },
  ACTIVE: {
    label: "Active",
    className: "active",
    description: "Currently in production",
  },
  COMPLETED: {
    label: "Completed",
    className: "completed",
    description: "Production wrapped and completed",
  },
  ARCHIVED: {
    label: "Archived",
    className: "archived",
    description: "Archived and read-only",
  },
};


// ================================
// GET PRODUCTION STATUS
// ================================

// Receives a status such as "PLANNED".
// Returns its display label, CSS class and description.

export function getProductionStatusMeta(status) {
  return (
    PRODUCTION_STATUS_CONFIG[status] || {
      // If the status is unknown, use a safe default.
      label: status || "Unknown",
      className: "default",
      description: "",
    }
  );
}


// ================================
// FORMAT PRODUCTION DATE
// ================================

// Converts a date into Indian date format.
// Example: 2027-03-10 → 10 Mar 2027.
//
// If the date is missing or invalid, display the fallback value.

export function formatProductionDate(dateString, fallback = "Not specified") {
  if (!dateString) {
    return fallback;
  }

  // Add local midnight to avoid unwanted date shifts
  // caused by UTC timezone conversion.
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


// ================================
// FORMAT DATE AND TIME
// ================================

// Converts a date-time value into Indian date and time format.
// Used for information such as the last production update.

export function formatProductionDateTime(
  dateTimeString,
  fallback = "Not available"
) {
  if (!dateTimeString) {
    return fallback;
  }

  const date = new Date(dateTimeString);

  // Check whether the supplied date-time is valid.
  if (Number.isNaN(date.getTime())) {
    return fallback;
  }

  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}


// ================================
// FORMAT PRODUCTION BUDGET
// ================================

// Converts a numeric budget into Indian Rupee format.
// Example: 10000000 → ₹1,00,00,000.
//
// Used to display production budgets consistently.

export function formatProductionBudget(value, fallback = "Not specified") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  // Convert the supplied value into a number.
  const numericValue = Number(value);

  // If the value is not a valid number, use the fallback.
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


// ================================
// PARSE COMMA-SEPARATED LIST
// ================================

// Cast and Crew are stored as comma-separated strings.
//
// Example:
// "Actor A, Actor B, Actor C"
//
// This function converts that string into:
// ["Actor A", "Actor B", "Actor C"]
//
// It trims unnecessary spaces and removes empty entries.
// It does not create separate backend models or entities.

export function parseCommaSeparatedList(value) {
  if (!value || typeof value !== "string") {
    return [];
  }

  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}


// ================================
// EXTRACT API ERROR MESSAGE
// ================================

// Django REST Framework can return errors in different formats.
//
// Examples:
// { "detail": "Invalid request" }
// { "name": ["This field is required."] }
// { "message": "Something went wrong" }
//
// This function extracts a readable message
// for displaying in an alert or notification.

export function extractApiErrorMessage(
  error,
  fallback = "Something went wrong. Please try again."
) {

  // If there is no server response, the request may have failed
  // because of a network problem or server connection issue.
  if (!error?.response) {
    return error?.message || "Unable to reach the server. Please try again.";
  }

  const data = error.response.data;

  if (!data) {
    return fallback;
  }

  // If Django directly returns a string, use it.
  if (typeof data === "string") {
    return data;
  }

  // Check for a general DRF detail message.
  if (typeof data.detail === "string") {
    return data.detail;
  }

  // Sometimes DRF returns detail as an array.
  if (Array.isArray(data.detail) && typeof data.detail[0] === "string") {
    return data.detail[0];
  }

  // Check for a general message field.
  if (typeof data.message === "string") {
    return data.message;
  }

  // Search the remaining response fields for the first readable error.
  if (typeof data === "object") {
    for (const value of Object.values(data)) {

      // Example: { "name": "Name is required." }
      if (typeof value === "string" && value.trim()) {
        return value;
      }

      // Example: { "name": ["Name is required."] }
      if (Array.isArray(value) && typeof value[0] === "string") {
        return value[0];
      }
    }
  }

  // If no readable message is found, return the fallback.
  return fallback;
}


// ================================
// EXTRACT API FIELD ERRORS
// ================================

// Extracts individual field validation errors from Django.
//
// Example Django response:
// {
//   "name": ["This field is required."],
//   "code": ["This field must be unique."]
// }
//
// Result:
// {
//   name: "This field is required.",
//   code: "This field must be unique."
// }
//
// These errors can be displayed below their respective form fields.

export function extractApiFieldErrors(error) {

  const data = error?.response?.data;

  // If the response is missing or is not an object,
// return an empty object.
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return {};
  }

  const fieldErrors = {};

  // Read each field and its corresponding validation error.
  for (const [key, value] of Object.entries(data)) {

    // These are general errors, not individual form-field errors.
    if (key === "detail" || key === "message" || key === "non_field_errors") {
      continue;
    }

    // Extract the first error from an array.
    if (Array.isArray(value) && typeof value[0] === "string") {
      fieldErrors[key] = value[0];

    // Also support direct string errors.
    } else if (typeof value === "string" && value.trim()) {
      fieldErrors[key] = value;
    }
  }

  return fieldErrors;
}
