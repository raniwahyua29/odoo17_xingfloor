from odoo import api, fields, models
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError, ValidationError

class AccountPaymentRegister(models.TransientModel):
	_inherit = 'account.payment.register'

	is_manual_currency_rate = fields.Boolean('Apply Manual Exchange', force_save=True)
	manual_currency_rate = fields.Float('Rate', digits=(12,12), tracking=500, compute="_compute_corrective_amount", store=True, force_save=True)
	main_currency_id = fields.Many2one('res.currency', 'Main Currency', related="company_id.currency_id")
	amount_in_main_currency = fields.Float('Amount in Main Currency', compute="_compute_amount_in_main_currency", store=True)
	corrective_amount = fields.Float('Corrective Amount', compute="_compute_corrective_amount", store=True)

	@api.depends('can_edit_wizard', 'source_amount', 'source_amount_currency', 'source_currency_id', 'company_id', 'currency_id', 'payment_date','corrective_amount')
	def _compute_amount(self):
		for wizard in self:
			if wizard.corrective_amount > 0:
				batch_result = wizard._get_batches()[0]
				corrective_amount = wizard._get_total_amount_in_wizard_currency_to_full_reconcile(batch_result)[0]

				amount = wizard.corrective_amount
				wizard.amount = amount
				wizard.corrective_amount = corrective_amount
			elif not wizard.journal_id or not wizard.currency_id or not wizard.payment_date:
				wizard.amount = wizard.amount
			elif wizard.source_currency_id and wizard.can_edit_wizard:
				batch_result = wizard._get_batches()[0]
				wizard.amount = wizard._get_total_amount_in_wizard_currency_to_full_reconcile(batch_result)[0]
			else:
				# The wizard is not editable so no partial payment allowed and then, 'amount' is not used.
				wizard.amount = None

	@api.depends('can_edit_wizard', 'amount','manual_currency_rate')
	def _compute_payment_difference(self):
		for wizard in self:
			if wizard.can_edit_wizard and wizard.payment_date:
				batch_result = wizard._get_batches()[0]
				total_amount_residual_in_wizard_currency = wizard\
					._get_total_amount_in_wizard_currency_to_full_reconcile(batch_result, early_payment_discount=False)[0]
				if wizard.is_manual_currency_rate and wizard.manual_currency_rate != 0:
					# corrective_amount = wizard.source_amount / wizard.manual_currency_rate
					wizard.payment_difference = wizard.corrective_amount - wizard.amount
				else:
					wizard.payment_difference = total_amount_residual_in_wizard_currency - wizard.amount
			else:
				wizard.payment_difference = 0.0

	@api.depends('amount','corrective_amount')
	def _compute_amount_in_main_currency(self):
		for pay in self:
			if pay.corrective_amount > 0 and pay.amount != pay.corrective_amount and pay.corrective_amount > pay.amount:
				amount_in_main_currency = pay.amount * pay.manual_currency_rate
				pay.amount_in_main_currency = amount_in_main_currency


	@api.depends('is_manual_currency_rate','manual_currency_rate')
	def _compute_corrective_amount(self):
		for pay in self:
			if pay.is_manual_currency_rate and pay.manual_currency_rate == 0:
				pay.manual_currency_rate = pay.currency_id.inverse_rate

			if pay.is_manual_currency_rate and pay.manual_currency_rate:
				corrective_amount = pay.source_amount / pay.manual_currency_rate
				pay.corrective_amount = corrective_amount
			else:
				pay.amount_in_main_currency = pay.source_amount
				pay.manual_currency_rate = 0
				pay.corrective_amount = 0

	@api.onchange('currency_id')
	def onchange_currency(self):
		for pay in self:
			if pay.currency_id:
				pay.manual_currency_rate = pay.currency_id.inverse_rate
				corrective_amount = pay.source_amount / pay.manual_currency_rate
				pay.corrective_amount = corrective_amount
			else:
				pay.manual_currency_rate = 0.0


	def _create_payment_vals_from_wizard(self, batch_result):
		payment_vals = {
			'date': self.payment_date,
			'amount': self.amount,
			'payment_type': self.payment_type,
			'partner_type': self.partner_type,
			'ref': self.communication,
			'journal_id': self.journal_id.id,
			'company_id': self.company_id.id,
			'currency_id': self.currency_id.id,
			'partner_id': self.partner_id.id,
			'partner_bank_id': self.partner_bank_id.id,
			'payment_method_line_id': self.payment_method_line_id.id,
			'destination_account_id': self.line_ids[0].account_id.id,
			'write_off_line_vals': [],
			'manual_currency_rate': self.manual_currency_rate,
			'amount_in_main_currency': self.amount_in_main_currency,
			'is_manual_currency_rate': self.is_manual_currency_rate,
		}

		if self.payment_difference_handling == 'reconcile':
			if self.early_payment_discount_mode:
				epd_aml_values_list = []
				for aml in batch_result['lines']:
					if aml.move_id._is_eligible_for_early_payment_discount(self.currency_id, self.payment_date):
						epd_aml_values_list.append({
							'aml': aml,
							'amount_currency': -aml.amount_residual_currency,
							'balance': aml.currency_id._convert(-aml.amount_residual_currency, aml.company_currency_id, date=self.payment_date),
						})

				open_amount_currency = self.payment_difference * (-1 if self.payment_type == 'outbound' else 1)
				open_balance = self.currency_id._convert(open_amount_currency, self.company_id.currency_id, self.company_id, self.payment_date)
				early_payment_values = self.env['account.move']._get_invoice_counterpart_amls_for_early_payment_discount(epd_aml_values_list, open_balance)
				for aml_values_list in early_payment_values.values():
					payment_vals['write_off_line_vals'] += aml_values_list

			elif not self.currency_id.is_zero(self.payment_difference):

				if self.writeoff_is_exchange_account:
					# Force the rate when computing the 'balance' only when the payment has a foreign currency.
					# If not, the rate is forced during the reconciliation to put the difference directly on the
					# exchange difference.
					if self.currency_id != self.company_currency_id:
						payment_vals['force_balance'] = sum(batch_result['lines'].mapped('amount_residual'))
				else:
					if self.payment_type == 'inbound':
						# Receive money.
						write_off_amount_currency = self.payment_difference
					else:  # if self.payment_type == 'outbound':
						# Send money.
						write_off_amount_currency = -self.payment_difference

					payment_vals['write_off_line_vals'].append({
						'name': self.writeoff_label,
						'account_id': self.writeoff_account_id.id,
						'partner_id': self.partner_id.id,
						'currency_id': self.currency_id.id,
						'amount_currency': write_off_amount_currency,
						'balance': self.currency_id._convert(write_off_amount_currency, self.company_id.currency_id, self.company_id, self.payment_date),
					})

		return payment_vals


	def _create_payment_vals_from_batch(self, batch_result):
		batch_values = self._get_wizard_values_from_batch(batch_result)

		if batch_values['payment_type'] == 'inbound':
			partner_bank_id = self.journal_id.bank_account_id.id
		else:
			partner_bank_id = batch_result['payment_values']['partner_bank_id']

		payment_method_line = self.payment_method_line_id

		if batch_values['payment_type'] != payment_method_line.payment_type:
			payment_method_line = self.journal_id._get_available_payment_method_lines(batch_values['payment_type'])[:1]

		payment_vals = {
			'date': self.payment_date,
			'amount': batch_values['source_amount_currency'],
			'payment_type': batch_values['payment_type'],
			'partner_type': batch_values['partner_type'],
			'ref': self._get_batch_communication(batch_result),
			'journal_id': self.journal_id.id,
			'company_id': self.company_id.id,
			'currency_id': batch_values['source_currency_id'],
			'partner_id': batch_values['partner_id'],
			'partner_bank_id': partner_bank_id,
			'payment_method_line_id': payment_method_line.id,
			'destination_account_id': batch_result['lines'][0].account_id.id,
			'write_off_line_vals': [],
			'manual_currency_rate': self.manual_currency_rate,
			'amount_in_main_currency': batch_values['amount_in_main_currency'],
			'is_manual_currency_rate': self.is_manual_currency_rate,
		}

		total_amount, mode = self._get_total_amount_using_same_currency(batch_result)
		currency = self.env['res.currency'].browse(batch_values['source_currency_id'])
		if mode == 'early_payment':
			payment_vals['amount'] = total_amount

			epd_aml_values_list = []
			for aml in batch_result['lines']:
				if aml.move_id._is_eligible_for_early_payment_discount(currency, self.payment_date):
					epd_aml_values_list.append({
						'aml': aml,
						'amount_currency': -aml.amount_residual_currency,
						'balance': currency._convert(-aml.amount_residual_currency, aml.company_currency_id, self.company_id, self.payment_date),
					})

			open_amount_currency = (batch_values['source_amount_currency'] - total_amount) * (-1 if batch_values['payment_type'] == 'outbound' else 1)
			open_balance = currency._convert(open_amount_currency, aml.company_currency_id, self.company_id, self.payment_date)
			early_payment_values = self.env['account.move']\
				._get_invoice_counterpart_amls_for_early_payment_discount(epd_aml_values_list, open_balance)
			for aml_values_list in early_payment_values.values():
				payment_vals['write_off_line_vals'] += aml_values_list

		return payment_vals


	@api.model
	def _get_wizard_values_from_batch(self, batch_result):
		''' Extract values from the batch passed as parameter (see '_get_batches')
		to be mounted in the wizard view.
		:param batch_result:    A batch returned by '_get_batches'.
		:return:                A dictionary containing valid fields
		'''
		payment_values = batch_result['payment_values']
		lines = batch_result['lines']
		company = lines[0].company_id._accessible_branches()[:1]

		source_amount = abs(sum(lines.mapped('amount_residual')))
		if payment_values['currency_id'] == company.currency_id.id:
			source_amount_currency = source_amount
		else:
			source_amount_currency = abs(sum(lines.mapped('amount_residual_currency')))

		amount_in_main_currency = 0
		if self.is_manual_currency_rate and self.manual_currency_rate:
			amount_in_main_currency = source_amount_currency * self.manual_currency_rate


		return {
			'company_id': company.id,
			'partner_id': payment_values['partner_id'],
			'partner_type': payment_values['partner_type'],
			'payment_type': payment_values['payment_type'],
			'source_currency_id': payment_values['currency_id'],
			'source_amount': source_amount,
			'source_amount_currency': source_amount_currency,
			'amount_in_main_currency': amount_in_main_currency,
		}

	@api.model
	def _get_batch_journal(self, batch_result):
		company = batch_result['lines'].company_id
		if len(company) > 1:
			company = company._accessible_branches()[:1]

		company_journal = company.xf_payment_journal_id
		if company_journal:
			return company_journal

		return super()._get_batch_journal(batch_result)