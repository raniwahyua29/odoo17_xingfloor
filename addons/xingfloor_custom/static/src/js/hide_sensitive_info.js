/** @odoo-module **/

import { KanbanController } from "@web/views/kanban/kanban_controller";
import { patch } from "@web/core/utils/patch";

const KanbanControllerPatch = {
    setup() {
        super.setup(...arguments);

        // Only execute when entering "stock.picking"
        if (this.props.resModel === "stock.picking") {
            this._executeOnViewLoad();
        }
    },

    _executeOnViewLoad() {

        const checkExist = setInterval(() => {
            const kanbanContainer = document.querySelector('.o_kanban_view');
            if (kanbanContainer) {
                clearInterval(checkExist); // Stop checking after first execution
                this._processKanbanCards(); // Run logic once
            }
        }, 500); // Check every 500ms until found
    },

    _processKanbanCards() {
        const cards = document.querySelectorAll('.oe_kanban_card');
        cards.forEach(card => {
            const woDetails = card.querySelector('.wo_details');
            if (!woDetails) return;

            const hideSensitiveInfoElement = card.querySelector('.hide_sensitive_info input[type="checkbox"]'); 
            const hideSensitiveInfoVal = hideSensitiveInfoElement?.hasAttribute("checked");

            if (hideSensitiveInfoVal) {
                const addressSpans = woDetails.querySelectorAll('.jobsite-address');
                addressSpans.forEach(span => {
                    span.style.display = 'none';
                });
            }
        });
    },
};

patch(KanbanController.prototype, KanbanControllerPatch);
