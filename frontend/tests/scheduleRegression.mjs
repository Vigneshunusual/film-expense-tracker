import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  computePeriodCostPreview,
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
assert.match(formModalSource, /Boolean\(liveNameError\)/);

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

// 12. Phase 3 Screen 4: Chennai-Puducherry travel-day calculation preview parity
const puducherryPreview = computePeriodCostPreview({
  calculationMode: "DAYS_RATE",
  chargeableDayRule: "HALF_TRAVEL_DAYS",
  periodStartDate: "2026-12-02",
  periodEndDate: "2026-12-08",
  rate: "5000",
});
assert.equal(puducherryPreview.resolvedEngagement, 7);
assert.equal(puducherryPreview.resolvedQuantity, 8);
assert.equal(puducherryPreview.baseAmount, 40000);
assert.equal(puducherryPreview.estimatedAmount, 40000);

// Hold days + extension parity
const extendedArtistPreview = computePeriodCostPreview({
  calculationMode: "DAYS_RATE",
  chargeableDayRule: "MANUAL",
  isManualQuantityOverride: true,
  quantity: "5",
  rate: "4000",
  holdDays: "2",
  holdRate: "1500",
  extensionAmount: "5000",
});
assert.equal(extendedArtistPreview.baseAmount, 20000);
assert.equal(extendedArtistPreview.holdAmount, 3000);
assert.equal(extendedArtistPreview.extensionAmount, 5000);
assert.equal(extendedArtistPreview.estimatedAmount, 28000);

// 13. Phase 3 Screen 4 UI contracts: 4 tabs, 3-col layout, Workflow A + B, Period Costs, Zero Purple
assert.match(editorSource, /Department Estimates/);
assert.match(editorSource, /Production Estimates/);
assert.match(editorSource, /Shared Costs/);
assert.match(editorSource, /Revision History/);
assert.match(editorSource, /PeriodCostsSection/);
assert.match(editorSource, /<AddDayDepartmentModal/);
assert.match(deptCardSource, /Add for Multiple Days/);
assert.match(deptCardSource, /Add Production Estimate/);
assert.match(deptCardSource, /Repeat to Other Days/);

const repeatModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/RepeatEstimateItemModal.jsx"),
  "utf8"
);
assert.match(repeatModalSource, /source_estimate_item_id:\s*Number\(sourceItem\.id\)/);
assert.match(repeatModalSource, /include_amounts:\s*Boolean\(includeAmounts\)/);
assert.match(repeatModalSource, /else if \(isWorkflowB\)/);
assert.match(repeatModalSource, /payload\.shooting_day_ids = rangeTargetIds;/);
assert.match(repeatModalSource, /payload\.starting_day_id = Number\(startingDayId\);/);

const periodCostsSectionSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/PeriodCostsSection.jsx"),
  "utf8"
);
assert.doesNotMatch(periodCostsSectionSource, /setLastSignal/);
assert.match(periodCostsSectionSource, /externalCreateOpen/);

const periodModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/PeriodCostModal.jsx"),
  "utf8"
);
assert.match(periodModalSource, /recalculate_quantity/);
assert.match(periodModalSource, /is_manual_quantity_override/);

const extendModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ExtendPeriodCostModal.jsx"),
  "utf8"
);
assert.match(extendModalSource, /override_rate/);
assert.match(extendModalSource, /use_existing_rate/);

for (const screen4File of [
  "src/pages/schedules/DepartmentEstimateEditor.jsx",
  "src/pages/schedules/ScheduleDetails.jsx",
  "src/components/schedules/ScheduleSummaryTab.jsx",
  "src/components/schedules/ExtensionImpactModal.jsx",
  "src/components/schedules/DayDepartmentEstimateCard.jsx",
  "src/components/schedules/PeriodCostsSection.jsx",
  "src/components/schedules/PeriodCostModal.jsx",
  "src/components/schedules/ExtendPeriodCostModal.jsx",
  "src/components/schedules/RepeatEstimateItemModal.jsx",
  "src/components/schedules/Screen4TabViews.jsx",
  "src/components/schedules/ScheduleRevisionsModal.jsx",
  "src/utils/scheduleUtils.js",
]) {
  const src = readFileSync(path.join(FRONTEND_ROOT, screen4File), "utf8");
  assert.doesNotMatch(src, /\b(purple|violet|indigo|fuchsia)-/);
}

// 14. Phase 4 Screen 2 Summary & Extension Impact integration
const summaryTabSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleSummaryTab.jsx"),
  "utf8"
);
assert.match(summaryTabSource, /Shooting Day Estimates/);
assert.match(summaryTabSource, /Production Period Estimates/);
assert.match(summaryTabSource, /Shared Costs \(Package Total\)/);
assert.match(summaryTabSource, /Schedule Total/);
assert.match(summaryTabSource, /Production Period & One-Time Estimates/);
assert.match(summaryTabSource, /item\.scope === "PERIOD_COST"/);

const extensionImpactSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ExtensionImpactModal.jsx"),
  "utf8"
);
assert.match(extensionImpactSource, /useApplyExtensionImpact/);
assert.match(extensionImpactSource, /Skip for Now/);
assert.match(extensionImpactSource, /Apply Selected Extensions/);

assert.match(detailsSource, /<ExtensionImpactModal/);
assert.match(detailsSource, /sharedCosts=\{sharedCosts\}/);

// 15. Screen 4 Day Switcher matches canonical App.jsx route /schedule/:scheduleId/days/:dayId/estimate
const appSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/App.jsx"),
  "utf8"
);
assert.match(appSource, /path="\/schedule\/:scheduleId\/days\/:dayId\/estimate"/);
assert.match(editorSource, /navigate\(`\/schedule\/\$\{scheduleId\}\/days\/\$\{prevDay\.id\}\/estimate`\)/);
assert.match(editorSource, /navigate\(`\/schedule\/\$\{scheduleId\}\/days\/\$\{nextDay\.id\}\/estimate`\)/);
assert.doesNotMatch(editorSource, /\/days\/\$\{(?:prevDay|nextDay)\.id\}\/estimates/);

// 16. Screen 4 full main spreadsheet + compact collapsible right rail & Expand/Collapse All
assert.match(editorSource, /grid-cols-\[minmax\(0,1fr\)_300px\]/);
assert.match(editorSource, /isSummaryCollapsed/);
assert.match(editorSource, /Hide Summary/);
assert.match(editorSource, /Show Summary/);
assert.match(editorSource, /Expand All/);
assert.match(editorSource, /Collapse All/);
assert.doesNotMatch(deptCardSource, /setLastAddItemSignal/);

// 17. Separate Hire and Batta Layouts & Persistent Custom Fields (+ Add Field)
const scheduleUtilsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/utils/scheduleUtils.js"),
  "utf8"
);
assert.match(scheduleUtilsSource, /detectSubcategoryLayout/);
assert.match(scheduleUtilsSource, /BATTA_STANDARD_ALLOWANCES/);
assert.match(scheduleUtilsSource, /extractBattaAllowances/);
assert.match(scheduleUtilsSource, /buildBattaComponentsPayload/);

const {
  detectSubcategoryLayout,
  computeEstimateItemPreview,
  buildBattaComponentsPayload,
} = await import("../src/utils/scheduleUtils.js");

assert.equal(detectSubcategoryLayout({ name: "Camera Hire" }), "HIRE");
assert.equal(detectSubcategoryLayout({ name: "Camera Batta" }), "BATTA");

// Batta math check: (1.5 * 4000) + 200 + 120 + 120 + 120 + 300 = 6860 (allowances not multiplied by 1.5)
const battaPreview = computeEstimateItemPreview({
  calculationMode: "MULTI_COMPONENT",
  baseMode: "CALL_SHEET_RATE",
  quantity: "1.5",
  rate: "4000",
  components: buildBattaComponentsPayload({
    conveyance: "200",
    bfWithout: "120",
    lWithout: "120",
    dinWithout: "120",
  }),
  customFields: [{ key: "cf_night_allowance", label: "Night Allowance", effect: "ADDITIVE" }],
  customFieldValues: { cf_night_allowance: "300" },
});
assert.equal(battaPreview.baseAmount, 6000);
assert.equal(battaPreview.componentsTotal, 560);
assert.equal(battaPreview.customFieldsDelta, 300);
assert.equal(battaPreview.estimatedAmount, 6860);

const hirePreview = computeEstimateItemPreview({
  calculationMode: "QUANTITY_RATE",
  quantity: "1",
  rate: "15000",
  customFields: [
    { key: "cf_rental_days", label: "Rental Days", effect: "INFO" },
    { key: "cf_transport", label: "Transport", effect: "ADDITIVE" },
    { key: "cf_discount", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: {
    cf_rental_days: "3",
    cf_transport: "500",
    cf_discount: "200",
  },
});
assert.equal(hirePreview.estimatedAmount, 15300);

const customFieldModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/SubcategoryCustomFieldModal.jsx"),
  "utf8"
);
assert.doesNotMatch(customFieldModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.match(customFieldModalSource, /Add Field/);
assert.match(deptCardSource, /renderHireTable/);
assert.match(deptCardSource, /renderBattaTable/);
assert.match(deptCardSource, /BF Without/);
assert.match(deptCardSource, /Per Call Sheet/);
assert.match(deptCardSource, /overflow-x-auto/);
const itemModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/EstimateItemModal.jsx"),
  "utf8"
);
assert.doesNotMatch(itemModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.match(itemModalSource, /Person Batta Layout/);
assert.match(itemModalSource, /Equipment Hire Layout/);

console.log("ALL SCHEDULE FRONTEND REGRESSION ASSERTIONS PASSED");
