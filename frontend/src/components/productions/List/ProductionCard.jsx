
import { useState } from "react";

import {
  ArrowUpRight,
  CalendarDays,
  Clapperboard,
  IndianRupee,
} from "lucide-react";

// Reusable API helper for resolving backend media URLs.
import { getMediaUrl } from "../../../services/api";

// Shared date and budget formatting functions.
import {
  formatProductionBudget,
  formatProductionDate,
} from "../../../utils/productionUtils";

// Shared production status badge used elsewhere in the application.
import ProductionStatusBadge from "../Details/ProductionStatusBadge";

export default function ProductionCard({
  production,
  onViewDetails,
  showOverlayAlways = false,
}) {
  // Stores the URL of a poster that failed to load.
  // This allows the component to display the no-poster card instead.
  const [failedPosterUrl, setFailedPosterUrl] = useState("");

  // Resolve the poster path using the configured backend URL.
  const posterUrl = getMediaUrl(production.poster);

  // A poster is available only when its URL exists and has not failed.
  const hasPoster = Boolean(posterUrl && failedPosterUrl !== posterUrl);

  // Check whether a production budget has actually been provided.
  const hasBudget =
    production.total_budget !== null &&
    production.total_budget !== undefined &&
    production.total_budget !== "";

  // Opens the selected production's details page.
  const handleOpenDetails = () => {
    onViewDetails(production.id);
  };

  // --------------------------------------------------
  // POSTER CARD
  // Display this layout when a valid poster is available.
  // --------------------------------------------------
  if (hasPoster) {
    return (
      <article
        className="production-card cursor-pointer"
        onClick={handleOpenDetails}
      >
        <div className="production-card-poster">

          {/* Production poster image. */}
          <img
            src={posterUrl}
            alt={`${production.name || "Production"} poster`}
            className="production-card-poster-image"
            loading="lazy"
            // If the image fails, switch to the no-poster card.
            onError={() => setFailedPosterUrl(posterUrl)}
          />

          {/* Status badge positioned at the top-right of the poster. */}
          <div className="production-card-badge-slot">
            <ProductionStatusBadge
              status={production.status}
              className="shadow-sm backdrop-blur-md"
            />
          </div>

          {/* Dark gradient overlay containing production information. */}
          <div
            className="production-card-hover"
            style={
              showOverlayAlways
                ? {
                    // Keep the overlay visible when search requires it.
                    opacity: 1,
                    visibility: "visible",
                    transform: "translateY(0)",
                  }
                : undefined
            }
          >
            <div className="production-card-hover-content">

              {/* Production code. */}
              <span className="production-card-hover-code">
                {production.code || "NO CODE"}
              </span>

              {/* Production name. */}
              <h3>{production.name || "Untitled Production"}</h3>

              {/* Production start date. */}
              <div className="production-card-hover-date">
                <CalendarDays size={14} aria-hidden="true" />
                <span>
                  {formatProductionDate(production.start_date)}
                </span>
              </div>

              {/* Open production details without triggering the card click twice. */}
              <button
                type="button"
                className="production-view-button"
                onClick={(event) => {
                  event.stopPropagation();
                  handleOpenDetails();
                }}
              >
                <span>View Details</span>
                <ArrowUpRight size={16} aria-hidden="true" />
              </button>

            </div>
          </div>
        </div>
      </article>
    );
  }

  // --------------------------------------------------
  // NO-POSTER CARD
  // Display a useful project card instead of a blank poster.
  // --------------------------------------------------
  return (
    <article
      className="production-card cursor-pointer"
      onClick={handleOpenDetails}
    >
      <div className="production-project-card">

        <div>
          {/* Top section: production icon and status badge. */}
          <div className="production-project-top">
            <div className="production-project-icon" aria-hidden="true">
              <Clapperboard size={17} />
            </div>

            <ProductionStatusBadge status={production.status} />
          </div>

          <div className="production-project-body">

            {/* Production code. */}
            <span className="production-project-code">
              {production.code || "NO CODE"}
            </span>

            {/* Production title. */}
            <h3 className="production-project-title">
              {production.name || "Untitled Production"}
            </h3>

            {/* Production date and optional budget. */}
            <div className="production-project-submeta">

              <span className="production-project-date">
                <CalendarDays size={13} aria-hidden="true" />
                <span>
                  {formatProductionDate(production.start_date)}
                </span>
              </span>

              {/* Show the budget only when one has been provided. */}
              {hasBudget && (
                <span className="production-project-date">
                  <IndianRupee size={12} aria-hidden="true" />
                  <span>
                    {formatProductionBudget(production.total_budget).replace(
                      /^₹/,
                      ""
                    )}
                  </span>
                </span>
              )}

            </div>
          </div>
        </div>

        {/* Footer containing the details navigation button. */}
        <div className="production-project-footer">
          <button
            type="button"
            className="production-project-cta-btn"
            onClick={(event) => {
              event.stopPropagation();
              handleOpenDetails();
            }}
          >
            <span>View Details</span>
            <ArrowUpRight size={15} aria-hidden="true" />
          </button>
        </div>

      </div>
    </article>
  );
}
