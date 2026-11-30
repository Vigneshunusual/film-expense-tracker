import ProductionCard from "./ProductionCard";

export default function ProductionGrid({
  productions,
  onViewDetails,
}) {
  return (
    <div className="production-grid">
      {productions.map((production) => (
        <ProductionCard
          key={production.id}
          production={production}
          onViewDetails={onViewDetails}
        />
      ))}
    </div>
  );
}