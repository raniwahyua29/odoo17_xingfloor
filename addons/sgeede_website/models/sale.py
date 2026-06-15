from odoo import api, fields, models, SUPERUSER_ID, _
from datetime import date, timedelta, datetime
from dateutil.relativedelta import relativedelta
from odoo.tools import format_date
import re

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def auto_generate_subscription_invoices(self):
        SalePaymentObj= self.env['sale.advance.payment.inv'].sudo()
        date_cut_off = self.env['res.users'].browse(self._uid).company_id.date_subscription_cut_off
        if not date_cut_off:
            date_cut_off = 15

        now = datetime.now()
        start_date = date(now.year, now.month, date_cut_off)
        end_date = start_date + relativedelta(months=1)

        subscriptions = self.search([('is_subscription', '=', True), ('subscription_state', '=', '3_progress'), ('next_invoice_date', '>=', start_date), ('next_invoice_date', '<=', end_date)])
        for subscription in subscriptions:
            try:
                data = SalePaymentObj.create({
                    'sale_order_ids' : subscription.ids
                })
                invoices = data._create_invoices(data.sale_order_ids)
                for invoice in invoices:
                    invoice.write({
                        'invoice_date' : now.date(),
                        'invoice_date_due' : now.date() + relativedelta(months=1)
                    })
                    invoice.action_post()
            except Exception as e:
                continue

        return True

class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _prepare_invoice_line(self, **optional_values):
        self.ensure_one()
        res = super()._prepare_invoice_line(**optional_values)
        if self.recurring_invoice or self.order_id.subscription_state == '7_upsell':
            notes = False
            if self.order_id.internal_note:
                notes = self.order_id.internal_note
                text = re.compile('<.*?>')
                notes = re.sub(text, '', notes)
            if res.get('name', False) and notes:
                previous_desc = res['name']
                description = previous_desc + f"\n{notes}"
                res.update({
                    'name': description
                })
        
        return res
    