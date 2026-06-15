from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError


class SaleApprovalWizard(models.TransientModel):
    _name = 'sale.approval.wizard'
    _description = 'Credit Limit Approval Wizard'

    action_type = fields.Selection([('approve', 'Approve'), ('reject', 'Reject')], required=True)
    reason = fields.Text(string='Reason')

    sale_id = fields.Many2one('sale.order', required=True)

    @api.constrains('action_type', 'reason')
    def _check_reason_on_reject(self):
        for wizard in self:
            if wizard.action_type == 'reject' and not wizard.reason:
                raise ValidationError("Reason is required when rejecting.")

    def action_confirm(self):
        self.ensure_one()
        if self.action_type == 'approve':
            self.sale_id.is_credit_limit_approved = True
            self.sale_id.so_state = 'approve'
            self.sale_id.message_post(body=f"This Quotation has been approved")
        elif self.action_type == 'reject':
            self.sale_id.is_credit_limit_approved = False
            self.sale_id.so_state = 'reject'
            self.sale_id.reason_reject = self.reason
            self.sale_id.message_post(body=f"Rejected with reason: {self.reason}")
