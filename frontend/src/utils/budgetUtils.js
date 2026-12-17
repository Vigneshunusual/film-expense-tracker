
export const MAX_ALLOCATED_PAISE = 999999999999999999n; // 9,999,999,999,999,999.99

const VALID_PLAIN_INPUT_PATTERN = /^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/;

const SHORTHAND_INPUT_PATTERN = /^(\d+(?:\.\d+)?|\.\d+)\s*([a-zA-Z]+)$/;

const THOUSAND_PAISE = 100000n; // ₹1,000
const LAKH_PAISE = 10000000n; // ₹1,00,000
const CRORE_PAISE = 1000000000n; // ₹1,00,00,000

const SHORTHAND_UNIT_MULTIPLIERS = {
  k: 1000n,
  l: 100000n,
  lk: 100000n,
  lks: 100000n,
  lakh: 100000n,
  lakhs: 100000n,
  cr: 10000000n,
  crore: 10000000n,
  crores: 10000000n,
};

const INCOMPLETE_SHORTHAND_UNITS = new Set([
  "la",
  "lak",
  "c",
  "cro",
  "cror",
]);

export const ALLOCATION_STATUS_META = {
  NOT_CONFIGURED: {
    label: "Budget Not Configured",
    badgeClass:
      "border-amber-500/30 bg-amber-500/12 text-amber-700 dark:text-amber-300",
  },
  NOT_ALLOCATED: {
    label: "Not Allocated",
    badgeClass: "border-border bg-muted text-muted-foreground",
  },
  UNDER_ALLOCATED: {
    label: "Partially Allocated",
    badgeClass:
      "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",
  },
  FULLY_ALLOCATED: {
    label: "Fully Allocated",
    badgeClass:
      "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
  },
  OVER_ALLOCATED: {
    label: "Over Budget",
    badgeClass:
      "border-destructive/30 bg-destructive/12 text-destructive",
  },
};

export function getAllocationStatusMeta(status) {
  return (
    ALLOCATION_STATUS_META[status] || {
      label: status || "Unknown",
      badgeClass: "border-border bg-muted text-foreground",
    }
  );
}

function parseUnsignedDecimalToScaledPaise(numStr, rupeeMultiplier) {
  const [wholePartRaw = "0", fracPartRaw = ""] = numStr.split(".");
  const wholePart = wholePartRaw === "" ? "0" : wholePartRaw;
  const combinedDigits = `${wholePart}${fracPartRaw}`;

  if (!/^\d+$/.test(combinedDigits)) {
    return null;
  }

  const numerator = BigInt(combinedDigits) * rupeeMultiplier * 100n;
  const divisor = 10n ** BigInt(fracPartRaw.length);

  if (numerator % divisor !== 0n) {
    return { precisionError: true };
  }

  return { paise: numerator / divisor, precisionError: false };
}

/**
 * Parse a draft input string supporting both plain numbers and Indian shorthand
 * (e.g., "100000", "1lk", "1L", "1 lakh", "1.5L", "50K", "1Cr").
 */
