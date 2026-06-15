# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError


class AccountDebitNote(models.TransientModel):
    _inherit = 'account.debit.note' 

    def create_debit(self):
        self.ensure_one()
        new_moves = self.env['account.move']
        for move in self.move_ids.with_context(include_business_fields=True): #copy sale/purchase links
            default_values = self._prepare_default_values(move)
            sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.move.refund_in'),('company_id','=',self.env.company.id)], limit=1)
            if sequence:
                prefix = sequence.prefix or ''
                padding = sequence.padding or 0
                number = sequence.number_next_actual
                context = self.env.context
                expiration_dt = default_values['invoice_date']
                year = expiration_dt.strftime('%y')
                month = expiration_dt.strftime('%m')

                last_account_move = self.env['account.move'].sudo().search([('name', 'like', f"{prefix}{year}{month}{number}%")], order='name desc', limit=1)
                if last_account_move and prefix in last_account_move.name:
                    last_number = last_account_move.name.replace(f"{prefix}{year}{month}", '')
                    if last_number.isdigit():
                        number = int(last_number) + 1
                if not last_account_move:
                    number = 1

                while True:
                    next_number = f"{prefix}{year}{month}{str(number).zfill(padding)}"
                    if not self.env['account.move'].search([('name', '=', next_number)]):
                        default_values.update({'name': next_number})
                        sequence.number_next_actual = number + sequence.number_increment
                        break
                    number += 1

            new_move = move.copy(default=default_values)
            new_move.write({'name': default_values['name']})
            move_msg = _("This debit note was created from: %s", move._get_html_link())
            new_move.message_post(body=move_msg)
            new_moves |= new_move

        action = {
            'name': _('Debit Notes'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'context': {'default_move_type': default_values['move_type']},
        }
        if len(new_moves) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': new_moves.id,
            })
        else:
            action.update({
                'view_mode': 'tree,form',
                'domain': [('id', 'in', new_moves.ids)],
            })
        return action