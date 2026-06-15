/** @odoo-module */

import { GanttModel } from "@web_gantt/gantt_model";
import { patch } from "@web/core/utils/patch";

import { applyDayGanttVisibleWindow } from "./gantt_day_range";

/**
 * Shrink the visible Gantt range for the Day scale to 07:00–23:59 so
 * `computeColumns()` and `_getDomain()` match the on-screen hours.
 * @see addons_enterprise/web_gantt/static/src/gantt_model.js
 */
patch(GanttModel.prototype, {
    _buildMetaData() {
        const result = super._buildMetaData(...arguments);
        applyDayGanttVisibleWindow(this._nextMetaData);
        return result;
    },
});
