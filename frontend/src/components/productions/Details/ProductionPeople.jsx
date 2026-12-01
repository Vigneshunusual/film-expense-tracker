import { useCallback, useEffect, useState } from "react";
import { Users, Plus, Pencil, Trash2, X } from "lucide-react";
import "./ProductionPeople.css";
import {
  getProductionPeople,
  addProductionPerson,
  updateProductionPerson,
  deleteProductionPerson,
} from "../../../services/productionService";

function getErrorMessage(error) {
  const data = error?.response?.data;

  if (typeof data?.detail === "string") return data.detail;
  if (typeof data?.message === "string") return data.message;

  if (data && typeof data === "object") {
    const firstError = Object.values(data).flat()[0];

    if (typeof firstError === "string") return firstError;
  }

  return "Something went wrong. Please try again.";
}

export default function ProductionPeople({
  production,
  canEdit,
}) {
  const [people, setPeople] = useState([]);
  const [loading, setLoading] = useState(true);

  const [showForm, setShowForm] = useState(false);
  const [editingPerson, setEditingPerson] = useState(null);

  const [formData, setFormData] = useState({
    category: "CAST",
    role: "",
    name: "",
  });

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fetchPeople = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const data = await getProductionPeople(production.id);

      setPeople(Array.isArray(data) ? data : data.results || []);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [production.id]);

  useEffect(() => {
    fetchPeople();
  }, [fetchPeople]);

  function resetForm() {
    setFormData({
      category: "CAST",
      role: "",
      name: "",
    });

    setEditingPerson(null);
    setShowForm(false);
  }

  function startEditing(person) {
    setEditingPerson(person);

    setFormData({
      category: person.category,
      role: person.role,
      name: person.name,
    });

    setShowForm(true);
    setError("");
    setSuccess("");
  }

  function handleChange(event) {
    const { name, value } = event.target;

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (!formData.name.trim() || !formData.role.trim()) {
      setError("Name and role are required.");
      return;
    }

    try {
      setSaving(true);
      setError("");
      setSuccess("");

      const payload = {
        category: formData.category,
        role: formData.role.trim(),
        name: formData.name.trim(),
      };

      if (editingPerson) {
        await updateProductionPerson(
          production.id,
          editingPerson.id,
          payload
        );

        setSuccess("Person updated successfully.");
      } else {
        await addProductionPerson(production.id, payload);

        setSuccess("Person added successfully.");
      }

      resetForm();
      await fetchPeople();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(person) {
    const confirmed = window.confirm(
      `Remove ${person.name} from this production?`
    );

    if (!confirmed) return;

    try {
      setError("");
      setSuccess("");

      await deleteProductionPerson(production.id, person.id);

      setSuccess(`${person.name} removed successfully.`);

      await fetchPeople();
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  const cast = people.filter(
    (person) => person.category === "CAST"
  );

  const crew = people.filter(
    (person) => person.category === "CREW"
  );

  function renderPeopleList(list, emptyMessage) {
    if (list.length === 0) {
      return (
        <div className="production-people-empty">
          {emptyMessage}
        </div>
      );
    }

    return (
      <div className="production-people-list">
        {list.map((person) => (
          <div
            className="production-person-row"
            key={person.id}
          >
            <div className="production-person-info">
              <strong>{person.name}</strong>
              <span>{person.role}</span>
            </div>

            {canEdit && (
              <div className="production-person-actions">
                <button
                  type="button"
                  title="Edit person"
                  aria-label={`Edit ${person.name}`}
                  onClick={() => startEditing(person)}
                >
                  <Pencil size={14} />
                </button>

                <button
                  type="button"
                  className="delete"
                  title="Remove person"
                  aria-label={`Remove ${person.name}`}
                  onClick={() => handleDelete(person)}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    );
  }

  return (
    <section className="production-people-card">
      <div className="production-people-header">
        <div className="production-section-heading">
          <div className="production-section-icon">
            <Users size={21} />
          </div>

          <div>
            <h2>Cast & Crew</h2>
            <p>People working on this production.</p>
          </div>
        </div>

        {canEdit && (
          <button
            type="button"
            className="production-button production-button-primary"
            onClick={() => {
              setEditingPerson(null);

              setFormData({
                category: "CAST",
                role: "",
                name: "",
              });

              setShowForm(true);
              setError("");
              setSuccess("");
            }}
          >
            <Plus size={16} />
            Add Person
          </button>
        )}
      </div>

      {error && (
        <div className="production-people-message error">
          {error}
        </div>
      )}

      {success && (
        <div className="production-people-message success">
          {success}
        </div>
      )}

      {showForm && canEdit && (
        <form
          className="production-people-form"
          onSubmit={handleSubmit}
        >
          <div className="production-form-group">
            <label htmlFor="person-category">Category</label>

            <select
              id="person-category"
              name="category"
              value={formData.category}
              onChange={handleChange}
              disabled={saving}
            >
              <option value="CAST">Cast</option>
              <option value="CREW">Crew</option>
            </select>
          </div>

          <div className="production-form-group">
            <label htmlFor="person-role">Role</label>

            <input
              id="person-role"
              name="role"
              value={formData.role}
              onChange={handleChange}
              placeholder="e.g. Hero, Director of Photography"
              required
              disabled={saving}
            />
          </div>

          <div className="production-form-group">
            <label htmlFor="person-name">Name</label>

            <input
              id="person-name"
              name="name"
              value={formData.name}
              onChange={handleChange}
              placeholder="Enter person's name"
              required
              disabled={saving}
            />
          </div>

          <div className="production-people-form-actions">
            <button
              type="submit"
              className="production-button production-button-primary"
              disabled={saving}
            >
              {saving
                ? "Saving..."
                : editingPerson
                  ? "Update"
                  : "Add"}
            </button>

            <button
              type="button"
              className="production-button production-button-secondary"
              onClick={resetForm}
              disabled={saving}
            >
              <X size={15} />
              Cancel
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="production-people-empty">
          Loading Cast & Crew...
        </div>
      ) : (
        <>
          <div className="production-people-section">
            <h3>Cast ({cast.length})</h3>

            {renderPeopleList(
              cast,
              "No cast members added yet."
            )}
          </div>

          <div className="production-people-section">
            <h3>Crew ({crew.length})</h3>

            {renderPeopleList(
              crew,
              "No crew members added yet."
            )}
          </div>
        </>
      )}
    </section>
  );
}