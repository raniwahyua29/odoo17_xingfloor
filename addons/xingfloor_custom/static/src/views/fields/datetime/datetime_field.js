/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { DateTimeField } from "@web/views/fields/datetime/datetime_field";
import { patch } from "@web/core/utils/patch";

patch(DateTimeField.prototype, {
	/**
     * @param {number} valueIndex
     */
    async ClickDatetime(showSeparator) {
        const data = this.props.record.data;
        const resModel = this.props.record.model.config.resModel;
        const activeModel = this.props.record.model.config.context.active_model;
        const rescheduleType = this.props.record.model.config.context.reschedule_type;
        var name = ''
        if (this.props && this.props.name) {
            name = this.props.name;
        }

        if (rescheduleType == 'delivery' || activeModel == 'stock.picking') {
            name = 'delivery_date';
        }

        if (rescheduleType == 'installation' || activeModel == 'project.task' ) {
            name = 'installation_date';
        }

        if (data && (name == 'postpone_request_date' || name == 'scheduled_date') && resModel == 'stock.picking') {
            this.state.fieldName = 'delivery_date';
            this.state.resModel = resModel;
        }

        if (data && name == 'postpone_request_date' && resModel == 'project.task') {
            this.state.fieldName = 'installation_date';
            this.state.resModel = resModel;
        }

        if (data && name == 'est_delivery_date' && resModel == 'sale.order') {
            this.state.fieldName = 'delivery_date';
            this.state.resModel = resModel;
        }

        if (data && name == 'delivery_date' &&
            (
                (resModel == 'sale.order') ||
                (resModel == 'xf.sales.order.delivery.wizard') ||
                (resModel == 'xf.reschedule.from.picking.wizard') ||
                (resModel == 'xf.reschedule.reason.wizard') ||
                (resModel == 'xf.request.postpone.wizard') ||
                (resModel == 'xf.request.postpone.from.sale.wizard') ||
                (resModel === 'xf.create.sale.wizard')
            )
        ) {
            this.state.fieldName = name;
            this.state.resModel = resModel;
        }

        if (data && name == 'installation_date' &&
            (
                (resModel == 'sale.order') ||
                (resModel == 'xf.sales.order.installation.wizard') ||
                (resModel == 'xf.reschedule.from.task.wizard') ||
                (resModel == 'xf.reschedule.wo.from.picking.wizard') ||
                (resModel == 'xf.reschedule.reason.wizard') ||
                (resModel == 'xf.request.postpone.wizard') ||
                (resModel == 'xf.add.survey.wizard') ||
                (resModel == 'xf.site.survey') || 
                (resModel == 'xf.request.postpone.from.sale.wizard') ||
                (resModel === 'xf.create.sale.wizard')
            )
        ) {
            this.state.fieldName = name;
            this.state.resModel = resModel;
        }
    }
});