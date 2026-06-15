from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta
from num2words import num2words

class XfGenerateSoaReportWizard(models.TransientModel):
	_name = "xf.generate.soa.report.wizard"
	_description = 'Xingfloor SOA Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	invoice_ids = fields.Many2many('account.move', 'xf_soa_report_invoice_rel','xf_soa_report_wiz_id','invoice_id')
	report_type = fields.Selection([
		("salesperson", "Salesperson"),
		("partner", "Customer"),
		("summary", "Summary"),
	], default=False)
	xf_soa_reportline_wiz_ids = fields.One2many('xf.generate.soa.line.report.wizard', 'xf_generate_soa_report_wiz_id')
	company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
	partner_id = fields.Many2one('res.partner', string="Customer")
	today_date = fields.Datetime('Today Date', default=lambda self: fields.Datetime.now())
	salesperson_id = fields.Many2one('res.users', 'Salesperson')
	partner_ids = fields.Many2many('res.partner', 'soa_report_partner_rel','soa_report_wiz_id','partner_id', string="Partners", company="_compute_other_partner", store=True)
	related_partner_ids = fields.Many2many('res.partner', 'soa_related_partner_rel','soa_related_id','partner_id', string="Related Partner", compute="_compute_other_partner", store=True)
	customer_ids = fields.Many2many('res.partner', 'soa_customer_partner_rel','soa_customer_id','partner_id', string="Customers", domain=lambda self: self._get_partner_domain())
	date = fields.Date('Date')
	is_salesperson = fields.Boolean('Is Salesperson')
	include_rebate = fields.Boolean('Include Rebate', default=False)
	order_by_type = fields.Selection([
        ('outstanding_bill', 'Outstanding Bill'),
		('outstanding_without_cn', 'Outstanding Without Credit Note'),
        ('payment_below_bill', 'Payment Below Bill'),
    ], string='Order By', default='outstanding_bill', required=True)

	@api.depends('customer_ids','customer_ids.related_partner_ids')
	def _compute_other_partner(self):
		if self.customer_ids:
			related_partner_ids = self.customer_ids.mapped('related_partner_ids')
			if related_partner_ids:
				self.related_partner_ids = related_partner_ids
			else:
				self.related_partner_ids = False
		else:
			self.related_partner_ids = False

		if self.customer_ids or self.related_partner_ids:
			partners = self.customer_ids + self.related_partner_ids
			self.partner_ids = partners
		else:
			self.partner_ids = False


	def _get_partner_domain(self):
		domain = []
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'salesperson' in user_type:
			partner = self.env['res.partner']
			child_ids = self.env['res.partner'].sudo().search([
				('has_salesperson', '=', True),
				('salesperson_ids', 'in', [self.env.user.id])
			])
			parent_ids = child_ids.mapped('parent_id.id')
			parents = self.env['res.partner'].sudo().search([
				('salesperson_ids', '=', False),
				('company_type', '=', 'person')
			])
			partner_list = list(set(parent_ids + parents.ids + child_ids.ids))
			domain = [('id', 'in', partner_list)]
		return domain

	def _get_lines(self, partner):
		partner_ids = partner
		if partner.company_type == 'company':
			child_ids = partner.child_ids.filtered(lambda x: x.type == 'contact')
			if child_ids:
				partner_ids = partner + child_ids

		end_date_str = self.end_date.strftime('%Y-%m-%d')
		start_date_str = self.start_date.strftime('%Y-%m-%d')

		invoices = self.env['account.move'].sudo().search([
			('partner_id', 'in', partner_ids.ids),
			('company_id', '=', self.env.company.id),
			('invoice_date', '>=', start_date_str),
			('invoice_date', '<=', end_date_str),
			('move_type', 'in', ['out_invoice', 'out_refund']),
			('state', '=', 'posted')
		], order='invoice_date asc, name asc')

		grouped_data = {
			'value': [],
			'total_balance': 0,
			'more_than_150_days': 0,
			'121_to_150_days': 0,
			'91_to_120_days': 0,
			'61_to_90_days': 0,
			'31_to_60_days': 0,
			'current': 0,
		}

		all_lines = []
		processed_invoice_ids = set()

		for inv in invoices:

			if inv.id in processed_invoice_ids:
				continue

			if self.order_by_type == 'outstanding_without_cn' and inv.move_type == 'out_refund':
				continue

			if inv.move_type == 'out_refund':
				receivable_lines = inv.line_ids.filtered(lambda x: x.account_id.account_type == 'asset_receivable')
				linked_to_invoice = False
				for l in receivable_lines:
					for match in l.matched_debit_ids:
						if match.debit_move_id.move_id.move_type == 'out_invoice':
							linked_to_invoice = True
							break
					for match in l.matched_credit_ids:
						if match.credit_move_id.move_id.move_type == 'out_invoice':
							linked_to_invoice = True
							break
				if linked_to_invoice:
					continue

			processed_invoice_ids.add(inv.id)

			receivable_lines = inv.line_ids.filtered(lambda x: x.account_id.account_type == 'asset_receivable')
			debit = sum(receivable_lines.mapped('debit'))
			credit = sum(receivable_lines.mapped('credit'))
			
			if inv.move_type == 'out_refund':
				description = inv.journal_id.name
				if inv.ref:
					description = f"{description} # {inv.ref}"
			else:
				description = inv.jobsite_address or ''

			block = [{
				'date': inv.invoice_date.strftime('%d/%m/%Y') if inv.invoice_date else '',
				'ref_no': inv.name,
				'description': description,
				'debit': debit,
				'credit': credit,
				'balance': 0 
			}]

			if inv.invoice_payments_widget:
				content = inv.invoice_payments_widget.get('content', [])
				processed_moves = set()

				for ctn in content:
					move_id = ctn.get('move_id')
					if not move_id or move_id in processed_moves:
						continue
					processed_moves.add(move_id)

					entry = self.env['account.move'].browse(move_id)
					if self.order_by_type == 'outstanding_without_cn' and entry.move_type == 'out_refund':
						continue
						
					if not entry or entry.move_type not in ('entry', 'out_refund'):
						continue

					entry_lines = entry.line_ids.filtered(lambda x: x.account_id.account_type == 'asset_receivable')
					p_debit = sum(entry_lines.mapped('debit'))
					p_credit = sum(entry_lines.mapped('credit'))

					ref_no = (ctn.get('ref') or '').split('(')[0]
					payment_memo = entry.payment_id.ref if entry.payment_id and entry.payment_id.ref else ""
					credit_note_memo = entry.ref if entry.move_type == 'out_refund' and entry.ref else ""

					desc = ctn.get('journal_name', '')
					if credit_note_memo:
						desc = f"{desc} # {credit_note_memo}"
					elif payment_memo:
						desc = f"{desc} # {payment_memo}"

					block.append({
						'date': entry.invoice_date.strftime('%d/%m/%Y') if entry.invoice_date else '',
						'ref_no': ref_no,
						'description': desc,
						'debit': p_debit,
						'credit': p_credit,
						'balance': 0 
					})

			if inv.invoice_payments_widget:
				content = inv.invoice_payments_widget.get('content', [])

				for ctn in content:
					move_id = ctn.get('move_id')
					if not move_id:
						continue

					entry = self.env['account.move'].browse(move_id)
					payment = entry.payment_id
					if not payment or payment.is_reconciled:
						continue

					allocated_for_this_invoice = 0.0
					invoice_recv_lines = inv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')

					for inv_line in invoice_recv_lines:
						for m in inv_line.matched_credit_ids:
							if m.credit_move_id.payment_id == payment:
								allocated_for_this_invoice += m.amount
						for m in inv_line.matched_debit_ids:
							if m.debit_move_id.payment_id == payment:
								allocated_for_this_invoice += m.amount

					if allocated_for_this_invoice == 0:
						continue

					leftover = round(payment.amount - allocated_for_this_invoice, 2)
					if leftover > 0:
						desc = ctn.get('journal_name', '')
						payment_memo = payment.ref or ""
						if payment_memo:
							desc = f"{desc} # {payment_memo}"
						desc = f"{desc} (Overpaid)"

						block.append({
							'date': payment.date.strftime('%d/%m/%Y') if payment.date else '',
							'ref_no': payment.name,
							'description': desc,
							'debit': 0,
							'credit': leftover,
							'balance': 0 
						})

			total = abs(sum(receivable_lines.mapped('balance')))
			residual = abs(inv.amount_residual)

			if residual == 0:
				status = 'paid'
			elif residual < total:
				status = 'partial'
			else:
				status = 'unpaid'

			aging_amount = residual
			
			if self.order_by_type == 'outstanding_without_cn' and inv.move_type == 'out_invoice':
				reconciled_cn_sum = 0.0
				for line in inv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable'):
					for partial in (line.matched_credit_ids + line.matched_debit_ids):
						counterpart = partial.credit_move_id if line == partial.debit_move_id else partial.debit_move_id
						if counterpart.move_id.move_type == 'out_refund':
							reconciled_cn_sum += partial.amount
				
				aging_amount += reconciled_cn_sum

			show_in_report = False
			if self.order_by_type == 'payment_below_bill':
				show_in_report = True
			elif status in ('partial', 'unpaid'):
				show_in_report = True

			if inv.move_type == 'out_invoice' and inv.invoice_date and show_in_report and aging_amount > 0:
				invoice_age = (datetime.strptime(end_date_str, '%Y-%m-%d').date() - inv.invoice_date).days
				if invoice_age > 150:
					grouped_data['more_than_150_days'] += aging_amount
				elif 121 <= invoice_age <= 150:
					grouped_data['121_to_150_days'] += aging_amount
				elif 91 <= invoice_age <= 120:
					grouped_data['91_to_120_days'] += aging_amount
				elif 61 <= invoice_age <= 90:
					grouped_data['61_to_90_days'] += aging_amount
				elif 31 <= invoice_age <= 60:
					grouped_data['31_to_60_days'] += aging_amount
				else:
					grouped_data['current'] += aging_amount

			if self.order_by_type == 'payment_below_bill':
				all_lines.extend(block)
			else:
				if status in ('partial', 'unpaid'):
					all_lines.extend(block)

		running_balance = 0
		for line in all_lines:
			running_balance += (line['debit'] - line['credit'])
			line['balance'] = running_balance

		grouped_data['value'] = all_lines
		grouped_data['total_balance'] = running_balance
		return grouped_data

	def _get_total_balance_string(self, total):
		total_balance = round(total, 2)
		whole = int(total_balance)
		cents = int(round((total_balance - whole) * 100))

		whole_words = num2words(whole).replace('-', ' ').replace(',', '').upper()
		cents_words = num2words(cents).replace('-', ' ').replace(',', '').upper()

		total_balance_str = f"{whole_words} AND CENTS {cents_words} ONLY"
		return total_balance_str

	@api.model
	def default_get(self, fields_list):
		res = super(XfGenerateSoaReportWizard, self).default_get(fields_list)
		today = datetime.now()
		first_day = today.replace(day=1)
		last_day = first_day + relativedelta(months=1, days=-1)
		
		is_salesperson = False
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'salesperson' in user_type:
			is_salesperson = True
		res.update({
			# 'start_date': first_day.date(),
			'end_date': last_day.date(),
			'salesperson_id': self.env.user.id,
			'report_type': 'partner',
			'is_salesperson': is_salesperson,
		})
		return res

	def _get_invoices(self):
		invoices = self.env['account.move'].sudo().search([
			('state','=','posted'),
			('invoice_date','<=',self.end_date),
			('move_type','=','out_invoice'),
			('partner_id.id', '=', self.partner_id.id),
			('payment_state','not in', ['in_payment','paid'])
		])
  
		return invoices

	def _get_soa_salesperson_values(self):
		invoices = self.env['account.move'].sudo().search([
			('state','=','posted'),
			('invoice_date','<=',self.end_date),
			('move_type','=','out_invoice'),
			('payment_state','not in',['paid']),
			('invoice_user_id','=',self.env.user.id)
		])
		grouped_data = {}
		for inv in invoices:
			partner = inv.partner_id.name
			if partner not in grouped_data:
				grouped_data[partner] = []

			invoice_date = inv.invoice_date
			if invoice_date:
				invoice_date = invoice_date.strftime('%d/%m/%Y')
			invoice_date_due = inv.invoice_date_due
			if invoice_date_due:
				invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

			cn_amount = 0
			credit_notes = self.env['account.move'].sudo().search([
				('state','=','posted'),
				('partner_id','=',inv.partner_id.id),
				('move_type','=','out_refund'),
			])
			for cn in credit_notes:
				if cn.invoice_payments_widget:
					widget = cn.invoice_payments_widget
					content = widget['content'] if 'content' in widget else False
					for ct in content:
						if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
							cn_amount += ct['amount']
					else:
						pass
				else:
					pass

			payment_amount = 0
			if inv.payment_state in 'in_payment':
				widget = cn.invoice_payments_widget
				content = widget['content'] if 'content' in widget else False
				for pay in content:
					if pay.get('amount') and pay.get('move_id') and pay.get('move_id') == inv.id:
						payment_amount += pay['amount']

			current_paid = 0
			if inv.payment_state not in ['in_payment','paid']:
				payments = self.env['account.payment'].sudo().search([
					('state','=','posted'),
					('move_id','=',inv.id),
					('company_id','=',self.env.company.id)
				])
				for payment in payments:
					current_paid += payment.amount

			grouped_data[partner].append({
				'invoice_date': invoice_date,
				'invoice_date_due': invoice_date_due,
				'name': inv.name,
				'description': inv.jobsite_address,
				'agent': inv.invoice_user_id.name,
				'amount': float(inv.amount_total_signed),
				'cn': float(cn_amount),
				'payment_amount': float(payment_amount),
				'amount_residual_signed': float(inv.amount_residual_signed),
				'balance': float(inv.amount_residual_signed),
				'currency_id': inv.currency_id.name,
				'customer_code': inv.partner_id.customer_code,
				'current_paid': float(current_paid)
			})
		return grouped_data

	def _get_soa_values(self):
		domain = [
			('state','=','posted'),
			# ('invoice_date','>=',self.start_date),
			('invoice_date','<=',self.end_date),
			('move_type','=','out_invoice'),
			('payment_state','not in',['paid']),
		]
  
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		
		if self.partner_id:
			domain.append(('partner_id.id', '=', self.partner_id.id))
   
		if 'salesperson' in user_type and 'admin' not in user_type and not self.env.user.has_group('base.group_system'):
			domain.append(('invoice_user_id.id', '=', self.salesperson_id.id))

		invoices = self.env['account.move'].sudo().search(domain)
  
		grouped_data = {}
		for inv in invoices:
			partner = inv.partner_id.name
			if partner not in grouped_data:
				grouped_data[partner] = []

			invoice_date = inv.invoice_date
			if invoice_date:
				invoice_date = invoice_date.strftime('%d/%m/%Y')
			invoice_date_due = inv.invoice_date_due
			if invoice_date_due:
				invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

			cn_amount = 0
			credit_notes = self.env['account.move'].sudo().search([
				('state','=','posted'),
				('partner_id','=',inv.partner_id.id),
				('move_type','=','out_refund'),
			])
			for cn in credit_notes:
				if cn.invoice_payments_widget:
					widget = cn.invoice_payments_widget
					content = widget['content'] if 'content' in widget else False
					for ct in content:
						if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
							cn_amount += ct['amount']
					else:
						pass
				else:
					pass

			payment_amount = 0
			if inv.payment_state in 'in_payment':
				widget = inv.invoice_payments_widget
				content = widget['content'] if 'content' in widget else False
				for pay in content:
					if pay.get('amount') and pay.get('move_id') and pay.get('move_id') == inv.id:
						payment_amount += pay['amount']

			current_paid = 0
			if inv.payment_state not in ['in_payment','paid']:
				payments = self.env['account.payment'].sudo().search([
					('state','=','posted'),
					('move_id','=',inv.id),
					('company_id','=',self.env.company.id)
				])
				for payment in payments:
					current_paid += payment.amount

			grouped_data[partner].append({
				'invoice_date': invoice_date,
				'invoice_date_due': invoice_date_due,
				'name': inv.name,
				'description': inv.jobsite_address,
				'agent': inv.invoice_user_id.name,
				'amount': float(inv.amount_total_signed),
				'cn': float(cn_amount),
				'payment_amount': float(payment_amount),
				'amount_residual_signed': float(inv.amount_residual_signed),
				'balance': float(inv.amount_residual_signed),
				'currency_id': inv.currency_id.name,
				'customer_code': inv.partner_id.customer_code,
				'current_paid': float(current_paid)
			})
		return grouped_data


	def action_print_soa_xlsx(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'salesperson' in user_type and self.report_type == 'summary':
			raise ValidationError("Sorry, you are not allowed to print by summary")

		invoices = self._get_invoices()
		self.invoice_ids = invoices

		return self.env.ref('xingfloor_custom.xf_soa_report_xlsx_action').report_action(self)

	def action_print_soa_pdf(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if self.env.context.get('from_partner'):
			if user_type and 'admin' not in user_type and 'salesperson' not in user_type and self.report_type == 'summary' and not self.env.user.has_group('base.group_system'):
				raise ValidationError("Sorry, you are not allowed to print by summary")
		else:
			if user_type and 'salesperson' in user_type and self.report_type == 'summary':
				raise ValidationError("Sorry, you are not allowed to print by summary")
			
		report_action = self.env.ref('xingfloor_custom.os_partner_soa_pdf_report_action').report_action(self)
		report_action.update({'close_on_report_download':False})
		return report_action

	def action_view_invoices(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if user_type and 'salesperson' in user_type and self.report_type == 'summary':
			raise ValidationError("Sorry, you are not allowed to print by summary")
		invoices = self._get_invoices()
		action = {
			'type': 'ir.actions.act_window',
			'name': 'Invoices of SOA Report',
			'res_model': 'account.move',
			'view_mode': 'tree,form',  # Tree first, then Form
			'target': 'current',
			'domain': [('id', 'in', invoices.ids)],
			'context': {}
		}

		if len(invoices) == 1:
			action.update({'view_mode': 'form', 'res_id': invoices.id})

		if self.report_type == 'salesperson':
			action.update({'context': {'group_by': 'invoice_user_id', 'expand': 1}})

		return action


	@api.onchange('report_type','end_date')
	def onchange_report_type(self):
		user_type = self.env.user.xf_user_type_ids.mapped('type')
		if self.report_type != False and user_type and 'salesperson' not in user_type and self.end_date:
			invoices = self._get_invoices()

			lines = []
			for inv in invoices:
				invoice_date = inv.invoice_date
				if invoice_date:
					invoice_date = invoice_date.strftime('%d/%m/%Y')

				invoice_date_due = inv.invoice_date_due
				if invoice_date_due:
					invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

				today_date = datetime.today()
				expiry_days = (today_date.date() - inv.invoice_date).days
				is_due = False
				if inv.invoice_date_due and today_date and inv.invoice_date_due < today_date.date():
					expiry_days_from_duedate = (today_date.date() - inv.invoice_date).days
					company = self.env.company
					if company and expiry_days_from_duedate > company.xf_soa_range_due_date:
						is_due = True

				amount_before_rebate = 0
				# get_rebate_account = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rebate_account_id'))
				get_rebate_account = self.env.company.xf_rebate_account_id.id if self.env.company.xf_rebate_account_id else False
				if get_rebate_account and inv.is_rebate and inv.rebate_amount > 0:
					invlines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id != get_rebate_account)
					for line in invlines:
						amount_before_rebate += line.price_total
				else:
					amount_before_rebate = inv.amount_total_signed

				values = {
					'salesperson_id': inv.invoice_user_id.id,
					'invoice_date': inv.invoice_date,
					'invoice_date_due': inv.invoice_date_due,
					'partner_id': inv.partner_id.id,
					'jobsite_address': inv.jobsite_address,
					'invoice_name': inv.name,
					'invoice_amount': inv.amount_total_signed,
					'invoice_amount_before_rebate': amount_before_rebate,
					'outstanding_amount': inv.amount_residual_signed,
					'payment_term_id': inv.invoice_payment_term_id.id,
					'expiry_date': expiry_days,
					'currency_id': inv.currency_id.id,
					'is_due': is_due
				}
				lines.append((0,0,values))

			self.update({'xf_soa_reportline_wiz_ids': False})
			self.update({'xf_soa_reportline_wiz_ids': lines})
		else:
			self.update({'xf_soa_reportline_wiz_ids': False})


class XfGenerateSoaLineReportWizard(models.TransientModel):
	_name = "xf.generate.soa.line.report.wizard"
	_description = 'Xingfloor Generate SOA Line Wizard'
	_order = "salesperson_id, invoice_date"

	xf_generate_soa_report_wiz_id = fields.Many2one('xf.generate.soa.report.wizard')
	invoice_date = fields.Date('Invoice Date')
	invoice_name = fields.Char('Inv No.')
	partner_id = fields.Many2one('res.partner', 'Cust Name')
	jobsite_address = fields.Text('Jobsite Address')
	invoice_amount = fields.Monetary('Inv Amount')
	invoice_amount_before_rebate = fields.Monetary('Inv Amount Before Rebate')
	outstanding_amount = fields.Monetary('Outstanding')
	payment_term_id = fields.Many2one('account.payment.term', 'Payment Terms')
	expiry_date = fields.Integer('Expiry Date')
	invoice_date_due = fields.Date('Invoice Date Due')
	salesperson_id = fields.Many2one('res.users', 'Salesperson')
	company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
	currency_id = fields.Many2one('res.currency', 'Currency')
	is_due = fields.Boolean('Is Due')
