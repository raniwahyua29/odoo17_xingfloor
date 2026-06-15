from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PartnerRejectReasonWizard(models.TransientModel):
    _name = 'xf.partner.reject.reason.wizard'
    _description = 'Wizard for Reject Partner Reason'

    reason = fields.Text(string='Rejection Reason', required=True)
    partner_id = fields.Many2one('res.partner', string='Partner', required=True)

    def action_confirm_reject(self):
        for wizard in self:
            partner = wizard.partner_id
            if partner.approval_state != 'waiting':
                raise UserError(_('Only partners in waiting state can be rejected.'))

            # Hapus aktivitas approval sebelumnya
            self.env['mail.activity'].search([
                ('res_model', '=', 'res.partner'),
                ('res_id', '=', partner.id),
                ('summary', '=', 'Customer Approval Needed')
            ]).unlink()

            # Buat aktivitas baru ke pembuat partner, sertakan alasan reject
            if partner.create_uid:
                partner.activity_schedule(
                    activity_type_id=self.env.ref('mail.mail_activity_data_todo').id,
                    summary=f"Customer Rejected: {wizard.reason}",
                    note=f"Customer '{partner.name}' has been rejected.\nReason: {wizard.reason}",
                    user_id=partner.create_uid.id,
                )

            partner.approval_state = 'rejected'
