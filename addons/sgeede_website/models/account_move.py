from odoo import api, fields, models, tools, _
from dateutil.relativedelta import relativedelta


class AccountMove(models.Model):
    _inherit = "account.move"

    is_subscription = fields.Boolean('Subscription', compute='_compute_is_subscription', store=True)
    is_partner_discount = fields.Boolean('Partner Discount', compute='_compute_is_partner_discount')

    @api.depends('needed_terms')
    def _compute_invoice_date_due(self):
        today = fields.Date.context_today(self)
        date_due = today + relativedelta(months=1)
        for move in self:
            move.invoice_date_due = move.needed_terms and max(
                (k['date_maturity'] for k in move.needed_terms.keys() if k),
                default=False,
            ) or move.invoice_date_due or date_due

    def _compute_is_partner_discount(self):
        for move in self:
            move.is_partner_discount = False
            if move.partner_id and move.partner_id.is_apply_discount:
                move.is_partner_discount = True

    @api.depends('invoice_line_ids')
    def _compute_is_subscription(self):
        for move in self:
            is_subscription = False
            if any(line.subscription_id for line in move.invoice_line_ids):
                is_subscription = True
            move.is_subscription = is_subscription
    
    def action_generate_discount_line(self):
        for move in self:
            discount_line = move.invoice_line_ids.filtered(lambda x : x.is_discount_line)
            for line in discount_line:
                line.sudo().unlink()
            company = self.env.user.company_id
            discount_product = company.default_discount_product
            discount_account = company.default_discount_account
            price_total = sum(line.price_total for line in move.invoice_line_ids.filtered(lambda x: not x.is_discount_line))
            partner = move.partner_id
            if partner.is_apply_discount and discount_product and discount_account and price_total:
                name = discount_product.name
                if partner.discount_type == 'percentage' and partner.discount_percentage:
                    name = discount_product.name + f" {partner.discount_percentage}%"
                
                total_discount = 0
                if partner.discount_type == 'percentage':
                    total_discount = (partner.discount_percentage / 100) * price_total
                elif partner.discount_type == 'fixed':
                    total_discount = partner.discount_amount
                vals = {
                    'product_id' : discount_product.id,
                    'name' : name,
                    'quantity' : 1,
                    'move_id' : move.id,
                    'price_unit' : -total_discount,
                    'is_discount_line' : True,
                    'account_id' : discount_account.id,
                    'partner_id' : move.partner_id.id,
                    'subscription_id': False,
                    'product_uom_id': discount_product.uom_id.id
                }
                discount_line = self.env['account.move.line'].sudo().create(vals)
    
class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    is_discount_line = fields.Boolean('Is Discount')