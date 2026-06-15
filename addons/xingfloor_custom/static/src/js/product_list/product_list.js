/** @odoo-module */

import { ProductList } from "@sale_product_configurator/js/product_list/product_list";
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";

ProductList.props = {
    ...ProductList.props,
    is_supply_and_install: { type: Boolean, optional: true },
    is_single_variant: { type: Boolean, optional: false },
    supply_install_type_id: { type: Number, optional: true },
    area_type: { type: [String, Boolean], optional: true },
}

patch(ProductList.prototype, {
    /**
     * Return the total of the product in the list, in the currency of the sale.order.
     *
     * @return {String} - The sum of all items in the list, in the currency of the sale.order.
     */
    getFormattedTotal() {
        const totalPrice = this.props.products.reduce((total, product) => {
            if (product.parent_product_tmpl_ids && product.parent_product_tmpl_ids.length > 0) {
                product.price = 0;
            }
            return total + (product.price * product.quantity);
        }, 0);
        
        return formatCurrency(totalPrice, this.env.currencyId);
    }
});