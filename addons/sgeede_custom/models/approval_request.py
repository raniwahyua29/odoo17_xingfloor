from odoo import api, fields, models, tools, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError

class ApprovalRequest(models.Model):
    _inherit = "approval.request"

    pr_number = fields.Char('PR Number', readonly=True, default=lambda self: _('New'))
    journal_entry_count = fields.Integer('Journal Entry', compute='_compute_journal_entry_count')
    journal_id = fields.Many2one('account.journal', string='Journal')
    account_id = fields.Many2one('account.account', string='Account')
    move_id = fields.Many2one('account.move', string='Journal Entry')
    move_ids = fields.Many2many('account.move', string='Journal Entries')
    is_allow_create_journal = fields.Boolean('Allow Create Journal', related='category_id.is_allow_create_journal')
    is_account_required = fields.Boolean('Required an Account', default=False)

    def _compute_journal_entry_count(self):
        for approval in self:
            approval.journal_entry_count = len(approval.move_ids)

    @api.onchange('journal_id')
    def onchange_journal_id(self):
        for approval in self:
            approval.is_account_required = False
            if not approval.journal_id.default_account_id:
                approval.is_account_required = True

    @api.model
    def create(self, vals):
        if vals.get('pr_number', _('New')) == _('New'):
            vals['pr_number'] = self.env['ir.sequence'].next_by_code(
                'approval.request') or _('New')
        res = super(ApprovalRequest, self).create(vals)
        return res
    
    def create_journal_entry(self):
        self.ensure_one()
        if self.move_id and self.move_id.state != 'cancel':
            raise UserError(_("There are existing Journal Entry linked for this Approval.\nYou have to cancel the Journal Entry first"))
        
        moveObj = self.env['account.move'].sudo()
        line_ids = []
        journal_data = {
            'date': datetime.today(),
            'ref': self.pr_number,
            'journal_id': self.journal_id.id
        }
        line_ids.append((0, 0, {
            'partner_id': self.request_owner_id.partner_id.id,
            'account_id': self.journal_id.default_account_id.id or self.account_id.id,
            'name': self.reference,
            'debit': 0,
            'credit': self.amount
        }))
        for line in self.product_line_ids:
            line_ids.append((0, 0, {
                'partner_id': self.request_owner_id.partner_id.id,
                'account_id':line.account_id.id,
                'name': line.description,
                'debit': line.amount,
                'credit': 0
            }))

        journal_data.update(line_ids=line_ids)
        move = moveObj.create(journal_data)
        self.move_id = move.id
        self.move_ids = [(4, move.id, 0)]

        return {
            'name': _("Journal Entry"),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'context': {'create': False},
            'view_mode': 'form',
            'res_id': self.move_id.id,
        }
    
    def action_open_journal_entry(self):
        self.ensure_one()
        action = {
            'name': _("Journal Entry"),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'context': {'create': False},
        }
        if len(self.move_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.move_id.id,
            })
        else:
            action.update({
                'view_mode': 'list,form',
                'domain': [('id', 'in', self.move_ids.ids)],
            })

        return action

class ApprovalProductLine(models.Model):
    _inherit = "approval.product.line"

    account_id = fields.Many2one('account.account', string='Account')
    amount = fields.Float(string='Amount')

class ApprovalApprover(models.Model):
    _inherit = "approval.approver"

    status = fields.Selection(readonly=False)

class ApprovalCategory(models.Model):
    _inherit = "approval.category"

    is_allow_create_journal = fields.Boolean('Allow Create Journal', default=False)