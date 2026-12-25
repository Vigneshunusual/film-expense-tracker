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

// 7. ScheduleRefreshButton gives visible spin + checkmark feedback across screens 1-4
const refreshBtnSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleRefreshButton.jsx"),
  "utf8"
);
assert.match(refreshBtnSource, /MIN_SPIN_MS/);
assert.match(refreshBtnSource, /justRefreshed/);
for (const relPath of [
  "src/pages/schedules/ScheduleDashboard.jsx",
  "src/pages/schedules/ScheduleDetails.jsx",
  "src/pages/schedules/ShootingDayOverview.jsx",
  "src/pages/schedules/DepartmentEstimateEditor.jsx",
  "src/components/schedules/ScheduleRevisionsModal.jsx",
]) {
  const src = readFileSync(path.join(FRONTEND_ROOT, relPath), "utf8");
  assert.match(src, /ScheduleRefreshButton/);
}

// 8. Screen 3 ShootingInfoModals disable Save when no changes are made
const shootingInfoSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ShootingInfoModals.jsx"),
  "utf8"
);
assert.match(shootingInfoSource, /disabled=\{isSubmitting \|\| !hasChanges\}/);
assert.equal((shootingInfoSource.match(/hasChanges=\{hasChanges\}/g) || []).length, 5);
assert.equal((shootingInfoSource.match(/disabled=\{isSubmitting \|\| !canAddRow\}/g) || []).length, 4);
assert.equal((shootingInfoSource.match(/<ScheduleDeleteConfirmModal/g) || []).length, 4);

// 9. Screen 4 Department Notes Save button disables when no changes are made
const editorSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/schedules/DepartmentEstimateEditor.jsx"),
  "utf8"
);
assert.match(editorSource, /hasNotesChanges/);
assert.match(editorSource, /!hasNotesChanges/);
assert.match(editorSource, /filteredDepartments/);
assert.match(editorSource, /No matching departments, subcategories, or items/);

// 10. Screen 4 uses ScheduleDeleteConfirmModal across all delete actions (no window.confirm)
const deptCardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/DayDepartmentEstimateCard.jsx"),
  "utf8"
);
assert.match(deptCardSource, /<ScheduleDeleteConfirmModal/);
assert.doesNotMatch(deptCardSource, /window\.confirm/);
assert.match(deptCardSource, /disabled=\{removeDeptMutation\.isPending \|\| hasActiveItems\}/);
assert.match(deptCardSource, /hasSharedSubItem/);

const sharedCostsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/SharedCostsModal.jsx"),
  "utf8"
);
assert.match(sharedCostsSource, /<ScheduleDeleteConfirmModal/);
assert.doesNotMatch(sharedCostsSource, /window\.confirm/);

// 11. AddDayDepartmentModal renders 3-col responsive grid, Already Added disabled cards, and search filtering
const addDeptModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/AddDayDepartmentModal.jsx"),
  "utf8"
);
assert.match(addDeptModalSource, /const query = search\.trim\(\)\.toLowerCase\(\);/);
assert.match(addDeptModalSource, /searchableText\.includes\(query\)/);
assert.match(addDeptModalSource, /grid-cols-1 gap-2 overflow-y-auto.*sm:grid-cols-2 lg:grid-cols-3/);
assert.match(addDeptModalSource, /Already Added/);
assert.match(addDeptModalSource, /disabled=\{busy \|\| isAdded\}/);
assert.match(addDeptModalSource, /No departments found/);

console.log("ALL SCHEDULE FRONTEND REGRESSION ASSERTIONS PASSED");
