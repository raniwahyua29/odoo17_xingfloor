/** @odoo-module */

import { ProductConfiguratorDialog } from "@sale_product_configurator/js/product_configurator_dialog/product_configurator_dialog";
import { Component, onWillStart, useState, useSubEnv } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";

ProductConfiguratorDialog.props = {
    ...ProductConfiguratorDialog.props,
    is_supply_and_install: { type: Boolean, optional: true },
    supplyInstallId: { type: [Number, Boolean], optional: true },
    areaType: { type: [String, Boolean], optional: true },
};

patch(ProductConfiguratorDialog.prototype, {
    /**
     * Add product in the list, in the `sale.order.line`.
     */

    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
        useSubEnv({
            setInstallationType: this._setInstallationType.bind(this),
            setAreaType: this._setAreaType.bind(this),
        });

        onWillStart(async () => {
            const { products, optional_products } = await this._loadData(this.props.edit);

            this.state.products = products;
            this.state.optionalProducts = optional_products;

            // ---------- PRODUCTS ----------
            const productIds = products.filter(p => p.id).map(p => p.id);
            if (productIds.length) {
                const result = await this.orm.read("product.product", productIds, ["virtual_available", "uom_id"]);
                const forecastedMap = {};
                for (const r of result) {
                    forecastedMap[r.id] = {
                        forecasted_qty: r.virtual_available,
                        forecasted_uom: r.uom_id[1],
                    };
                }
                this.state.products = products.map(p => {
                    if (p.id && (!p.attribute_lines || !p.attribute_lines.length)) {
                        // hanya produk final (tanpa variant) yang punya forecast
                        return {
                            ...p,
                            forecasted_qty: forecastedMap[p.id]?.forecasted_qty ?? 0,
                            forecasted_uom: forecastedMap[p.id]?.forecasted_uom ?? "",
                        };
                    }
                    return { ...p, forecasted_qty: 0, forecasted_uom: "" };
                });
            }

            // ---------- OPTIONAL PRODUCTS ----------
            const optionalIds = optional_products.filter(p => p.id).map(p => p.id);
            if (optionalIds.length) {
                const result = await this.orm.read("product.product", optionalIds, ["virtual_available", "uom_id"]);
                const forecastedMap = {};
                for (const r of result) {
                    forecastedMap[r.id] = {
                        forecasted_qty: r.virtual_available,
                        forecasted_uom: r.uom_id[1],
                    };
                }
                this.state.optionalProducts = optional_products.map(p => {
                    if (p.id && (!p.attribute_lines || !p.attribute_lines.length)) {
                        return {
                            ...p,
                            forecasted_qty: forecastedMap[p.id]?.forecasted_qty ?? 0,
                            forecasted_uom: forecastedMap[p.id]?.forecasted_uom ?? "",
                        };
                    }
                    return { ...p, forecasted_qty: 0, forecasted_uom: "" };
                });
            }

            // ---------- custom setup ----------
            const index = this.state.products.findIndex(p => p.product_tmpl_id === this.props.productTemplateId);
            if (index !== -1) {
                this.state.products[index] = {
                    ...this.state.products[index],
                    area_type: this.props.areaType,
                    supply_install_type_id: this.props.supplyInstallId,
                };
            }

            for (const customValue of this.props.customAttributeValues) {
                this._updatePTAVCustomValue(
                    this.env.mainProductTmplId,
                    customValue.ptavId,
                    customValue.value
                );
            }

            this.state.isSingleVariant = [...this.state.products, ...this.state.optionalProducts].every(product => product.variants.length > 1);

            this._checkExclusions(this.state.products[0]);
        });
    },

    _setInstallationType(productTmplId, supply_install_type_id) {
        const product = this._findProduct(productTmplId);
        this.props.supplyInstallId = Number(supply_install_type_id)
        product.supply_install_type_id = supply_install_type_id
    },

    _setAreaType(productTmplId, area_type) {
        const product = this._findProduct(productTmplId);
        this.props.areaType = area_type
        product.area_type = area_type;
    },

    /**
 * Set the quantity of the product to a given value.
 *
 * If the value is less than or equal to zero, the product is removed from the product list
 * instead, unless it is the main product, in which case the changes are ignored.
 *
 * @param {Number} productTmplId - The product template id, as a `product.template` id.
 * @param {Number} quantity - The new quantity of the product.
 */

    async _setQuantity(productTmplId, quantity, attributeIds = false) {
        if (quantity <= 0 && !attributeIds) {
            if (productTmplId === this.env.mainProductTmplId) {
                const product = this._findProduct(productTmplId);
                const { price } = await this._updateCombination(product, 1);
                product.quantity = 1;
                product.price = parseFloat(price);
                return;
            };
            this._removeProduct(productTmplId);
        } else {
            const product = this._findProduct(productTmplId);
            if (product.attribute_lines.length > 0) {
                for (const variant of product.variants) {
                    const variantIds = variant.attributes.map(v => v.id)

                    const isMatch = attributeIds.every(id => variantIds.includes(id))
                    if (isMatch) {
                        variant.quantity = quantity
                    }
                }
            } else {
                const { price } = await this._updateCombination(product, Number(quantity));
                product.price = parseFloat(price);
                product.quantity = Number(quantity);
            }

            // if (product.attribute_lines.length && attributeId && ptavId) {
            //     const attrProduct = product.attribute_lines.find(attr => attr.id == attributeId)
            //     if (attrProduct) {
            //         const attrValue = attrProduct.attribute_values.find(attr => attr.id == ptavId)
            //         attrValue.quantity = quantity <= 0 ? 0 : quantity
            //     }
            // }

        }
    },
    async _loadVariantQuantities(productTemplateId) {
        const productVariants = await this.rpc({
            model: 'product.product',
            method: 'search_read',
            domain: [['product_tmpl_id', '=', productTemplateId]],
            fields: ['id', 'name', 'forecasted_qty'],
        });
        return productVariants;
    },
    /**
     * Confirm the current combination(s).
     *
     * @return {undefined}
     */
    async onConfirm() {
        if (!this.isPossibleConfiguration()) return;
        // Create the products with dynamic attributes
        for (const product of this.state.products) {
            if (
                !product.id &&
                product.attribute_lines.some(ptal => ptal.create_variant === "dynamic")
            ) {
                const productId = await this._createProduct(product);
                product.id = parseInt(productId);
            }
        }

        const result = await this.props.save(
            this.state.products.find(
                p => p.product_tmpl_id === this.env.mainProductTmplId
            ),
            this.state.products.filter(
                p => p.product_tmpl_id !== this.env.mainProductTmplId
            ),
        );

        if (result) this.props.close()
    }

    // async addProductToQuotation() {
    //     if (!this.isPossibleConfiguration()) return;
    //     // Create the products with dynamic attributes
    //     for (const product of this.state.products) {
    //         if (
    //             !product.id &&
    //             product.attribute_lines.some(ptal => ptal.create_variant === "dynamic")
    //         ) {
    //             const productId = await this._createProduct(product);
    //             product.id = parseInt(productId);
    //         }
    //     }

    //     await this.props.save(
    //         this.state.products.find(
    //             p => p.product_tmpl_id === this.env.mainProductTmplId
    //         ),
    //         this.state.products.filter(
    //             p => p.product_tmpl_id !== this.env.mainProductTmplId
    //         ),
    //     );
    // },

    // async onClose(){
    //     this.props.close();
    // },
});