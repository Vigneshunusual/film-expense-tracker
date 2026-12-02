import { useState } from "react";
import {
  CalendarDays,
  Clapperboard,
  Clock,
  FileText,
  Image as ImageIcon,
  IndianRupee,
  User,
  Users,
} from "lucide-react";

import { getMediaUrl } from "../../../services/api";
import {
  formatProductionBudget,
  formatProductionDate,
  formatProductionDateTime,
  parseCommaSeparatedList,
} from "../../../utils/productionUtils";

function OverviewItem({ icon: Icon, label, children }) {
  return (
    <div className="production-overview-item">
      <div className="production-overview-label">
        <Icon size={15} aria-hidden="true" />
        <span>{label}</span>
      </div>

      <div className="production-overview-value">{children}</div>
    </div>
  );
}

function CreditList({ value }) {
  const items = parseCommaSeparatedList(value);

  if (items.length === 0) {
    return (
      <span className="production-overview-value muted">Not specified</span>
    );
  }

  return (
    <div className="production-credit-chips">
      {items.map((person, index) => (
        <span key={`${person}-${index}`} className="production-credit-chip">
          {person}
        </span>
      ))}
    </div>
  );
}

export default function ProductionOverview({ production }) {
  const [failedPosterUrl, setFailedPosterUrl] = useState("");

  const posterUrl = getMediaUrl(production.poster);
  const hasPoster = Boolean(posterUrl && failedPosterUrl !== posterUrl);
  const hasDescription = Boolean(
    production.description && production.description.trim()
  );

  return (
    <section
      className="production-overview-layout overview-open"
      aria-label="Production profile details"
    >
      {/* POSTER */}
      <div className="production-overview-main">
        <div className="production-overview-poster cursor-default">
          {hasPoster ? (
            <img
              src={posterUrl}
              alt={`${production.name || "Production"} poster`}
              onError={() => setFailedPosterUrl(posterUrl)}
            />
          ) : (
            <div className="production-overview-poster-placeholder">
              <ImageIcon size={32} aria-hidden="true" />
              <span>No Poster</span>
            </div>
          )}
        </div>
      </div>

      {/* PRODUCTION DETAILS */}
      <div className="production-overview-details">
        <div className="production-overview-floating-heading">
          <div>
            <span>PRODUCTION DETAILS</span>
            <h3>{production.name || "Untitled Production"}</h3>
          </div>

          <Clapperboard size={22} aria-hidden="true" />
        </div>

        <div className="production-overview-grid">
          <OverviewItem icon={User} label="Director">
            {production.director_name ? (
              production.director_name
            ) : (
              <span className="production-overview-value muted">
                Not specified
              </span>
            )}
          </OverviewItem>

          <OverviewItem icon={User} label="Producer">
            {production.producer_name ? (
              production.producer_name
            ) : (
              <span className="production-overview-value muted">
                Not specified
              </span>
            )}
          </OverviewItem>

          <OverviewItem icon={IndianRupee} label="Total Budget">
            {production.total_budget !== null &&
            production.total_budget !== undefined &&
            production.total_budget !== "" ? (
              formatProductionBudget(production.total_budget)
            ) : (
              <span className="production-overview-value muted">
                Not specified
              </span>
            )}
          </OverviewItem>

          <OverviewItem icon={CalendarDays} label="Start Date">
            {formatProductionDate(production.start_date)}
          </OverviewItem>

          <OverviewItem icon={CalendarDays} label="Expected End Date">
            {production.end_date ? (
              formatProductionDate(production.end_date)
            ) : (
              <span className="production-overview-value muted">
                Not specified
              </span>
            )}
          </OverviewItem>

          <OverviewItem icon={Clock} label="Last Updated">
            {formatProductionDateTime(production.updated_at)}
          </OverviewItem>
        </div>

        <div className="production-overview-people">
          <OverviewItem icon={Users} label="Cast">
            <CreditList value={production.cast} />
          </OverviewItem>

          <OverviewItem icon={Users} label="Crew">
            <CreditList value={production.crew} />
          </OverviewItem>
        </div>

        <div className="production-overview-description">
          <div className="production-overview-label">
            <FileText size={15} aria-hidden="true" />
            <span>Description</span>
          </div>

          {hasDescription ? (
            <p className="production-overview-value production-overview-description-text">
              {production.description}
            </p>
          ) : (
            <p className="production-overview-value muted production-overview-description-text">
              No description added yet.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}