/** @odoo-module **/

import { registry } from '@web/core/registry';
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { useState, useRef } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class StockKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.actionService = useService("action");
        this.state = useState({ selectedDate: '' });
    }

    set selectedDate(value) {
        this.state.selectedDate = value;
    }
    get selectedDate() {
        return this.state.selectedDate;
    }

    onConfirmDate() {
        this.actionService.doAction({
            type: 'ir.actions.act_window',
            res_model: 'xf.select.date.wizard',
            name: 'Choose Date',
            view_mode: 'form',
            views: [[false, 'form']],
            target: 'new',
        });
    }
    clearDateFilter() {
        this.actionService.doAction("xingfloor_custom.xingfloor_driver_worker_action_dashboard");
    }
}

StockKanbanController.template = "xingfloor_custom.kanban.Buttons";

export const customStockKanbanController = {
    ...kanbanView,
    Controller: StockKanbanController,
};

registry.category("views").add("button_in_kanban", customStockKanbanController);
