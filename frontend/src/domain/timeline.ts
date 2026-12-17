export const LAST_YEAR = 50;
export const FRAME_COUNT = LAST_YEAR + 1;
export const NO_POLICY_EFFECT = "政策尚未产生影响，政策干预情景与基准情景相同";

// 第 N 年末仍沿用基准规则，第 N+1 年末是首个受影响的快照。
export function yearsActive(year: number, policyYear: number) {
  return Math.max(0, year - policyYear);
}

export function isAffected(year: number, policyYear: number) {
  return yearsActive(year, policyYear) > 0;
}

export function referenceYear(policyYear: number) {
  return policyYear;
}

export function firstAffectedYear(policyYear: number) {
  return policyYear + 1;
}

// 拖动保留小数位置，读取统计数据时只使用已结束的整年。
export function clampTimelinePosition(position: number) {
  return Math.max(0, Math.min(position, LAST_YEAR));
}

export function observationYear(policyYear: number, elapsed: number) {
  return clampTimelinePosition(referenceYear(policyYear) + elapsed);
}

export function policyTimingHint(policyYear: number) {
  const first = firstAffectedYear(policyYear);
  return "影响最早体现在第 " + first + " 年末" + (first > LAST_YEAR ? "（超出观测期）" : "");
}

// 游标可连续移动，政策影响只在跨入首个完成结算的快照时切换。
export function crossesPolicyBoundary(previous: number, next: number, policyYear: number) {
  return !isAffected(Math.floor(previous), policyYear) && isAffected(Math.floor(next), policyYear);
}

export function snapshotProgress(position: number, policyYear: number | null) {
  const year = Math.floor(position);
  return policyYear !== null && year === referenceYear(policyYear) ? 0 : position - year;
}
