import {
  CalendarDays,
  ArrowUpRight,
  Clapperboard,
} from "lucide-react";

function formatDate(dateString) {
  if (!dateString) return "Not specified";

  const date = new Date(`${dateString}T00:00:00`);

  if (Number.isNaN(date.getTime())) return "Not specified";

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function getStatusClass(status) {
  const classes = {
    PLANNED: "planned",
    ACTIVE: "active",
    COMPLETED: "completed",
    ARCHIVED: "archived",
  };

  return classes[status] || "default";
}

export default function ProductionCard({
  production,
  onViewDetails,
}) {
  return (
    <article className="production-card">
      <div className="production-card-top">
        <div className="production-card-icon">
          <Clapperboard size={22} />
        </div>

        <span
          className={`production-status-badge ${getStatusClass(
            production.status
          )}`}
        >
          {production.status || "UNKNOWN"}
        </span>
      </div>

      <div className="production-card-body">
        <p className="production-card-code">
          {production.code || "NO CODE"}
        </p>

        <h3>{production.name || "Untitled Production"}</h3>

        <div className="production-card-date">
          <CalendarDays size={16} />

          <span>
            {formatDate(production.start_date)}
            {production.end_date
              ? ` — ${formatDate(production.end_date)}`
              : ""}
          </span>
        </div>
      </div>

      <div className="production-card-footer">
        <button
          type="button"
          className="production-view-button"
          onClick={() => onViewDetails(production.id)}
        >
          View Details
          <ArrowUpRight size={17} />
        </button>
      </div>
    </article>
  );
}