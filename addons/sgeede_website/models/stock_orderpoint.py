from odoo import api, fields, models, tools, _
from datetime import date, datetime

class StockWarehouseOrderpoint(models.Model):
    _inherit = "stock.warehouse.orderpoint"

    lead_time = fields.Integer(string='Lead Time (Days)', compute='_compute_lead_time')
    date_next_incoming = fields.Date(string='Next Incoming', compute='_compute_date_next_incoming')
    description = fields.Char('Remarks')
    balance = fields.Float('Balance', compute='_compute_balance', store=True)
    forecast_in = fields.Float('Forecast In', related='product_id.incoming_qty', readonly=True)
    forecast_out = fields.Float('Forecast Out', related='product_id.outgoing_qty', readonly=True)

    def _compute_lead_time(self):
        for orderpoint in self:
            orderpoint.lead_time = 0
            vendor = orderpoint.product_id.seller_ids.filtered(lambda x : x.delay != False)
            if vendor:
                orderpoint.lead_time = vendor[0].delay

    def _compute_date_next_incoming(self):
        for orderpoint in self:
            date_incoming = False
            purchases = self.env['purchase.order.line'].sudo().search([('product_id', '=', orderpoint.product_id.id)])
            stock = self.env['stock.move'].sudo().search([('picking_id.state', 'not in', ('draft','cancel', 'done')), ('picking_id.scheduled_date', '!=', False), ('purchase_line_id', 'in', purchases.ids)]).sorted(lambda x: x['picking_id']['scheduled_date'])
            if stock:
                date_incoming = stock[0].picking_id.scheduled_date

            orderpoint.date_next_incoming = date_incoming
    
    @api.depends('product_min_qty', 'product_max_qty', 'forecast_in', 'forecast_out')
    def _compute_balance(self):
        list_product = ""
        list_emails = []
        for orderpoint in self:
            old_balance = orderpoint.balance
            orderpoint.balance = orderpoint.qty_on_hand + orderpoint.forecast_in - orderpoint.forecast_out
            if old_balance != orderpoint.balance and orderpoint.balance < orderpoint.product_min_qty:
                list_product += f"<br/><b>{orderpoint.product_id.name}</b><br/>Balance Stock : {orderpoint.balance}"
            for recipient in orderpoint.product_id.product_tmpl_id.email_recipients:
                if recipient.email not in list_emails:
                    list_emails.append(recipient.email)

        if list_product:
            self._send_mail_reminder(list_product, list_emails)
    
    def _send_mail_reminder(self, msg, emails):
        if msg and emails:
            email_to = emails[0]
            email_cc = ','.join(emails)
            body_html = f"Dear Recipient,<br/><br/>We would like to bring to your attention that the current balance levels for the following products have fallen below the minimum threshold:<br/>{msg}"
            mail_values = {
                'email_to': email_to,
                'email_cc': email_cc,
                'subject': f"Stock Reminder: Product Qty Below Minimum",
                'body_html': body_html,
            }
            mail = self.env['mail.mail'].create(mail_values)
            mail.send()

        return True
