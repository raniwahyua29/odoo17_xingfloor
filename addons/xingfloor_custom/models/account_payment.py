# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from datetime import datetime

class AccountPayment(models.Model):
	_inherit = "account.payment"

	is_manual_currency_rate = fields.Boolean('Apply Manual Exchange')
	manual_currency_rate = fields.Float('Rate', digits=(12,12), tracking=500)
	main_currency_id = fields.Many2one('res.currency', 'Main Currency', related="company_id.currency_id")
	amount_in_main_currency = fields.Float('Amount in Main Currency', compute="_compute_amount_in_main_currency_from_payment", store=True)
	cheque_number = fields.Char('Cheque Number')

	@api.model
	def create(self, vals):
		if not vals.get('date'):
			vals['date'] = datetime.now().strftime('%Y-%m-%d')

		expiration_dt = datetime.strptime(str(vals.get('date')), '%Y-%m-%d')
		year = expiration_dt.strftime('%y')
		month = expiration_dt.strftime('%m')

		if vals.get('payment_type') == 'inbound':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.payment.inbound'),('company_id','=',self.env.company.id)], limit=1)
		elif vals.get('payment_type') == 'outbound':
			sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'xf.account.payment.outbound'),('company_id','=',self.env.company.id)], limit=1)

		if sequence:
			prefix = sequence.prefix or ''
			padding = sequence.padding or 0
			last_account_payment = self.env['account.payment'].sudo().search([('name', 'like', f"{prefix}{year}{month}%")], order='name desc', limit=1)
			
			number = sequence.number_next_actual
			if last_account_payment and prefix in last_account_payment.name and not number:
				last_number = last_account_payment.name.replace(f"{prefix}{year}{month}", '')
				if last_number.isdigit():
					number = int(last_number) + sequence.number_increment

			while True:
				next_number = f"{prefix}{year}{month}{str(number).zfill(padding)}"
				if not self.env['account.payment'].search([('name', '=', next_number)]):
					vals['name'] = next_number
					sequence.number_next_actual = number + sequence.number_increment
					break
				number += sequence.number_increment

		return super(AccountPayment, self).create(vals)

	def _compute_amount_company_currency_signed(self):
		for payment in self:
			liquidity_lines = payment._seek_for_lines()[0]
			payment.amount_company_currency_signed = sum(liquidity_lines.mapped('balance'))

			if payment.amount_total_signed != payment.amount_company_currency_signed:
				payment.amount_company_currency_signed = payment.amount_total_signed

	@api.depends('is_manual_currency_rate','amount','manual_currency_rate')
	def _compute_amount_in_main_currency_from_payment(self):
		for pay in self:
			if pay.main_currency_id.id == pay.currency_id.id:
				pay.manual_currency_rate = 1

			if pay.is_manual_currency_rate and  pay.amount and pay.manual_currency_rate:
				amount_in_main_currency = pay.amount * pay.manual_currency_rate
				pay.amount_in_main_currency = amount_in_main_currency
			elif not pay.is_manual_currency_rate:
				pay.amount_in_main_currency = 0
				pay.manual_currency_rate = pay.company_id.currency_id.rate

	def _prepare_move_line_default_vals(self, write_off_line_vals=None, force_balance=None):
		"""Align payment SGD amounts with invoice FX (12 dp vendor, 2 dp customer)."""
		vals_list = super()._prepare_move_line_default_vals(
			write_off_line_vals=write_off_line_vals,
			force_balance=force_balance,
		)
		if (
			self.currency_id == self.company_id.currency_id
			or force_balance is not None
		):
			return vals_list

		aml = self.env['account.move.line']
		rate = self.env['res.currency']._get_conversion_rate(
			self.company_id.currency_id,
			self.currency_id,
			self.company_id,
			self.date,
		)
		if not rate:
			return vals_list
		is_purchase = aml._xf_is_purchase_fx_payment(self.partner_type)
		rate = aml._xf_round_currency_rate(rate, is_purchase)
		# Core always prepends liquidity + counterpart before write-off lines.
		for vals in vals_list[:2]:
			if 'amount_currency' not in vals:
				continue
			balance = aml._xf_round_company_journal_amount(
				vals['amount_currency'] / rate,
				is_purchase=is_purchase,
				company=self.company_id,
			)
			if balance > 0.0:
				vals['debit'], vals['credit'] = balance, 0.0
			elif balance < 0.0:
				vals['debit'], vals['credit'] = 0.0, -balance
			else:
				vals['debit'] = vals['credit'] = 0.0
		return vals_list
