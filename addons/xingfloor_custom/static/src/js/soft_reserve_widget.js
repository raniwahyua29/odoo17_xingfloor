/** @odoo-module **/

import { registry } from "@web/core/registry";
import { usePopover } from "@web/core/popover/popover_hook";
import { Component } from "@odoo/owl";

export class SoftReservePopover extends Component {
    setup() {
    }
}
SoftReservePopover.template = "xingfloor_custom.SoftReservePopover";

export class SoftReserveWidget extends Component {
    setup() {
        this.popover = usePopover(this.constructor.components.Popover, { position: "top" });
    }
    
    get calcData() {
        const rawData = this.props.record.data.soft_reserve_widget_data;
        console.log(this.props.record, 'RECORD==================')
        if (!rawData) return {};
        try {
            return JSON.parse(rawData);
        } catch (e) {
            return {};
        }
    }

    showPopup(ev) {
        if (Object.keys(this.calcData).length > 0) {
            this.popover.open(ev.currentTarget, {
                record: this.props.record,
                calcData: this.calcData,
            });
        }
    }
}

SoftReserveWidget.components = { Popover: SoftReservePopover };
SoftReserveWidget.template = "xingfloor_custom.SoftReserveWidget";

export const softReserveWidget = {
    component: SoftReserveWidget,
};

registry.category("view_widgets").add("soft_reserve_widget", softReserveWidget);
