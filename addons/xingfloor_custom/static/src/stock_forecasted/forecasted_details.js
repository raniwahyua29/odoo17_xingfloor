/** @odoo-module **/

import { ForecastedDetails } from '@stock/stock_forecasted/forecasted_details';
import { patch } from "@web/core/utils/patch";

patch(ForecastedDetails.prototype, {
    async onClickChangeReserve(modelName, docs) {
        console.log(this, 'this===========')
        const checked = document.getElementById('reserveOrderSwitch').checked;
        const rows = document.getElementsByClassName('o_line_row');

        for (const row of rows) {
            if (checked) {
                // Hide non-reserve
                if (row.classList.contains('not-reserve')) {
                    row.classList.add('d-none');
                } else {
                    row.classList.remove('d-none');
                }
            } else {
                // Show all back
                row.classList.remove('d-none');
            }
        }
    }
});