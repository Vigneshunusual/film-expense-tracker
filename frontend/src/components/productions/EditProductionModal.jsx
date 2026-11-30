import { useEffect, useState } from "react";
import { X } from "lucide-react";

export default function EditProductionModal({
  isOpen,
  onClose,
  onSubmit,
  production,
  submitting,
  error,
}) {
  const [formData, setFormData] = useState({
    name: "",
    code: "",
    start_date: "",
    end_date: "",
  });

  const [formError, setFormError] = useState("");

  useEffect(() => {
    if (isOpen && production) {
      setFormData({
        name: production.name || "",
        code: production.code || "",
        start_date: production.start_date || "",
        end_date: production.end_date || "",
      });

      setFormError("");
    }
  }, [isOpen, production]);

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
  }, [isOpen, submitting, onClose]);

  if (!isOpen || !production) return null;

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
      setFormError("Production name is required.");
      return;
    }

    if (!formData.code.trim()) {
      setFormError("Production code is required.");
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
        if (
          event.target === event.currentTarget &&
          !submitting
        ) {
          onClose();
        }
      }}
    >
      <div
        className="production-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-production-title"
      >
        <div className="production-modal-header">
          <div>
            <h2 id="edit-production-title">
              Edit Production
            </h2>

            <p>Update production information.</p>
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
            <label htmlFor="edit-production-name">
              Production Name *
            </label>

            <input
              id="edit-production-name"
              type="text"
              name="name"
              value={formData.name}
              onChange={handleChange}
              maxLength={150}
              required
              disabled={submitting}
            />
          </div>

          <div className="production-form-group">
            <label htmlFor="edit-production-code">
              Production Code *
            </label>

            <input
              id="edit-production-code"
              type="text"
              name="code"
              value={formData.code}
              onChange={handleChange}
              maxLength={50}
              required
              disabled={submitting}
            />

            <span className="production-form-hint">
              Production codes must be unique within your organization.
            </span>
          </div>

          <div className="production-form-row">
            <div className="production-form-group">
              <label htmlFor="edit-production-start">
                Start Date
              </label>

              <input
                id="edit-production-start"
                type="date"
                name="start_date"
                value={formData.start_date}
                onChange={handleChange}
                disabled={submitting}
              />
            </div>

            <div className="production-form-group">
              <label htmlFor="edit-production-end">
                Expected End Date
              </label>

              <input
                id="edit-production-end"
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
              {submitting ? "Saving..." : "Save Changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}