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

function getPosterUrl(poster) {
  if (!poster) return "";

  if (poster.startsWith("http")) {
    return poster;
  }

  return `http://localhost:8000${
    poster.startsWith("/") ? "" : "/"
  }${poster}`;
}

export default function ProductionCard({
  production,
  onViewDetails,
}) {
  const posterUrl = getPosterUrl(production.poster);

  return (
    <article className="production-card">

      {/* POSTER IMAGE */}

      <div className="production-card-poster">

        {posterUrl ? (
          <img
            src={posterUrl}
            alt={`${production.name} poster`}
            className="production-card-poster-image"
          />
        ) : (
          <div className="production-card-poster-placeholder">
            <Clapperboard size={30} />
            <span>No Poster Available</span>
          </div>
        )}

        {/* STATUS BADGE */}

        <span
          className={`production-status-badge ${getStatusClass(
            production.status
          )}`}
        >
          <span className="production-status-dot" />
          {production.status || "UNKNOWN"}
        </span>

      </div>

      {/* PRODUCTION INFORMATION */}

      <div className="production-card-body">

        <p className="production-card-code">
          {production.code || "NO CODE"}
        </p>

        <h3>
          {production.name || "Untitled Production"}
        </h3>

        <div className="production-card-date">

          <CalendarDays size={16} />

          <span>
            {formatDate(production.start_date)}
          </span>

        </div>

      </div>

      {/* VIEW DETAILS */}

      <div className="production-card-footer">

        <button
          type="button"
          className="production-view-button"
          onClick={() => onViewDetails(production.id)}
        >
          <span>View Details</span>
          <ArrowUpRight size={17} />
        </button>

      </div>

    </article>
  );
}