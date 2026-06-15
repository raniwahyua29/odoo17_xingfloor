from odoo import models, fields, api
from odoo.exceptions import ValidationError

class XfPrintProformaInvoiceWizard(models.TransientModel):
    _name = "xf.print.proforma.invoice.wizard"
    _description = 'Xingfloor Print Proforma Invoice Wizard'


    sale_id = fields.Many2one('sale.order', 'Sale Order')
    sale_ids = fields.Many2many('sale.order')
    percentage_downpayment = fields.Float(
        string="Downpayment %",
        help="The percentage of amount to be invoiced in advance.")
    fixed_amount = fields.Monetary(
        string="Fixed Amount",
        help="The fixed amount to be invoiced in advance.")
    advance_payment_method = fields.Selection(
        selection=[
            ('delivered', "Regular invoice"),
            ('percentage', "Down payment (percentage)"),
            ('fixed', "Down payment (fixed amount)"),
        ],
        string="Type",
        default=False,
        help="A standard invoice is issued with all the order lines ready for invoicing,"
            "according to their invoicing policy (based on ordered or delivered quantity).")
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', 'Currency', related="company_id.currency_id")
    locked = fields.Boolean('Locked')

    @api.onchange('advance_payment_method')
    def onchange_advance_payment_method(self):
        if self.advance_payment_method == 'percentage':
            self.fixed_amount = 0
        elif self.advance_payment_method == 'fixed':
            self.percentage_downpayment = 0
        else:
            self.percentage_downpayment = 0
            self.fixed_amount = 0


    @api.model
    def default_get(self, fields):
        res = super(XfPrintProformaInvoiceWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_ids = context.get('active_ids')
        if active_ids:
            sales = self.env['sale.order'].browse(active_ids)
            if len(sales) == 1:
                res.update({'sale_id': sales.id})
            else:
                res.update({'sale_ids': sales})
        return res


    def action_generate_proforma_invoice(self):
        if not self.advance_payment_method:
            raise ValidationError("Please select any type of proforma invoice printout.")


        report_action = self.env.ref('sale.action_report_pro_forma_invoice').report_action(self.sale_id)
        report_action.update({'close_on_report_download':False})

        sales = self.sale_ids or self.sale_id
        for sale in sales:
            if self.advance_payment_method == 'percentage':
                sale.write({'percentage_downpayment': self.percentage_downpayment, 'advance_payment_method': self.advance_payment_method})
            elif self.advance_payment_method == 'fixed':
                sale.write({'fixed_amount': self.fixed_amount, 'advance_payment_method': self.advance_payment_method})
            else:
                sale.write({'advance_payment_method': self.advance_payment_method})
        return report_action