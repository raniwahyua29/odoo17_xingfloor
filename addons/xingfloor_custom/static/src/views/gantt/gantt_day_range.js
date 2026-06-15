/** @odoo-module */

/**
 * Visible time window in Gantt "Day" scale (local time).
 * Inclusive: 07:00:00.000 through 23:59:59.999; hours 0–6 are not shown.
 */
const VISIBLE_DAY_START_HOUR = 7;
const VISIBLE_DAY_END_HOUR = 23;

/**
 * @param {import("luxon").DateTime} focusDate
 * @returns {{ start: import("luxon").DateTime, stop: import("luxon").DateTime }}
 */
export function getDayGanttStartStop(focusDate) {
    const day = focusDate.startOf("day");
    return {
        start: day.set({
            hour: VISIBLE_DAY_START_HOUR,
            minute: 0,
            second: 0,
            millisecond: 0,
        }),
        stop: day.set({
            hour: VISIBLE_DAY_END_HOUR,
            minute: 59,
            second: 59,
            millisecond: 999,
        }),
    };
}

/**
 * Mutates gantt `meta` so that Day scale shows only 07:00–23:59.
 * @param {Record<string, any> | null | undefined} meta
 */
export function applyDayGanttVisibleWindow(meta) {
    if (meta?.scale?.id !== "day" || !meta.focusDate) {
        return;
    }
    const { start, stop } = getDayGanttStartStop(meta.focusDate);
    meta.startDate = start;
    meta.stopDate = stop;
}
