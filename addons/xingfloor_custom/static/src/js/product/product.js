/** @odoo-module */

import { Product } from "@sale_product_configurator/js/product/product";
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";
import { ProductAttributeCombination } from "../product_attribute_combination/product_attribute_combination";

Product.props = {
    ...Product.props,
    supply_install_type_id: { type: [Number, Boolean], optional: true },
    supply_install_ids: { type: [Array, Boolean], optional: true },
    is_supply_and_install: { type: Boolean, optional: true },
    product_tmpl_name: { type: String, optional: true },
    variants: { type: Object, optional: true },
    optional_from_popover: { type: Boolean, optional: true },
    area_type: { type: [String, Boolean], optional: true },
    forecasted_qty: { type: [Number, Boolean], optional: true },
    forecasted_uom: { type: [String, Boolean], optional: true },
}

Product.components = { ...Product.components, ProductAttributeCombination }

patch(Product.prototype, {

    setup() {
        super.setup(...arguments);
        const supply_install_ids = this.props.supply_install_ids;

        if (supply_install_ids) {
            if (supply_install_ids.length) {
                this.props.supply_install_type_id = supply_install_ids[0].id;
                this.env.setInstallationType(this.props.product_tmpl_id, parseFloat(this.props.supply_install_type_id))
            }
        }

    },
    /**
     * Return the price, in the format of the given currency.
     *
     * @return {String} - The price, in the format of the given currency.
     */

    getFormattedPrice() {
        if (this.props.parent_product_tmpl_ids && this.props.parent_product_tmpl_ids.length > 0) {
            this.props.price = 0;
        }
        return formatCurrency(this.props.price, this.env.currencyId);
    },

    setInstallationType(event) {
        this.env.setInstallationType(this.props.product_tmpl_id, parseFloat(event.target.value))
        this.props.supply_install_type_id = Number(event.target.value)
    },

    setAreaType(event) {
        console.log(this.props.supply_install_ids, 'dd')
        this.env.setAreaType(this.props.product_tmpl_id, event.target.value)
        this.props.area_type = event.target.value
    },

    computeVariants(lines) {
        const values = lines.map(line => line.attribute_values);
        return this.cartesianProduct(values);
    },

    cartesianProduct(arr) {
        return arr.reduce(
            (a, b) => a.flatMap(d => b.map(e => [...d, e])),
            [[]]
        );
    }
});