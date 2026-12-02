
// Displays one production statistic, such as Total Productions or Active.
export default function ProductionStatCard({
  title,
  value,
  description,
  icon: Icon,
  accent,
  isSelected = false,
  onClick,
}) {
  // Shared content is used by both the clickable and display-only versions.
  const content = (
    <>
      {/* Decorative icon and its accent color. Screen readers can ignore it. */}
      <div
        className={`production-stat-icon ${accent || ""}`.trim()}
        aria-hidden="true"
      >
        {Icon && <Icon size={20} />}
      </div>

      {/* Statistic title, numeric value, and supporting description. */}
      <div className="production-stat-content">
        <p className="production-stat-title">{title}</p>

        {/* Display 0 when the parent does not provide a value. */}
        <h2>{value ?? 0}</h2>

        <span>{description}</span>
      </div>
    </>
  );

  // If onClick is provided, make the entire stat card interactive.
  // aria-pressed communicates whether this filter is currently selected.
  if (typeof onClick === "function") {
    return (
      <button
        type="button"
        onClick={onClick}
        aria-pressed={isSelected}
        className={`production-stat-card w-full text-left cursor-pointer ${
          isSelected ? "border-ring ring-2 ring-ring/20" : ""
        }`.trim()}
      >
        {content}
      </button>
    );
  }

  // Without onClick, render a semantic article for display-only statistics.
  return <article className="production-stat-card">{content}</article>;
}
