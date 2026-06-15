# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.osv import expression

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _search(self, domain, offset=0, limit=None, order=None, access_rights_uid=None):
        company = self.env.company.sudo()
        filtered_domain = []
        custom_domain = []
        custom_domain_combine = []

        for i, leaf in enumerate(domain):
            if len(leaf) == 3 and leaf[0] == 'name' and isinstance(leaf[2], (str, tuple, list)):
                values = leaf[2].split(' ')
                custom_domain_part = []
                for value in values:
                    fw_field_domain = []
                    for fw_field in company.fw_product_search_ids:
                        fw_field_domain.append([fw_field.name, 'ilike', value])

                    custom_domain_part.append(['|'] * (len(company.fw_product_search_ids) - 1) + fw_field_domain)

                custom_domain.append(expression.AND([part for part in custom_domain_part]))
                if domain[i - 1] in ['&', '|']:
                    filtered_domain.pop()
            else:
                filtered_domain.append(leaf)

        if len(custom_domain) > 1:
            custom_domain_combine = expression.OR([leaf for leaf in custom_domain])
        elif len(custom_domain) == 1:
            custom_domain_combine = custom_domain[0]

        domain = filtered_domain + custom_domain_combine
        return super()._search(domain, offset, limit, order, access_rights_uid)

    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain += [('name', 'ilike', name)]
        return self._search(domain, limit=limit, order=order)

class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _search(self, domain, offset=0, limit=None, order=None, access_rights_uid=None):
        company = self.env.company.sudo()
        filtered_domain = []
        custom_domain = []
        custom_domain_combine = []

        for i, leaf in enumerate(domain):
            if len(leaf) == 3 and leaf[0] == 'name' and isinstance(leaf[2], (str, tuple, list)):
                values = leaf[2].split(' ')
                custom_domain_part = []
                for value in values:
                    fw_field_domain = []
                    for fw_field in company.fw_product_search_ids:
                        fw_field_domain.append([fw_field.name, 'ilike', value])

                    custom_domain_part.append(['|'] * (len(company.fw_product_search_ids) - 1) + fw_field_domain)

                custom_domain.append(expression.AND([part for part in custom_domain_part]))
                if domain[i - 1] in ['&', '|']:
                    filtered_domain.pop()
            else:
                filtered_domain.append(leaf)

        if len(custom_domain) > 1:
            custom_domain_combine = expression.OR([leaf for leaf in custom_domain])
        elif len(custom_domain) == 1:
            custom_domain_combine = custom_domain[0]

        domain = filtered_domain + custom_domain_combine
        return super()._search(domain, offset, limit, order, access_rights_uid)

    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        domain += [('name', 'ilike', name)]
        return self._search(domain, limit=limit, order=order)