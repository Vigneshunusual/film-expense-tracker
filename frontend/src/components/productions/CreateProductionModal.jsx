import { useEffect, useState } from "react";
import { X } from "lucide-react";

const initialForm = {
  name: "",
  code: "",
  start_date: "",
  end_date: "",
};

export default function CreateProductionModal({
  isOpen,
  onClose,
  onSubmit,
  submitting,
  error,
}) {
  const [formData, setFormData] = useState(initialForm);
  const [formError, setFormError] = useState("");

  useEffect(() => {
    if (isOpen) {
      setFormData(initialForm);
      setFormError("");
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;

    function handleEscape(event) {
      if (event.key === "Escape" && !submitting) {
        onClose();
      }
    }

    window.addEventListener("keydown", handleEscape);

    return () => {
      window.removeEventListener("keydown", handleEscape);
    };
  }, [isOpen, onClose, submitting]);

  if (!isOpen) return null;

  function handleChange(event) {
    const { name, value } = event.target;

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }));

    setFormError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (!formData.name.trim()) {
      setFormError("Please enter a production name.");
      return;
    }

    if (!formData.code.trim()) {
      setFormError("Please enter a production code.");
      return;
    }

    if (
      formData.start_date &&
      formData.end_date &&
      formData.end_date < formData.start_date
    ) {
      setFormError("End date cannot be earlier than start date.");
      return;
    }

    await onSubmit({
      name: formData.name.trim(),
      code: formData.code.trim().toUpperCase(),
      start_date: formData.start_date || null,
      end_date: formData.end_date || null,
    });
  }

  return (
    <div
      className="production-modal-overlay"
      onMouseDown={(event) => {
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
        <div className="production-modal-header">
          <div>
            <h2 id="create-production-title">Create Production</h2>
            <p>Add a new film production to your organization.</p>
          </div>

          <button
            type="button"
            className="production-modal-close"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close modal"
          >
            <X size={19} />
          </button>
        </div>

        <form
          className="production-modal-form"
          onSubmit={handleSubmit}
        >
          {(formError || error) && (
            <div className="production-modal-error">
              {formError || error}
            </div>
          )}

          <div className="production-form-group">
            <label htmlFor="production-name">
              Production Name *
            </label>

            <input
              id="production-name"
              type="text"
              name="name"
              placeholder="Example: Project Alpha"
              value={formData.name}
              onChange={handleChange}
              maxLength={150}
              required
              disabled={submitting}
            />
          </div>

          <div className="production-form-group">
            <label htmlFor="production-code">
              Production Code *
            </label>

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
            />

            <span className="production-form-hint">
              This code must be unique within your organization.
            </span>
          </div>

          <div className="production-form-row">
            <div className="production-form-group">
              <label htmlFor="production-start-date">
                Start Date
              </label>

              <input
                id="production-start-date"
                type="date"
                name="start_date"
                value={formData.start_date}
                onChange={handleChange}
                disabled={submitting}
              />
            </div>

            <div className="production-form-group">
              <label htmlFor="production-end-date">
                End Date
              </label>

              <input
                id="production-end-date"
                type="date"
                name="end_date"
                value={formData.end_date}
                min={formData.start_date || undefined}
                onChange={handleChange}
                disabled={submitting}
              />
            </div>
          </div>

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
              {submitting ? "Creating..." : "Create Production"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}