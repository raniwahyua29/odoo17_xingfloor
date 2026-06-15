from odoo import models, fields, api
from datetime import date, timedelta
from odoo.exceptions import ValidationError

class XfToInvoiceOverdue(models.Model):
    _name = 'xf.to.invoice.overdue'
    _description = 'To Invoice Overdue Configuration'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company',
        required=True, default=lambda self: self.env.company)
    is_overdue_active = fields.Boolean(string='Overdue Active', default=False, tracking=True)
    overdue_days = fields.Integer(
        string='Overdue After (Days)',
        tracking=True,
        help='Number of days after To Invoice before Sale Order marked as overdue'
    )

    @api.constrains('is_overdue_active', 'company_id')
    def _check_single_active_config(self):
        for record in self:
            if record.is_overdue_active:
                duplicate = self.search([
                    ('company_id', '=', record.company_id.id),
                    ('is_overdue_active', '=', True),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(
                        f"There is already an active configuration for company '{record.company_id.name}'. "
                        "Please deactivate it first before activating another one."
                    )

    @api.model
    def _get_or_create_config(self):
        config = self.search([('company_id', '=', self.env.company.id)], limit=1)
        if not config:
            config = self.create({
                'name': self.env.company.name,
                'company_id': self.env.company.id,
            })
        return config

    def action_open_config(self):
        config = self._get_or_create_config()
        return {
            'type': 'ir.actions.act_window',
            'name': 'To Invoice Overdue',
            'res_model': 'xf.to.invoice.overdue',
            'view_mode': 'form',
            'res_id': config.id,
            'target': 'current',
        }

    def _trigger_cron(self):
        cron = self.env.ref('xingfloor_custom.ir_cron_update_to_invoice_overdue')
        cron.sudo()._trigger()

    def _cron_update_to_invoice_overdue(self):
        for company in self.env['res.company'].search([]):
            config = self.search([
                ('company_id', '=', company.id),
                ('is_overdue_active', '=', True),
            ], limit=1)

            if not config:
                self.env.cr.execute("""
                    UPDATE sale_order
                    SET is_to_invoice_overdue = FALSE
                    WHERE company_id = %s AND is_to_invoice_overdue = TRUE
                """, (company.id,))
                continue

            overdue_days = config.overdue_days
            cutoff_date = date.today() - timedelta(days=overdue_days)

            self.env.cr.execute("""
                UPDATE sale_order
                SET is_to_invoice_overdue = TRUE
                WHERE company_id = %s
                AND state = 'sale'
                AND invoice_status = 'to invoice'
                AND date_order IS NOT NULL
                AND DATE(date_order) <= %s
                AND is_to_invoice_overdue = FALSE
            """, (company.id, cutoff_date))

            self.env.cr.execute("""
                UPDATE sale_order
                SET is_to_invoice_overdue = FALSE
                WHERE company_id = %s
                AND is_to_invoice_overdue = TRUE
                AND (state != 'sale' OR invoice_status != 'to invoice' OR DATE(date_order) > %s)
            """, (company.id, cutoff_date))

    @api.model
    def create(self, vals):
        res = super().create(vals)
        if res.is_overdue_active and res.overdue_days and not self.env.context.get('install_mode'):
            res._cron_update_to_invoice_overdue()
        return res

    def write(self, vals):
        res = super().write(vals)
        if ('overdue_days' in vals or 'is_overdue_active' in vals) and not self.env.context.get('install_mode'):
            self._cron_update_to_invoice_overdue()
        return res