export function parseAllocationInput(rawValue) {
  if (rawValue === null || rawValue === undefined) {
    return {
      paise: null,
      isShorthand: false,
      isIncompleteShorthand: false,
      shorthandLabel: "",
      error: "Enter a valid numeric amount.",
    };
  }

  const trimmed = String(rawValue).trim();

  if (!trimmed) {
    return {
      paise: 0n,
      isShorthand: false,
      isIncompleteShorthand: false,
      shorthandLabel: "",
      error: null,
    };
  }

  if (trimmed.startsWith("-")) {
    return {
      paise: null,
      isShorthand: false,
      isIncompleteShorthand: false,
      shorthandLabel: "",
      error: "Allocated amount cannot be negative.",
    };
  }

  // Plain numeric entry (supports trailing dot mid-typing, max 2 decimals).
  if (VALID_PLAIN_INPUT_PATTERN.test(trimmed)) {
    const [wholePartRaw = "0", fracPartRaw = ""] = trimmed.split(".");
    const wholePart = wholePartRaw === "" ? "0" : wholePartRaw;
    const fracPart = fracPartRaw.padEnd(2, "0").slice(0, 2);
    const paise = BigInt(wholePart) * 100n + BigInt(fracPart);

    if (paise > MAX_ALLOCATED_PAISE) {
      return {
        paise: null,
        isShorthand: false,
        isIncompleteShorthand: false,
        shorthandLabel: "",
        error: "Amount exceeds maximum supported budget precision.",
      };
    }

    return {
      paise,
      isShorthand: false,
      isIncompleteShorthand: false,
      shorthandLabel: "",
      error: null,
    };
  }

  // Shorthand entry (K, L, LK, Lakh, Cr).
  const match = SHORTHAND_INPUT_PATTERN.exec(trimmed);

  if (match) {
    const num = match[1];
    const unit = match[2];
    const normalizedUnit = unit.toLowerCase();

    const multiplier = Object.hasOwn(
      SHORTHAND_UNIT_MULTIPLIERS,
      normalizedUnit
    )
      ? SHORTHAND_UNIT_MULTIPLIERS[normalizedUnit]
      : null;

    if (multiplier) {
      const scaled = parseUnsignedDecimalToScaledPaise(num, multiplier);

      if (!scaled || scaled.precisionError) {
        return {
          paise: null,
          isShorthand: true,
          isIncompleteShorthand: false,
          shorthandLabel: "",
          error: "Converted amount cannot have more than 2 decimal places.",
        };
      }

      if (scaled.paise > MAX_ALLOCATED_PAISE) {
        return {
          paise: null,
          isShorthand: true,
          isIncompleteShorthand: false,
          shorthandLabel: "",
          error: "Amount exceeds maximum supported budget precision.",
        };
      }

      return {
        paise: scaled.paise,
        isShorthand: true,
        isIncompleteShorthand: false,
        shorthandLabel: trimmed,
        error: null,
      };
    }

    if (INCOMPLETE_SHORTHAND_UNITS.has(normalizedUnit)) {
      return {
        paise: null,
        isShorthand: true,
        isIncompleteShorthand: true,
        shorthandLabel: "",
        error: "Finish shorthand unit (e.g., 50K, 1L, 1lk, 1 lakh, 1Cr).",
      };
    }
  }

  return {
    paise: null,
    isShorthand: false,
    isIncompleteShorthand: false,
    shorthandLabel: "",
    error: "Enter a valid non-negative amount (e.g., 50000, 50K, 1.5L, 1Cr).",
  };
}

/**
 * Validate a user-entered draft allocation string.
 * Returns an error message string or null if valid.
 */
export function validateDraftAllocationInput(
  rawValue,
  { allowIncompleteShorthand = false } = {}
) {
  const result = parseAllocationInput(rawValue);

  if (allowIncompleteShorthand && result.isIncompleteShorthand) {
    return null;
  }

  return result.error;
}

/**
 * Parse a decimal string/number (or shorthand) into exact BigInt paise.
 * Returns null if the input is null/undefined or malformed.
 * Empty string returns 0n. Supports negative backend strings cleanly.
 */
export function parseAmountToPaise(value) {
  if (value === null || value === undefined) {
    return null;
  }

  const trimmed = String(value).trim();

  if (!trimmed) {
    return 0n;
  }

  const isNegative = trimmed.startsWith("-");
  const unsigned = isNegative ? trimmed.slice(1).trim() : trimmed;

  if (!unsigned) {
    return null;
  }

  const parsed = parseAllocationInput(unsigned);

  if (parsed.error || parsed.paise === null) {
    return null;
  }

  return isNegative ? -parsed.paise : parsed.paise;
}

/**
 * Convert exact BigInt paise to a plain 2-decimal API string (e.g., "500000.00").
 */
