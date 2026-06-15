/** @odoo-module **/

import { GanttPopover } from "@web_gantt/gantt_popover";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";

patch(GanttPopover.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
    },

    async onCustomAction(actionType) {
        const recordId = this.props.context.id;

        if (actionType === 'view') {
            const action = await this.orm.call("planning.slot", "action_view_details", [recordId]);

            // Cek apakah action adalah object dan bukan null/false
            if (action && typeof action === 'object') {
                this.actionService.doAction(action);
            } else {
                console.error("Python did not return a valid action dictionary");
            }
        }
        if (actionType === 'split_combine') {
            const action = await this.orm.call("planning.slot", "action_split_combine", [recordId]);

            if (action && typeof action === 'object') {
                this.actionService.doAction(action);
            }
        }
        if (actionType === 'open_send_instruction') {
            if (!recordId) {
                console.error('No recordId found');
                return;
            }
            const action = await this.orm.call(
                "planning.slot",
                "action_open_send_instruction",
                [[recordId]],
                {}
            );
            if (action && typeof action === 'object') {
                this.actionService.doAction(action, {
                    onClose: () => {
                        // Trigger reload via action controller
                        this.actionService.doAction({
                            type: 'ir.actions.client',
                            tag: 'soft_reload',
                        });
                    }
                });
            }
            return;
        }
        if (actionType === 'bring_together') {
            if (!recordId) {
                console.error('No recordId found');
                return;
            }
            const action = await this.orm.call(
                "planning.slot",
                "action_set_bring_together",
                [recordId]
            );
            if (action && typeof action === 'object') {
                this.actionService.doAction(action);
            }
        }
        this.props.close();
    }
});