from datetime import datetime

from odoo.http import Controller, request, route
from itertools import product as cartesian_product
from odoo.addons.sale_product_configurator.controllers.main import ProductConfiguratorController

class ProductConfiguratorController(ProductConfiguratorController):
    def _get_basic_product_information(self, product_or_template, pricelist, combination, **kwargs):
        """ Return basic information about a product

        :param recordset product_or_template: The product for which to seek information, as a
                                              `product.product` or `product.template` record.
        :param recordset|None pricelist: The pricelist to use, as a `product.pricelist` record.
        :param recordset combination: The combination of the product, as a
                                      `product.template.attribute.value` recordset.
        :param dict kwargs: Locally unused data passed to `_get_product_price`
        :rtype: dict
        :return: A dict with the following structure::
            {
                'id': int,  # if product_or_template is a record of `product.product`.
                'description_sale': str|False,
                'display_name': str,
                'price': float,
                'quantity': int,
            }
        """
        basic_information = dict(
            **product_or_template.read(['description_sale', 'display_name'])[0],
            # default_installation_type_id=,
        )
        # If the product is a template, check the combination to compute the name to take dynamic
        # and no_variant attributes into account. Also, drop the id which was auto-included by the
        # search but isn't relevant since it is supposed to be the id of a `product.product` record.
        if not product_or_template.is_product_variant:
            basic_information['id'] = False
            combination_name = combination._get_combination_name()
            if combination_name:
                basic_information.update(
                    # display_name=f"{basic_information['display_name']} ({combination_name})"
                    display_name=f"{basic_information['display_name']} ({combination_name})"
                )
                
        if product_or_template.is_product_variant:
            basic_information['product_tmpl_name'] = product_or_template.product_tmpl_id.display_name
            basic_information['supply_install_type_id'] = product_or_template.product_tmpl_id.default_installation_type_id.id
        else:
            basic_information['supply_install_type_id'] = product_or_template.default_installation_type_id.id,
                
            
        return dict(
            **basic_information,
            price=pricelist._get_product_price(
                product_or_template.with_context(
                    **product_or_template._get_product_price_context(combination)
                ),
                **kwargs,
            ),
        )

    def _get_product_information(
            self,
            product_template,
            combination,
            currency_id,
            so_date,
            quantity=1,
            product_uom_id=None,
            pricelist_id=None,
            parent_combination=None,
        ):
            """ Return complete information about a product.

            :param recordset product_template: The product for which to seek information, as a
                                            `product.template` record.
            :param recordset combination: The combination of the product, as a
                                        `product.template.attribute.value` recordset.
            :param int currency_id: The currency of the transaction, as a `res.currency` id.
            :param str so_date: The date of the `sale.order`, to compute the price at the right rate.
            :param int quantity: The quantity of the product.
            :param int|None product_uom_id: The unit of measure of the product, as a `uom.uom` id.
            :param int|None pricelist_id:  The pricelist to use, as a `product.pricelist` id.
            :param recordset|None parent_combination: The combination of the parent product, as a
                                                    `product.template.attribute.value` recordset.
            :rtype: dict
            :return: A dict with the following structure:
                {
                    'product_tmpl_id': int,
                    'id': int,
                    'description_sale': str|False,
                    'display_name': str,
                    'price': float,
                    'quantity': int
                    'attribute_line': [{
                        'id': int
                        'attribute': {
                            'id': int
                            'name': str
                            'display_type': str
                        },
                        'attribute_value': [{
                            'id': int,
                            'name': str,
                            'price_extra': float,
                            'html_color': str|False,
                            'image': str|False,
                            'is_custom': bool
                        }],
                        'selected_attribute_id': int,
                    }],
                    'exclusions': dict,
                    'archived_combination': dict,
                    'parent_exclusions': dict,
                }
            """
            pricelist = request.env['product.pricelist'].browse(pricelist_id)
            product_uom = request.env['uom.uom'].browse(product_uom_id)
            currency = request.env['res.currency'].browse(currency_id)
            product = product_template._get_variant_for_combination(combination)
            attribute_exclusions = product_template._get_attribute_exclusions(
                parent_combination=parent_combination,
                combination_ids=combination.ids,
            )
            installation_type_list = []
            supply_install_list = []
            supply_install_ids = request.env['xf.supply.and.installation.type'].sudo().browse(product_template.supply_install_ids.ids)
            installation_type_ids = product_template.installation_type_ids.ids
            installation_type_ids = request.env['xf.installation.type'].sudo().browse(installation_type_ids)
            
            attribute_lines = [dict(
                id=ptal.id,
                attribute=dict(**ptal.attribute_id.read(['id', 'name', 'display_type'])[0]),
                attribute_values=[
                    dict(
                        **ptav.read(['name', 'html_color', 'image', 'is_custom'])[0],
                        price_extra=ptav.currency_id._convert(
                            ptav.price_extra,
                            currency,
                            request.env.company,
                            datetime.fromisoformat(so_date).date(),
                        ),
                    ) for ptav in ptal.product_template_value_ids
                    if ptav.ptav_active or combination and ptav.id in combination.ids
                ],
                selected_attribute_value_ids=combination.filtered(
                    lambda c: ptal in c.attribute_line_id
                ).ids,
                create_variant=ptal.attribute_id.create_variant,
            ) for ptal in product_template.attribute_line_ids]
            
            value_lists = [line['attribute_values'] for line in attribute_lines]
            combinations = list(cartesian_product(*value_lists))
            
            variant_list = []
            for combo in combinations:
                attribute_ids = request.env['product.template.attribute.value'].browse([val['id'] for val in combo])
                variant_product = product_template._get_variant_for_combination(attribute_ids)
                variant = {
                    'attributes': combo,
                    'quantity': 0,
                    'product_id': variant_product.id if variant_product else False
                }
                variant_list.append(variant)
                
            for installation_type in installation_type_ids:
                installation_type_list.append({
                    'id': installation_type.id,
                    'name': installation_type.name,
                })

            if product_template.default_installation_type_id:
                default_installation = supply_install_ids.filtered(lambda x: x.installation_type_id.id == product_template.default_installation_type_id.id)[:1]
                if default_installation:
                    supply_install_list.append({'id': default_installation.id, 'name': default_installation.name})

            for supply_install in supply_install_ids:
                if supply_install.installation_type_id.id != product_template.default_installation_type_id.id:
                    supply_install_list.append({
                        'id': supply_install.id,
                        'name': supply_install.name,
                    })
                elif not supply_install.installation_type_id:
                    supply_install_list.append({
                        'id': supply_install.id,
                        'name': supply_install.name,
                    })

                
            return dict(
                product_tmpl_id=product_template.id,
                **self._get_basic_product_information(
                    product or product_template,
                    pricelist,
                    combination,
                    quantity=quantity,
                    uom=product_uom,
                    currency=currency,
                    date=datetime.fromisoformat(so_date),
                ),
                supply_install_ids=supply_install_list,
                quantity=quantity,
                attribute_lines=attribute_lines,
                variants=variant_list,
                exclusions=attribute_exclusions['exclusions'],
                archived_combinations=attribute_exclusions['archived_combinations'],
                parent_exclusions=attribute_exclusions['parent_exclusions'],
                # variant_product=[
                #     {'id': ptav.id, 'variant_name': ptav.name}
                #     for ptal in product_template.attribute_line_ids
                #     for ptav in ptal.product_template_value_ids
                #     if ptav.ptav_active or (combination and ptav.id in combination.ids)
                # ]
            )