export function paiseToDecimalString(paise) {
  if (typeof paise !== "bigint") {
    return "0.00";
  }

  const isNegative = paise < 0n;
  const abs = isNegative ? -paise : paise;
  const whole = abs / 100n;
  const frac = (abs % 100n).toString().padStart(2, "0");

  return `${isNegative ? "-" : ""}${whole.toString()}.${frac}`;
}

/**
 * Normalize a backend Decimal string for editable text input display.
 * Preserves negative signs cleanly if present.
 */
export function decimalToEditableString(value) {
  const paise = parseAmountToPaise(value);

  if (paise === null || paise === 0n) {
    return "0";
  }

  const isNegative = paise < 0n;
  const abs = isNegative ? -paise : paise;
  const whole = abs / 100n;
  const frac = abs % 100n;
  const sign = isNegative ? "-" : "";

  if (frac === 0n) {
    return `${sign}${whole.toString()}`;
  }

  return `${sign}${whole.toString()}.${frac.toString().padStart(2, "0")}`;
}

/**
 * Format exact BigInt paise into Indian Rupee notation
 * (e.g., ₹5,00,00,000) without floating-point precision loss.
 */
export function formatInrFromPaise(
  paise,
  fallback = "Not Configured",
  { includeSymbol = true } = {}
) {
  if (typeof paise !== "bigint") {
    return fallback;
  }

  const isNegative = paise < 0n;
  const abs = isNegative ? -paise : paise;
  const wholeStr = (abs / 100n).toString();
  const frac = abs % 100n;

  let groupedWhole = wholeStr;

  if (wholeStr.length > 3) {
    const lastThree = wholeStr.slice(-3);
    const remaining = wholeStr
      .slice(0, -3)
      .replace(/\B(?=(\d{2})+(?!\d))/g, ",");

    groupedWhole = `${remaining},${lastThree}`;
  }

  const fracSuffix =
    frac === 0n ? "" : `.${frac.toString().padStart(2, "0")}`;

  const symbol = includeSymbol ? "₹" : "";

  return `${isNegative ? "-" : ""}${symbol}${groupedWhole}${fracSuffix}`;
}

/**
 * Round an exact BigInt paise value to a scaled Indian currency unit.
 * Uses half-up rounding without floating-point arithmetic.
 */
function roundScaledUnit(absPaise, unitPaise, decimalPlaces) {
  const scaleFactor = 10n ** BigInt(decimalPlaces);

  return (
    (absPaise * scaleFactor + unitPaise / 2n) / unitPaise
  );
}

/**
 * Format a previously scaled BigInt value with the requested decimal places.
 */
function formatScaledValue(scaled, decimalPlaces) {
  const scaleFactor = 10n ** BigInt(decimalPlaces);

  const integerPart = (scaled / scaleFactor).toString();

  const fracRaw = (scaled % scaleFactor)
    .toString()
    .padStart(decimalPlaces, "0")
    .replace(/0+$/, "");

  return fracRaw ? `${integerPart}.${fracRaw}` : integerPart;
}

/**
 * Format exact BigInt paise into abbreviated Indian units (K, L, Cr)
 * using pure BigInt half-up rounding and boundary promotion.
 */
export function formatAbbreviatedInrFromPaise(
  paise,
  fallback = "Not Configured"
) {
  if (typeof paise !== "bigint") {
    return fallback;
  }

  const isNegative = paise < 0n;
  const abs = isNegative ? -paise : paise;
  const sign = isNegative ? "-" : "";

  if (abs < THOUSAND_PAISE) {
    return formatInrFromPaise(paise, fallback);
  }

  if (abs < LAKH_PAISE) {
    const scaledThousands = roundScaledUnit(
      abs,
      THOUSAND_PAISE,
      2
    );

    if (scaledThousands >= 10000n) {
      return `${sign}₹1 L`;
    }

    return `${sign}₹${formatScaledValue(scaledThousands, 2)}K`;
  }

  if (abs < CRORE_PAISE) {
    const scaledLakhs = roundScaledUnit(
      abs,
      LAKH_PAISE,
      2
    );

    if (scaledLakhs >= 10000n) {
      return `${sign}₹1 Cr`;
    }

    return `${sign}₹${formatScaledValue(scaledLakhs, 2)} L`;
  }

  const scaledCrores = roundScaledUnit(
    abs,
    CRORE_PAISE,
    3
  );

  return `${sign}₹${formatScaledValue(scaledCrores, 3)} Cr`;
}

