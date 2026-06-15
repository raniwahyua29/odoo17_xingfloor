/** @odoo-module */

import { GanttController } from "@web_gantt/gantt_controller";
import { patch } from "@web/core/utils/patch";

import { getDayGanttStartStop } from "./gantt_day_range";

/**
 * Align toolbar "New" with the visible Day window (07:00–23:59).
 * @see addons_enterprise/web_gantt/static/src/gantt_controller.js
 */
patch(GanttController.prototype, {
    onAddClicked() {
        const { focusDate, scale } = this.model.metaData;
        if (scale.id === "day") {
            const { start, stop } = getDayGanttStartStop(focusDate);
            const context = this.model.getDialogContext({ start, stop, withDefault: true });
            this.create(context);
            return;
        }
        return super.onAddClicked(...arguments);
    },
});
