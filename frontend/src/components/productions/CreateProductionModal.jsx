import { useEffect, useRef, useState } from "react";
import { Loader2, X } from "lucide-react";

// Default values for the production creation form.
const INITIAL_FORM = {
  name: "",
  code: "",
  start_date: "",
  end_date: "",
};

// Capitalizes only the first alphabetic character.
// Leading spaces are preserved, and the remaining letters are untouched.
// Example: "  billa movie" becomes "  Billa movie".
function capitalizeFirstLetter(value) {
  if (!value) {
    return "";
  }

  return value.replace(
    /^(\s*)([a-z])/,
    (_, leadingSpaces, firstChar) =>
      `${leadingSpaces}${firstChar.toUpperCase()}`
  );
}

// The actual dialog component.
// It is mounted only when the modal is open.
function CreateProductionDialog({
  onClose,
  onSubmit,
  submitting,
  error,
  fieldErrors = {},
}) {
  // Stores all values entered into the form.
  const [formData, setFormData] = useState(INITIAL_FORM);

  // Stores general form validation errors.
  const [formError, setFormError] = useState("");

  // Stores errors for individual form fields.
  const [localFieldErrors, setLocalFieldErrors] = useState({});

  // Reference to the Production Name input.
  // We use it to automatically focus the field when the modal opens.
  const nameInputRef = useRef(null);

  // Automatically focus the Production Name input after mounting.
  useEffect(() => {
    nameInputRef.current?.focus();
  }, []);

  // Allow the user to close the modal by pressing Escape.
  // Closing is disabled while the form is submitting.
  useEffect(() => {
    function handleEscape(event) {
      if (event.key === "Escape" && !submitting) {
        onClose();
      }
    }

    window.addEventListener("keydown", handleEscape);

    // Remove the event listener when the component is unmounted
    // or when its dependencies change.
    return () => window.removeEventListener("keydown", handleEscape);
  }, [onClose, submitting]);

  // Combine backend field errors with local validation errors.
  // Local errors take priority when both contain the same field.
  const mergedFieldErrors = {
    ...fieldErrors,
    ...localFieldErrors,
  };

  // Handles changes in all form inputs.
  function handleChange(event) {
    const { name, value } = event.target;

    // Automatically capitalize the first letter of Production Name
    // and format Production Code in uppercase as the user types.
    let nextValue = value;
    if (name === "name") {
      nextValue = capitalizeFirstLetter(value);
    } else if (name === "code") {
      nextValue = value.toUpperCase();
    }

    // Update only the field that the user changed.
    setFormData((previous) => ({
      ...previous,
      [name]: nextValue,
    }));

    // Clear the general error when the user makes a change.
    setFormError("");

    // Clear the previous validation error for the changed field.
    setLocalFieldErrors((previous) => {
      if (!previous[name]) {
        return previous;
      }

      const next = { ...previous };
      delete next[name];

      return next;
    });
  }

  // Validates the form and submits the production details.
  async function handleSubmit(event) {
    event.preventDefault();

    const validationErrors = {};

    // Trim unnecessary spaces and ensure the first letter is capitalized.
    const trimmedName = capitalizeFirstLetter(formData.name.trim());

    // Production codes are automatically converted to uppercase.
    const trimmedCode = formData.code.trim().toUpperCase();

    // Production Name is required.
    if (!trimmedName) {
      validationErrors.name = "Production name is required.";
    }

    // Production Code is required.
    if (!trimmedCode) {
      validationErrors.code = "Production code is required.";
    }

    // Start Date is required.
    if (!formData.start_date) {
      validationErrors.start_date = "Start date is required.";
    }

    // End Date cannot be earlier than Start Date.
    if (
      formData.start_date &&
      formData.end_date &&
      formData.end_date < formData.start_date
    ) {
      validationErrors.end_date =
        "End date cannot be earlier than start date.";
    }

    // Stop submission if any validation errors exist.
    if (Object.keys(validationErrors).length > 0) {
      setLocalFieldErrors(validationErrors);

      // Display the first validation error as the general error.
      setFormError(Object.values(validationErrors)[0]);

      return;
    }

    // Clear previous validation errors before submitting.
    setLocalFieldErrors({});
    setFormError("");

    // Send the validated production details to the parent component.
    await onSubmit({
      name: trimmedName,
      code: trimmedCode,
      start_date: formData.start_date,

      // Send null when the optional End Date is empty.
      end_date: formData.end_date || null,
    });
  }

  // Display either the local validation error or backend error.
  const displayError = formError || error;

  return (
    <div
      className="production-modal-overlay"
      onMouseDown={(event) => {
        // Close the modal when the user clicks outside the dialog.
        // Do not close it while submission is in progress.
        if (event.target === event.currentTarget && !submitting) {
          onClose();
        }
      }}
    >
      <div
        className="production-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="create-production-title"
      >
        {/* Modal heading and close button */}
        <div className="production-modal-header">
          <div>
            <h2 id="create-production-title">Create Production</h2>

            <p>
              New productions start in Planned status. You can add cast, crew,
              budget, and poster details afterward.
            </p>
          </div>

          <button
            type="button"
            className="production-modal-close"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        {/* Production creation form */}
        <form
          className="production-modal-form"
          onSubmit={handleSubmit}
          noValidate
        >
          {/* General form or backend error */}
          {displayError && (
            <div role="alert" className="production-modal-error">
              {displayError}
            </div>
          )}

          {/* Production Name */}
          <div className="production-form-group">
            <label htmlFor="production-name">Production Name *</label>

            <input
              ref={nameInputRef}
              id="production-name"
              type="text"
              name="name"
              placeholder="Example: Project Alpha"
              value={formData.name}
              onChange={handleChange}
              maxLength={255}
              required
              disabled={submitting}
              aria-invalid={Boolean(mergedFieldErrors.name)}
            />

            {/* Show the Production Name validation error */}
            {mergedFieldErrors.name && (
              <span className="mt-1.5 block text-xs text-destructive">
                {mergedFieldErrors.name}
              </span>
            )}
          </div>

          {/* Production Code */}
          <div className="production-form-group">
            <label htmlFor="production-code">Production Code *</label>

            <input
              id="production-code"
              type="text"
              name="code"
              placeholder="Example: FILM-001"
              value={formData.code}
              onChange={handleChange}
              maxLength={50}
              required
              disabled={submitting}
              aria-invalid={Boolean(mergedFieldErrors.code)}
            />

            {/* Display the validation error or the normal helper message */}
            {mergedFieldErrors.code ? (
              <span className="mt-1.5 block text-xs text-destructive">
                {mergedFieldErrors.code}
              </span>
            ) : (
              <span className="production-form-hint">
                Unique within your organization (automatically formatted in
                uppercase).
              </span>
            )}
          </div>

          {/* Start Date and optional End Date */}
          <div className="production-form-row">
            <div className="production-form-group">
              <label htmlFor="production-start-date">Start Date *</label>

              <input
                id="production-start-date"
                type="date"
                name="start_date"
                value={formData.start_date}
                onChange={handleChange}
                required
                disabled={submitting}
                aria-invalid={Boolean(mergedFieldErrors.start_date)}
              />

              {/* Show Start Date validation error */}
              {mergedFieldErrors.start_date && (
                <span className="mt-1.5 block text-xs text-destructive">
                  {mergedFieldErrors.start_date}
                </span>
              )}
            </div>

            <div className="production-form-group">
              <label htmlFor="production-end-date">
                End Date{" "}
                <span className="font-normal text-muted-foreground">
                  (optional)
                </span>
              </label>

              <input
                id="production-end-date"
                type="date"
                name="end_date"
                value={formData.end_date}

                // Prevent selecting an End Date before the Start Date.
                min={formData.start_date || undefined}

                onChange={handleChange}
                disabled={submitting}
                aria-invalid={Boolean(mergedFieldErrors.end_date)}
              />

              {/* Show End Date validation error */}
              {mergedFieldErrors.end_date && (
                <span className="mt-1.5 block text-xs text-destructive">
                  {mergedFieldErrors.end_date}
                </span>
              )}
            </div>
          </div>

          {/* Cancel and Create buttons */}
          <div className="production-modal-actions">
            <button
              type="button"
              className="production-button production-button-secondary"
              onClick={onClose}
              disabled={submitting}
            >
              Cancel
            </button>

            <button
              type="submit"
              className="production-button production-button-primary"
              disabled={submitting}
            >
              {/* Show a loading spinner while creating the production */}
              {submitting && <Loader2 size={15} className="animate-spin" />}

              <span>
                {submitting ? "Creating..." : "Create Production"}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// Parent component controls whether the modal is visible.
// Returning null prevents the dialog from mounting when it is closed.
export default function CreateProductionModal({ isOpen, ...props }) {
  if (!isOpen) {
    return null;
  }

  return <CreateProductionDialog {...props} />;
}