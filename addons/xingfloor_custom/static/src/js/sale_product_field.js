/** @odoo-module */

import { SaleOrderLineProductField } from '@sale/js/sale_product_field';
import { serializeDateTime } from "@web/core/l10n/dates";
import { x2ManyCommands } from "@web/core/orm_service";
import { WarningDialog } from "@web/core/errors/error_dialogs";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ProductConfiguratorDialog } from "@sale_product_configurator/js/product_configurator_dialog/product_configurator_dialog";

async function applyProduct(record, product) {

    // handle custom values & no variants
    const customAttributesCommands = [
        x2ManyCommands.set([]),  // Command.clear isn't supported in static_list/_applyCommands
    ];

    for (const ptal of product.attribute_lines) {
        const selectedCustomPTAV = ptal.attribute_values.find(
            ptav => ptav.is_custom && ptal.selected_attribute_value_ids.includes(ptav.id)
        );
        if (selectedCustomPTAV) {
            customAttributesCommands.push(
                x2ManyCommands.create(undefined, {
                    custom_product_template_attribute_value_id: [selectedCustomPTAV.id, "we don't care"],
                    custom_value: ptal.customValue,
                })
            );
        };
    }

    const noVariantPTAVIds = product.attribute_lines.filter(
        ptal => ptal.create_variant === "no_variant"
    ).flatMap(ptal => ptal.selected_attribute_value_ids);


    var isOptionalProduct = false;
    if ((product.parent_product_tmpl_ids && product.parent_product_tmpl_ids.length > 0) || product.optional_from_popover) {
        isOptionalProduct = true;
    }

    // if (isOptionalProduct === true && record.evalContext && record.evalContext.context) {
    //     record.evalContext.context = {
    //         ...record.evalContext.context,
    //         optional_from_popover: true
    //     };
    // }

    
    let vals = {}

    if (product.supply_install_type_id) {
        vals = {
            product_id: [product.id, product.display_name],
            product_uom_qty: product.quantity,
            supply_install_id: [product.supply_install_type_id],
            product_no_variant_attribute_value_ids: [x2ManyCommands.set(noVariantPTAVIds)],
            product_custom_attribute_value_ids: customAttributesCommands,
            optional_from_popover: isOptionalProduct,
            area: product.area_type,
        }
    } else {
        vals = {
            product_id: [product.id, product.display_name],
            product_uom_qty: product.quantity,
            product_no_variant_attribute_value_ids: [x2ManyCommands.set(noVariantPTAVIds)],
            product_custom_attribute_value_ids: customAttributesCommands,
            optional_from_popover: isOptionalProduct,
            area: product.area_type,
        }
    }

    if(product.supply_install_type_id){
        vals.supply_install_id = [product.supply_install_type_id]
    }

    await record.update(vals);
};

