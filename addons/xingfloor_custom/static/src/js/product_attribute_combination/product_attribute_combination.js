/** @odoo-module */

import { Component, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class ProductAttributeCombination extends Component {
    static template = "xingfloor_custom.productAttributeCombination";
    static props = {
        productTmplId: Number,
        variants: {
            type: Array,
            element: {
                type: Object,
                shape: {
                    product_id: [Number, Boolean],
                    attributes: Array,
                    quantity: Number,
                    forecasted_qty: { type: Number, optional: true },
                    forecasted_uom: { type: String, optional: true },
                }
            },
            optional: true
        },
        optional: Boolean
    }

    setup() {
        this.orm = useService("orm");

        onWillStart(async () => {
            if (!this.props.variants || !this.props.variants.length) return;

            const variantIds = this.props.variants
                .map(v => v.product_id)
                .filter(id => id);
            if (!variantIds.length) return;

            const result = await this.orm.read('product.product', variantIds, ['virtual_available', 'uom_id']);
            const forecastMap = {};
            for (const r of result) {
                forecastMap[r.id] = {
                    forecasted_qty: r.virtual_available,
                    forecasted_uom: r.uom_id[1],
                };
            }

            this.props.variants.forEach(v => {
                if (v.product_id && forecastMap[v.product_id]) {
                    v.forecasted_qty = forecastMap[v.product_id].forecasted_qty;
                    v.forecasted_uom = forecastMap[v.product_id].forecasted_uom;
                } else {
                    v.forecasted_qty = 0;
                    v.forecasted_uom = '';
                }
            });
        });
    }

    setQuantity(event, variant){
        let quantity = Number(event.target.value)
        quantity = quantity < 0 ? 0 : quantity
        event.target.value = quantity
        this.env.setQuantity(this.props.productTmplId, quantity, variant)
    }
}
