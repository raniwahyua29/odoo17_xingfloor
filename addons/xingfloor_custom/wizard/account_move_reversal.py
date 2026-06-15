# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError


class AccountMoveReversal(models.TransientModel):
	"""
	Account move reversal wizard, it cancel an account move by reversing it.
	"""
	_inherit = 'account.move.reversal'


	rebate_amount = fields.Monetary('Rebate Amount')
	type = fields.Selection([
		('rebate','Rebate'),
		('return','Return Stock'),
		('discount','Discount'),
	], string="Rebate Type", default=False)
	rebate_percentage = fields.Float('Rebate Percentage')
	rebate_type = fields.Selection([
		('indoor', 'Indoor'),
		('outdoor', 'Outdoor'),
	], string="Rebate Type")

	@api.model
	def default_get(self, fields):
		res = super(AccountMoveReversal, self).default_get(fields)
		move_ids = self.env['account.move'].browse(self.env.context['active_ids']) if self.env.context.get('active_model') == 'account.move' else self.env['account.move']
		if len(move_ids) == 1:
			type = 'rebate'
			if move_ids.rebate_percentage == 0:
				type = False
			res.update({'rebate_percentage': move_ids.rebate_percentage, 'rebate_amount': move_ids.rebate_amount, 'type': type,'rebate_type': move_ids.sale_id.rebate_type})
		return res

	@api.onchange('rebate_percentage')
	def onchange_cn_rebate_percentage(self):
		print(self.env.context, 'masuk kesini ????????????')
		ctx = self.env.context

		is_credit_note = (
			ctx.get('default_credit_note')
			or ctx.get('open_credit_note')
		)
		if self.rebate_percentage and not is_credit_note and self.env.user.has_group("xingfloor_custom.xf_group_cost_view_so_line"):
			raise ValidationError("Sorry, you are not allowed to edit rebate percentage")


	def reverse_moves(self, is_modify=False):
		self.ensure_one()
		moves = self.move_ids

		# Create default values.
		default_values_list = []
		for move in moves:
			default_values_list.append(self._prepare_default_reversal(move))

		batches = [
			[self.env['account.move'], [], True],   # Moves to be cancelled by the reverses.
			[self.env['account.move'], [], False],  # Others.
		]
		for move, default_vals in zip(moves, default_values_list):
			is_auto_post = default_vals.get('auto_post') != 'no'
			is_cancel_needed = not is_auto_post and (is_modify or self.move_type == 'entry')
			batch_index = 0 if is_cancel_needed else 1
			batches[batch_index][0] |= move
			batches[batch_index][1].append(default_vals)

		# Handle reverse method.
		moves_to_redirect = self.env['account.move']
		for moves, default_values_list, is_cancel_needed in batches:
			if self.rebate_percentage > 0:
				new_moves = moves.with_context(is_rebate=True, rebate_amount=self.rebate_amount, rebate_percentage=self.rebate_percentage,rebate_type=self.rebate_type)._reverse_moves(default_values_list, cancel=is_cancel_needed)
			else:
				new_moves = moves._reverse_moves(default_values_list, cancel=is_cancel_needed)
			moves._message_log_batch(
				bodies={move.id: _('This entry has been %s', reverse._get_html_link(title=_("reversed"))) for move, reverse in zip(moves, new_moves)}
			)

			if is_modify:
				moves_vals_list = []
				for move in moves.with_context(include_business_fields=True):
					data = move.copy_data({'date': self.date})[0]
					data['line_ids'] = [line for line in data['line_ids'] if line[2]['display_type'] in ('product', 'line_section', 'line_note')]
					moves_vals_list.append(data)
				new_moves = self.env['account.move'].create(moves_vals_list)

			moves_to_redirect |= new_moves

		#REBATE CREDIT NOTE
		get_rebate_account = self.env['account.account']
		if self.rebate_type == 'indoor':
			get_rebate_account = self.env.company.xf_rebate_account_id if self.env.company.xf_rebate_account_id else False
		else:
			get_rebate_account = self.env.company.xf_rebate_account_outdoor_id if self.env.company.xf_rebate_account_outdoor_id else False

		if moves_to_redirect and get_rebate_account and self.rebate_percentage > 0:
			for cn in moves_to_redirect:
				cn.invoice_line_ids.unlink()
				invoice_line_ids = []
				line_values = {
					'account_id': get_rebate_account.id,
					'name': get_rebate_account.name,
					'quantity': 1,
					'price_unit': self.rebate_amount,
					'tax_ids': cn.company_id.account_sale_tax_id
				}
				invoice_line_ids.append((0,0,line_values))
				cn.write({'invoice_line_ids': invoice_line_ids,'cn_rebate_type': self.type})

		self.new_move_ids = moves_to_redirect

		if self.type == 'rebate' and self.rebate_percentage > 0:
			return {'type': 'ir.actions.client', 'tag': 'reload'}
		else:
			# Create action.
			action = {
				'name': _('Reverse Moves'),
				'type': 'ir.actions.act_window',
				'res_model': 'account.move',
			}
			if len(moves_to_redirect) == 1:
				action.update({
					'view_mode': 'form',
					'res_id': moves_to_redirect.id,
					'context': {'default_move_type':  moves_to_redirect.move_type},
				})
			else:
				action.update({
					'view_mode': 'tree,form',
					'domain': [('id', 'in', moves_to_redirect.ids)],
				})
				if len(set(moves_to_redirect.mapped('move_type'))) == 1:
					action['context'] = {'default_move_type':  moves_to_redirect.mapped('move_type').pop()}
			return action
				