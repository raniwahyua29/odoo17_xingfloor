from odoo import models, fields, api

class XfSoftReservationHistory(models.Model):
    _name = 'xf.soft.reservation.history'
    _description = 'Soft Reservation History'
    _order = 'create_date desc'

    reservation_id = fields.Many2one('xf.soft.reservation', string='Reservation', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Salesperson', default=lambda self: self.env.user)
    action_type = fields.Selection([
        ('created', 'Created'),
        ('updated', 'Updated'),
        ('lent', 'Lent Out'),
        ('borrowed', 'Borrowed')
    ], string='Action')
    description = fields.Char(string='Description')
    recipient_id = fields.Many2one('res.users', string='Recipient')
    is_read = fields.Boolean(string='Read', default=False)

    @api.model
    def get_unread_count(self):
        return self.search_count([
            ('recipient_id', '=', self.env.user.id),
            ('is_read', '=', False)
        ])

    @api.model
    def mark_all_as_read(self):
        unread = self.search([
            ('recipient_id', '=', self.env.user.id),
            ('is_read', '=', False)
        ])
        if unread:
            unread.write({'is_read': True})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        records = super(XfSoftReservationHistory, self).create(vals_list)
        for record in records:
            if record.recipient_id and record.recipient_id.partner_id:
                self.env['bus.bus'].sudo()._sendone(
                    record.recipient_id.partner_id,
                    'soft_reservation_notification',
                    {
                        'id': record.id,
                        'description': record.description,
                    }
                )
        return records