patch(SaleOrderLineProductField.prototype, {
    setup() {
        super.setup(...arguments);
        const { updateRecord } = this;

        this.updateRecord = (value) => {
            if (value) {
                this.isInternalUpdate = true;
                return updateRecord.call(this, value);
            }
        };

        this.notification = useService("notification")
    },
    async _openProductConfigurator(edit = false) {
        const saleOrderRecord = this.props.record.model.root;
        let ptavIds = this.props.record.data.product_template_attribute_value_ids.records.map(
            record => record.resId
        );
        let customAttributeValues = [];

        if (edit) {
            /**
             * no_variant and custom attribute don't need to be given to the configurator for new
             * products.
             */
            ptavIds = ptavIds.concat(this.props.record.data.product_no_variant_attribute_value_ids.records.map(
                record => record.resId
            ));
            /**
             *  `product_custom_attribute_value_ids` records are not loaded in the view bc sub templates
             *  are not loaded in list views. Therefore, we fetch them from the server if the record is
             *  saved. Else we use the value stored on the line.
             */
            customAttributeValues =
                this.props.record.data.product_custom_attribute_value_ids.records[0]?.isNew ?
                    this.props.record.data.product_custom_attribute_value_ids.records.map(
                        record => record.data
                    ) :
                    await this.orm.read(
                        'product.attribute.custom.value',
                        this.props.record.data.product_custom_attribute_value_ids.currentIds,
                        ["custom_product_template_attribute_value_id", "custom_value"]
                    )
        }

        this.dialog.add(ProductConfiguratorDialog, {
            productTemplateId: this.props.record.data.product_template_id[0],
            ptavIds: ptavIds,
            customAttributeValues: customAttributeValues.map(
                data => {
                    return {
                        ptavId: data.custom_product_template_attribute_value_id[0],
                        value: data.custom_value,
                    }
                }
            ),
            quantity: this.props.record.data.product_uom_qty,
            productUOMId: this.props.record.data.product_uom[0],
            companyId: saleOrderRecord.data.company_id[0],
            pricelistId: saleOrderRecord.data.pricelist_id[0],
            currencyId: this.props.record.data.currency_id[0],
            soDate: serializeDateTime(saleOrderRecord.data.date_order),
            is_supply_and_install: Boolean(this.props.record.data.is_supply_and_install),
            supplyInstallId: this.props.record.data.supply_install_id[0],
            areaType: this.props.record.data.area,
            edit: edit,
            save: async (mainProduct, optionalProducts) => {
                mainProduct.optional_from_popover = this.props.record.data.optional_from_popover
                let supply_install = false
                // await applyProduct(this.props.record, mainProduct);
                // this._onProductUpdate();
                // saleOrderRecord.data.order_line.leaveEditMode();

                // if (mainProduct && !mainProduct.optional_from_popover && !mainProduct.area_type){
                //     this.notification.add("Main product remarks cannot be empty.", {
                //         type: "danger",
                //     });
                        
                //     return false;
                // }

                const hasVariants = mainProduct.attribute_lines.length > 0;

                if (hasVariants) {
                    
                    const mainVariants = mainProduct.variants.filter(v => v.quantity > 0 && !isNaN(v.quantity));

                    if (mainVariants.length > 0) {
                        const firstVariant = mainVariants[0];
                        supply_install = mainProduct.supply_install_type_id

                        const clonedMainProduct = {
                            ...mainProduct,
                            id: firstVariant.product_id,
                            quantity: firstVariant.quantity,
                        };

                        await applyProduct(this.props.record, clonedMainProduct);

                        const remainingMainVariants = mainVariants.slice(1);
                        for (const variant of remainingMainVariants) {
                            const clonedProduct = {
                                ...mainProduct,
                                id: variant.product_id,
                                quantity: variant.quantity,
                            };
                            const line = await saleOrderRecord.data.order_line.addNewRecord({
                                position: 'bottom',
                                mode: 'readonly',
                            });
                            await applyProduct(line, clonedProduct);
                        }
                    } else {
                        this.notification.add("Main product quantity cannot be zero.", {
                            type: "danger",
                        });
                        
                        return false;
                    }
                } else {
                    if (isNaN(mainProduct.quantity)){
                        this.notification.add("Main product quantity cannot be empty.", {
                            type: "danger",
                        });
                        
                        return false;
                    }

                    supply_install = mainProduct.supply_install_type_id
                    await applyProduct(this.props.record, mainProduct);
                }

                for (const product of optionalProducts) {
                    if (product.attribute_lines.length > 0) {
                        for (const variant of product.variants) {
                            if (variant.quantity > 0) {
                                const clonedProduct = { ...product, id: variant.product_id, quantity: variant.quantity, supply_install_type_id: supply_install };
                                const line = await saleOrderRecord.data.order_line.addNewRecord({
                                    position: 'bottom',
                                    mode: "readonly",
                                });
                                await applyProduct(line, clonedProduct);
                            }
                        }
                    } else {
                        const line = await saleOrderRecord.data.order_line.addNewRecord({
                            position: 'bottom',
                            mode: "readonly",
                        });
                        await applyProduct(line, { ...product, supply_install_type_id: supply_install });
                    }
                }

                return true;
            },
            discard: () => {
                saleOrderRecord.data.order_line.delete(this.props.record);
            },
        });
    },
});