from odoo import models
import re


class MergeInvoiceInherit(models.TransientModel):
    _inherit = "merge.invoice"

    def action_merge_invoice(self):
        res = super(MergeInvoiceInherit, self).action_merge_invoice()

        for wizard in self:
            if not wizard.target_invoice_id:

                target_invoice = self.env['account.move'].search(
                    [('partner_id', '=', wizard.partner_id.id)],
                    order='id desc',
                    limit=1
                )

                if target_invoice and target_invoice.move_type == 'out_invoice':
                    old_name = target_invoice.name or "/"


                    clean_name = re.sub(r'-R\d+$', '', old_name)


                    target_invoice.sudo().write({
                        'name': False,
                        'revision_count': 0
                    })


                    vals = {
                        'move_type': target_invoice.move_type,
                        'invoice_date': target_invoice.invoice_date or None,
                        'invoice_origin': target_invoice.invoice_origin or '',
                        'partner_id': target_invoice.partner_id.id,
                    }

                    new_invoice = self.env['account.move'].sudo().create(vals)


                    target_invoice.sudo().write({'name': new_invoice.name})


                    new_invoice.unlink()

        return res