/**
 * Format exact BigInt paise into compact Indian unit suffix only
 * (e.g. "10K", "1L", "10L", "8.2Cr") or empty string below ₹1,000.
 */
export function formatCompactUnitFromPaise(paise) {
  if (typeof paise !== "bigint") {
    return "";
  }

  const isNegative = paise < 0n;
  const abs = isNegative ? -paise : paise;
  const sign = isNegative ? "-" : "";

  if (abs < THOUSAND_PAISE) {
    return "";
  }

  if (abs < LAKH_PAISE) {
    const scaledThousands = roundScaledUnit(abs, THOUSAND_PAISE, 2);

    if (scaledThousands >= 10000n) {
      return `${sign}1L`;
    }

    return `${sign}${formatScaledValue(scaledThousands, 2)}K`;
  }

  if (abs < CRORE_PAISE) {
    const scaledLakhs = roundScaledUnit(abs, LAKH_PAISE, 2);

    if (scaledLakhs >= 10000n) {
      return `${sign}1Cr`;
    }

    return `${sign}${formatScaledValue(scaledLakhs, 2)}L`;
  }

  const scaledCrores = roundScaledUnit(abs, CRORE_PAISE, 3);

  return `${sign}${formatScaledValue(scaledCrores, 3)}Cr`;
}

/**
 * Format exact BigInt paise as full Indian rupee amount paired with
 * compact unit suffix when >= ₹1,000 (e.g. "₹10,000 (10K)", "₹8,20,00,000 (8.2Cr)").
 * Values below ₹1,000 (such as ₹10) remain plain full INR ("₹10").
 */
export function formatInrWithCompactFromPaise(
  paise,
  fallback = "Not Configured"
) {
  if (typeof paise !== "bigint") {
    return fallback;
  }

  const formattedInr = formatInrFromPaise(paise, fallback);
  const compactUnit = formatCompactUnitFromPaise(paise);

  if (!compactUnit) {
    return formattedInr;
  }

  return `${formattedInr} (${compactUnit})`;
}

/**
 * Compute exact 2-decimal percentage string from BigInt paise values.
 */
export function formatPercentageFromPaise(
  partPaise,
  totalPaise,
  fallback = "0.00%"
) {
  if (
    typeof partPaise !== "bigint" ||
    typeof totalPaise !== "bigint" ||
    totalPaise <= 0n
  ) {
    return fallback;
  }

  const isNegative = partPaise < 0n;
  const absPart = isNegative ? -partPaise : partPaise;
  const scaled = (absPart * 10000n + totalPaise / 2n) / totalPaise;
  const whole = scaled / 100n;
  const frac = (scaled % 100n).toString().padStart(2, "0");

  return `${isNegative ? "-" : ""}${whole}.${frac}%`;
}

/**
 * Compute numeric percentage clamped to [0, 100] for progress/donut visual rendering.
 */
export function getClampedPercentageNumber(partPaise, totalPaise) {
  if (
    typeof partPaise !== "bigint" ||
    typeof totalPaise !== "bigint" ||
    totalPaise <= 0n ||
    partPaise <= 0n
  ) {
    return 0;
  }

  const scaledBps = (partPaise * 10000n + totalPaise / 2n) / totalPaise;
  const clampedBps = scaledBps > 10000n ? 10000n : scaledBps;

  return Number(clampedBps) / 100;
}
