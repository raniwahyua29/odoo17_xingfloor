/** @odoo-module **/

import { registry } from "@web/core/registry";

function splitCombineRefresh(env, action) {
    const saleId = action.params?.sale_id;
    if (saleId) {
        env.services.action.doAction({
            type: 'ir.actions.act_window',
            res_model: 'sale.order',
            res_id: saleId,
            view_mode: 'form',
            views: [[false, 'form']], // penting!
            target: 'current',
        });
    }
    return Promise.resolve();
}

registry.category('actions').add('xingfloor_custom.split_combine_refresh', splitCombineRefresh);
