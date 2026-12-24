import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  formatScheduleDate,
  formatScheduleDateRange,
  getScheduleStatusMeta,
} from "../src/utils/scheduleUtils.js";

const FRONTEND_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

// 1. Date & status utility assertions
assert.equal(formatScheduleDate("2026-12-25"), "25 Dec 2026");
assert.equal(formatScheduleDate(null, "Not set"), "Not set");
assert.equal(formatScheduleDate("", "Not set"), "Not set");
assert.equal(
  formatScheduleDateRange(null, null),
  "Dates not scheduled"
);
assert.equal(getScheduleStatusMeta("PLANNED").label, "Planned");
assert.equal(getScheduleStatusMeta("ACTIVE").label, "Active");

// 2. ScheduleFormModal supports Schedule Start Date in Create & Edit modes
const formModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleFormModal.jsx"),
  "utf8"
);
assert.match(formModalSource, /Schedule Start Date \(Optional\)/);
assert.match(formModalSource, /id="schedule-start-date-input"/);
assert.match(formModalSource, /type="date"/);
assert.match(formModalSource, /startDate !== initialStartDate/);
assert.match(formModalSource, /start_date:\s*startDate\s*\|\|\s*null/);
assert.match(formModalSource, /Clear Date/);

// 3. ScheduleDetails header displays Start Date cleanly without redundant "Dates not scheduled"
const detailsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/schedules/ScheduleDetails.jsx"),
  "utf8"
);
assert.match(detailsSource, /Start Date:/);
assert.match(
  detailsSource,
  /formatScheduleDate\(schedule\.start_date,\s*"Not set"\)/
);
assert.doesNotMatch(detailsSource, /formatScheduleDateRange/);

// 4. ScheduleCard displays optional Start Date and hides "Dates not scheduled" when start_date exists
const cardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleCard.jsx"),
  "utf8"
);
assert.match(cardSource, /schedule\.start_date/);
assert.match(cardSource, /Start Date:\s*\{formatScheduleDate\(schedule\.start_date\)\}/);
assert.match(cardSource, /!schedule\.start_date/);

// 5. AddExtensionDaysModal disables submit when extension day count is invalid
const extensionModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/AddExtensionDaysModal.jsx"),
  "utf8"
);
assert.match(extensionModalSource, /noValidate/);
assert.match(extensionModalSource, /disabled=\{isSubmitting \|\| !isCountValid\}/);

// 6. Global CSS sets color-scheme: dark so native date picker icons stay visible in dark mode
const indexCssSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/index.css"),
  "utf8"
);
assert.match(indexCssSource, /color-scheme:\s*dark;/);

console.log("ALL SCHEDULE FRONTEND REGRESSION ASSERTIONS PASSED");
