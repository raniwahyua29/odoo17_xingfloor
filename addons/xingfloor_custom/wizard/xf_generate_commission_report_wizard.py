from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta
import logging
_logger = logging.getLogger(__name__)
class XfGenerateCommissionReportWizard(models.TransientModel):
	_name = "xf.generate.commission.report.wizard"
	_description = 'Xingfloor Generate Commission Report Wizard'

	start_date = fields.Date('Start Date')
	end_date = fields.Date('End Date')
	invoice_ids = fields.Many2many('account.move', 'xf_commission_report_invoice_rel','xf_commission_report_wiz_id','invoice_id')
	commission_type = fields.Selection([
		("salesperson", "Salesperson"),
		("driver", "Driver"),
		("Installer", "Installer"),
	], default=False)
	xf_generate_commissionline_report_wiz_ids = fields.One2many('xf.generate.commission.line.report.wizard','xf_generate_commission_wiz_id')
	company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
	name = fields.Char(string='Report Number', compute='_compute_name', store=False)
	is_quarter = fields.Boolean(store=True)
	is_lh_order = fields.Boolean(default=False)
	total_commission = fields.Monetary(string="Total Commission", compute="_compute_total_commission", currency_field='currency_id')
	currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

	@api.onchange('commission_type')
	def _onchange_commission_type(self):
		for rec in self:
			if not rec.commission_type:
				return

			rec.is_quarter = False

	@api.onchange('is_quarter')
	def _onchange_is_quarter(self):
		for rec in self:
			if not rec.is_quarter:
				return

			today = fields.Date.context_today(self)

			current_month_start = today.replace(day=1)
			end_date = current_month_start - relativedelta(days=1)

			start_date = end_date.replace(day=1) - relativedelta(months=2)

			rec.start_date = start_date
			rec.end_date = end_date

	@api.depends('xf_generate_commissionline_report_wiz_ids.commission_amount')
	def _compute_total_commission(self):
		for rec in self:
			rec.total_commission = sum(
				rec.xf_generate_commissionline_report_wiz_ids.mapped('commission_amount')
			)

	def action_view_summary(self):
		Summary = self.env['xf.commission.summary']


		Summary.search([]).unlink()


		mapping = self._compute_summary()

		vals = []
		for uid, amount in mapping.items():
			vals.append({
				'user_id': uid,
				'commission_amount': amount,
			})

		Summary.create(vals)

		return {
			'type': 'ir.actions.act_window',
			'name': 'Commission Summary',
			'res_model': 'xf.commission.summary',
			'view_mode': 'tree',
			'target': 'current',
		}

	@api.depends('commission_amount', 'incentive_amount')
	def _compute_final_amount(self):
		for rec in self:
			rec.final_amount = rec.commission_amount + rec.incentive_amount

	@api.depends('start_date', 'end_date', 'commission_type')
	def _compute_name(self):
		for rec in self:
			if rec.start_date and rec.end_date:
				start = rec.start_date.strftime('%d/%m/%Y')
				end = rec.end_date.strftime('%d/%m/%Y')
				rec.name = f"{start} - {end}"
			else:
				rec.name = "Commission Report"
				
	@api.model
	def default_get(self, fields_list):
		res = super(XfGenerateCommissionReportWizard, self).default_get(fields_list)
		today = datetime.now()
		first_day = today.replace(day=1)
		last_day = first_day + relativedelta(months=1, days=-1)
		
		res.update({
			'start_date': first_day.date(),
			'end_date': last_day.date(),
		})
		return res

	def _is_plan_valid(self, plan):

		if not (plan and plan.state == 'approved' and plan.start_period and plan.end_period):
			return False

		if not (self.start_date and self.end_date):
			return False

		if plan.end_period < self.start_date:
			return False
		if plan.start_period > self.end_date:
			return False

		return True


	def _compute_summary(self):
		result = {}

		if not (self.start_date and self.end_date and self.commission_type):
			return result

		if self.commission_type == 'Installer':
			tasks = self.env['project.task'].search([
				('state', '=', '1_done'),
				('installation_date', '>=', self.start_date),
				('installation_date', '<=', self.end_date),
				('commission_plan_id.commission_type', '=', 'installer'),
			])

			for task in tasks:
				plan = task.commission_plan_id
				if not self._is_plan_valid(plan):
					continue
				if not task.referrer_id:
					continue

				users = task.referrer_id.user_ids.filtered(lambda u: u.active) or task.referrer_id.user_ids
				if not users:
					continue

				user = users[0]
				result.setdefault(user.id, 0.0)
				result[user.id] += task.commission or 0.0

		elif self.commission_type == 'driver':
			pickings = self.env['stock.picking'].search([
				('state', '=', 'done'),
				('date_done', '>=', self.start_date),
				('date_done', '<=', self.end_date),
				('commission_plan_id.commission_type', '=', 'driver'),
				('picking_type_code', '=', 'outgoing'),
			])

			for pick in pickings:
				plan = pick.commission_plan_id
				if not self._is_plan_valid(plan):
					continue
				if not pick.referrer_id:
					continue

				users = pick.referrer_id.user_ids.filtered(lambda u: u.active) or pick.referrer_id.user_ids
				if not users:
					continue

				user = users[0]
				result.setdefault(user.id, 0.0)
				result[user.id] += pick.commission or 0.0

		# ================= SALESPERSON =================
		elif self.commission_type == 'salesperson':
			invoices = self.env['account.move'].search([
				('move_type', '=', 'out_invoice'),
				('state', '=', 'posted'),
				('payment_date', '>=', self.start_date),
				('payment_date', '<=', self.end_date),
				('payment_state', '=', 'paid'),
				('referrer_id', '!=', False),
			])

			user_totals = {}

			for inv in invoices:
				partner = inv.referrer_id
				if not partner:
					continue

				plan = partner.commission_plan_id
				if not self._is_plan_valid(plan):
					continue

				users = partner.user_ids.filtered(lambda u: u.active) or partner.user_ids
				if not users:
					continue

				user = users[0]
				amount = float(inv.amount_untaxed or 0.0)

				user_totals.setdefault(user.id, 0.0)
				user_totals[user.id] += amount

			# hitung commission dari total invoice
			for user_id, amount_untaxed in user_totals.items():
				user = self.env['res.users'].browse(user_id)
				plan = user.partner_id.commission_plan_id
				if not plan or not self._is_plan_valid(plan):
					continue

				commission = 0.0
				for rule in plan.xf_commission_rule_percentage_ids:
					if (
						amount_untaxed >= rule.min_amount and
						(rule.max_amount == 0 or amount_untaxed <= rule.max_amount)
					):
						commission = amount_untaxed * rule.percentage
						break

				if commission:
					result[user_id] = commission

			if self.is_quarter:
				bonus_map = self._compute_quarter_bonus()

				quarter_result = {}
				for user_id, data in bonus_map.items():
					bonus = data.get('bonus', 0.0)
					if bonus > 0:
						quarter_result[user_id] = bonus

				result = quarter_result

		return {
			k: v for k, v in sorted(
				result.items(),
				key=lambda x: x[1],
				reverse=True
			) if v > 0
		}

	def action_generate_pdf(self):
		self.ensure_one()

		action = self.env.ref('xingfloor_custom.action_report_commission_summary').report_action(self)


		action.update({
			'close_on_report_download': True
		})

		return action

	@api.onchange('start_date', 'end_date', 'commission_type')
	def _onchange_preview(self):

		self.xf_generate_commissionline_report_wiz_ids = [(5, 0, 0)]

		if not (self.start_date and self.end_date and self.commission_type):
			return

		result = {}
		detail_map = {}

		if self.commission_type == 'Installer':
			tasks = self.env['project.task'].search([
				('state', '=', '1_done'),
				('installation_date', '>=', self.start_date),
				('installation_date', '<=', self.end_date),
				('commission_plan_id.commission_type', '=', 'installer'),
			])

			for task in tasks:
				plan = task.commission_plan_id
				if not self._is_plan_valid(plan):
					continue

				if not task.referrer_id:
					continue

				users = task.referrer_id.user_ids.filtered(lambda u: u.active) or task.referrer_id.user_ids
				if not users:
					continue

				user = users[0]

				result.setdefault(user.id, 0.0)
				result[user.id] += task.commission or 0.0

		if self.commission_type == 'driver':
			pickings = self.env['stock.picking'].search([
				('state', '=', 'done'),
				('date_done', '>=', self.start_date),
				('date_done', '<=', self.end_date),
				('commission_plan_id.commission_type', '=', 'driver'),
				('picking_type_code', '=', 'outgoing'),
			])

			for pick in pickings:
				plan = pick.commission_plan_id
				if not self._is_plan_valid(plan):
					continue

				if not pick.referrer_id:
					continue

				users = pick.referrer_id.user_ids.filtered(lambda u: u.active) or pick.referrer_id.user_ids
				if not users:
					continue

				user = users[0]

				result.setdefault(user.id, 0.0)
				result[user.id] += pick.commission or 0.0

		if self.commission_type == 'salesperson':
			invoices = self.env['account.move'].search([
				('move_type', '=', 'out_invoice'),
				('state', '=', 'posted'),
				('payment_date', '>=', self.start_date),
				('payment_date', '<=', self.end_date),
				('payment_state', '=', 'paid'),
				('referrer_id', '!=', False),
			])

			user_totals = {}

			for inv in invoices:
				partner = inv.referrer_id
				if not partner:
					continue

				plan = partner.commission_plan_id

				if not self._is_plan_valid(plan):
					continue

				users = partner.user_ids.filtered(lambda u: u.active) or partner.user_ids
				if not users:
					continue

				user = users[0]
				amount = float(inv.amount_untaxed or 0.0)

				user_totals.setdefault(user.id, 0.0)
				user_totals[user.id] += amount

			for user_id, amount_untaxed in user_totals.items():
				user = self.env['res.users'].browse(user_id)
				plan = user.partner_id.commission_plan_id
				if not plan or not self._is_plan_valid(plan):
					continue

				commission = 0.0
				for rule in plan.xf_commission_rule_percentage_ids:
					if (
						amount_untaxed >= rule.min_amount and
						(rule.max_amount == 0 or amount_untaxed <= rule.max_amount)
					):
						commission = amount_untaxed * rule.percentage
						break

				if commission:
					result[user_id] = commission

		bonus_map = self._compute_quarter_bonus() 
		is_quarter = bool(self.is_quarter)

		lines = []
		seq = 1

		sorted_result = sorted(
			[(uid, amt) for uid, amt in result.items() if amt > 0],
			key=lambda x: x[1],
			reverse=True
		)

		for user_id, base_amount in sorted_result:
			user = self.env['res.users'].browse(user_id)
			if not user or not user.exists():
				continue

			data = bonus_map.get(user.id, {})
			incentive = 0.0

			if self.commission_type == 'salesperson':
				incentive = data.get('bonus', 0.0)

			final_amount = base_amount + incentive

			lines.append((0, 0, {
				'sequence': seq,
				'user_id': user.id,
				'commission_amount': base_amount,
				'incentive_amount': incentive,
				'final_amount': final_amount,
				'is_quarter': is_quarter,
			}))
			seq += 1

		self.xf_generate_commissionline_report_wiz_ids = lines

	def _compute_quarter_bonus(self):
		bonus_map = {}

		if not self.is_quarter:
			return bonus_map

		invoices = self.env['account.move'].search([
			('move_type', '=', 'out_invoice'),
			('state', '=', 'posted'),
			('payment_date', '>=', self.start_date),
			('payment_date', '<=', self.end_date),
			('payment_state', '=', 'paid'),
			('referrer_id', '!=', False),
		])
		for inv in invoices:
			partner = inv.referrer_id
			users = partner.user_ids.filtered(lambda u: u.active) or partner.user_ids
			if not users:
				continue

			user = users[0]
			amount = float(inv.amount_untaxed or 0.0)

			bonus_map.setdefault(user.id, {
				'total': 0.0,
				'bonus': 0.0,
				'plan_id': user.commission_plan_id.id
			})
			bonus_map[user.id]['total'] += amount

		for user_id, vals in bonus_map.items():
			total = vals['total']
			plan_id = vals.get('plan_id')
			incentive = 0.0

			if not plan_id:
				vals['bonus'] = 0.0
				continue

			rules = self.env['xf.commission.rule.quarter'].search([
				('plan_id', '=', plan_id)
			], order="sales_amount asc")

			for rule in rules:
				threshold = rule.sales_amount or 0.0
				bonus = rule.amount or 0.0

				if total >= threshold:
					incentive = bonus
				else:
					break

			vals['bonus'] = incentive

			_logger.error(
				f"[INCENTIVE] user={user_id} plan={plan_id} total={total} incentive={incentive}"
			)

		return bonus_map

	@api.model
	def open_detail_direct(self, user_name, commission_type, start_date, end_date, is_quarter=False):

		if isinstance(commission_type, str):
			commission_type = commission_type.strip('"\'')

		from datetime import datetime
		try:
			if isinstance(start_date, str):

				try:
					start_date = datetime.strptime(start_date, '%d/%m/%Y').date()
				except:

					start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
			
			if isinstance(end_date, str):
				try:
					end_date = datetime.strptime(end_date, '%d/%m/%Y').date()
				except:
					end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
			
			_logger.error(f"[DETAIL] ✅ Parsed dates: {start_date} to {end_date}")
		except Exception as e:
			_logger.error(f"[DETAIL] ❌ Date parsing error: {e}")
			return {'type': 'ir.actions.act_window_close'}

		user = self.env['res.users'].search([('name', '=', user_name)], limit=1)

		lines = []

		if commission_type == 'salesperson':
			plan = user.partner_id.commission_plan_id if user.partner_id else None

			invoices = self.env['account.move'].search([
				('move_type', '=', 'out_invoice'),
				('state', '=', 'posted'),
				('payment_state', '=', 'paid'),
				('payment_date', '>=', start_date),
				('payment_date', '<=', end_date),
				('referrer_id.user_ids', 'in', user.id),
			], order='payment_date desc')

			lines = []
			seq = 1

			# ================= NORMAL MODE =================
			if not is_quarter:
				total_untaxed = sum(float(inv.amount_untaxed or 0.0) for inv in invoices)

				percentage = 0.0
				if plan:
					for rule in plan.xf_commission_rule_percentage_ids:
						if (
							total_untaxed >= rule.min_amount and
							(rule.max_amount == 0 or total_untaxed <= rule.max_amount)
						):
							percentage = rule.percentage
							break

				tmp = []

				for inv in invoices:
					amount_untaxed = float(inv.amount_untaxed or 0.0)
					commission = amount_untaxed * percentage if percentage else 0.0

					if commission > 0:
						tmp.append({
							'sequence': 0,
							'name': inv.name,
							'date': inv.payment_date,
							'amount': commission,
							'res_model': 'account.move',
							'res_id': inv.id,
						})

				TMP = sorted(tmp, key=lambda x: x['amount'], reverse=True)

				for t in TMP:
					t['sequence'] = seq
					lines.append((0, 0, t))
					seq += 1

			# ================= QUARTER MODE =================
			else:
				tmp = []
				total_untaxed = 0.0
				bonus = 0.0
				# 1. Tampilkan semua invoice, amount = UNTAXED (tanpa %)
				for inv in invoices:
					amount_untaxed = float(inv.amount_untaxed or 0.0)
					total_untaxed += amount_untaxed

					if amount_untaxed > 0:
						tmp.append({
							'sequence': 0,
							'name': inv.name,
							'date': inv.payment_date,
							'amount': amount_untaxed,   # ← langsung untaxed
							'incentive_amount': bonus,
							'is_incentive_line': False,
							'res_model': 'account.move',
							'res_id': inv.id,
						})

				# 2. Hitung incentive dari quarter rule
				bonus = 0.0
				matched_rule = None

				if plan:
					rules = self.env['xf.commission.rule.quarter'].search([
						('plan_id', '=', plan.id)
					], order="sales_amount asc")

					for r in rules:
						if total_untaxed >= (r.sales_amount or 0.0):
							matched_rule = r
							bonus = r.amount or 0.0
						else:
							break

				# 3. Sorting invoice dulu
				tmp.sort(key=lambda x: x['amount'], reverse=True)

				for t in tmp:
					t['sequence'] = seq
					lines.append((0, 0, t))
					seq += 1

				# 4. Tambahin baris incentive di bawah
				if bonus > 0:
					desc = (
						f"Quarter Incentive | Total Sales: {total_untaxed:,.2f} "
						f"| Rule ≥ {matched_rule.sales_amount:,.2f} "
						f"| Bonus"
					)
					lines.append((0, 0, {
						'sequence': seq,
						'name': desc,
						'date': end_date,
						'amount': False,
						'incentive_amount':bonus,
						'is_incentive_line': True,
						'res_model': False,
						'res_id': False,
					}))
					seq += 1

		elif commission_type == 'driver':
			pickings = self.env['stock.picking'].search([
				('state', '=', 'done'),
				('picking_type_code', '=', 'outgoing'),
				('date_done', '>=', start_date),
				('date_done', '<=', end_date),
				('referrer_id.user_ids', 'in', user.id),
			])

			raw_lines = []

			for p in pickings:
				commission = float(p.commission or 0.0)
				if commission <= 0:
					continue

				raw_lines.append({
					'name': p.name,
					'date': p.date_done.date() if p.date_done else False,
					'amount': commission,
					'res_model': 'stock.picking',
					'res_id': p.id,
				})


			raw_lines.sort(key=lambda x: x['amount'], reverse=True)


			seq = 1
			for data in raw_lines:
				lines.append((0, 0, {
					'sequence': seq,
					**data
				}))
				seq += 1

		elif commission_type == 'Installer':
			tasks = self.env['project.task'].search([
				('state', '=', '1_done'),
				('installation_date', '>=', start_date),
				('installation_date', '<=', end_date),
				('commission_plan_id.commission_type', '=', 'installer'),
				('referrer_id.user_ids', 'in', user.id),
			])

			raw_lines = []

			for t in tasks:
				commission = float(t.commission or 0.0)
				if commission <= 0:
					continue

				raw_lines.append({
					'name': t.name,
					'date': t.installation_date,
					'amount': commission,
					'res_model': 'project.task',
					'res_id': t.id,
				})

			raw_lines.sort(key=lambda x: x['amount'], reverse=True)

			seq = 1
			for data in raw_lines:
				lines.append((0, 0, {
					'sequence': seq,
					**data
				}))
				seq += 1

		if is_quarter and commission_type == 'salesperson':
			# Hanya jumlah invoice (exclude incentive line)
			total_commission = sum(
				(x[2].get('amount') or 0.0)
				for x in lines
				if not x[2].get('is_incentive_line')
			)
		else:
			total_commission = sum(
				(x[2].get('amount') or 0.0)
				for x in lines
			)


		wizard = self.env['xf.commission.detail.wizard'].create({
			'user_name': user.name,
			'commission_type': commission_type,
			'start_date': start_date,
			'end_date': end_date,
			'total_commission': total_commission,
			'line_ids': lines,
			'is_quarter': is_quarter,
		})

		return {
			'type': 'ir.actions.act_window',
			'name': f'Commission Detail - {user.name}',
			'res_model': 'xf.commission.detail.wizard',
			'res_id': wizard.id,
			'view_mode': 'form',
			'target': 'new',
		}


class XfGenerateCommissionLineReportWizard(models.TransientModel):
	_name = "xf.generate.commission.line.report.wizard"
	_description = 'Xingfloor Generate Commission line Report Wizard'

	xf_generate_commission_wiz_id = fields.Many2one('xf.generate.commission.report.wizard')
	user_id = fields.Many2one('res.users', string="User", required=True)
	commission_amount = fields.Monetary("Commission Amount")
	currency_id = fields.Many2one('res.currency', related='xf_generate_commission_wiz_id.currency_id', store=True, readonly=True)
	incentive_amount = fields.Monetary()
	final_amount = fields.Monetary(compute="_compute_final", store=False)
	is_quarter = fields.Boolean(store=True)
	sequence = fields.Integer(string="No", default=0)
	parent_wizard_id = fields.Integer(compute="_compute_parent_wizard_id", store=False)

	@api.depends('xf_generate_commission_wiz_id')
	def _compute_parent_wizard_id(self):
		for rec in self:
			rec.parent_wizard_id = rec.xf_generate_commission_wiz_id.id if rec.xf_generate_commission_wiz_id else 0

	line_button = fields.Char(default=" ")

class XfCommissionDetailWizard(models.TransientModel):
	"""Wizard untuk menampilkan detail commission breakdown per user"""
	_name = "xf.commission.detail.wizard"
	_description = "Commission Detail Breakdown"

	name = fields.Char(compute="_compute_name", store=False)
	user_name = fields.Char("User", readonly=True)
	commission_type = fields.Selection([
		("salesperson", "Salesperson"),
		("driver", "Driver"),
		("Installer", "Installer"),
	], string="Type", readonly=True)
	start_date = fields.Date("Start Date", readonly=True)
	end_date = fields.Date("End Date", readonly=True)
	total_commission = fields.Monetary("Total Commission", readonly=True)
	currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
	line_ids = fields.One2many('xf.commission.detail.line.wizard', 'wizard_id', string="Details")
	is_quarter = fields.Boolean("Is Quarter", readonly=True)
	
	@api.depends('user_name', 'start_date', 'end_date')
	def _compute_name(self):
		for rec in self:
			if rec.start_date and rec.end_date:
				start = rec.start_date.strftime('%d/%m/%Y')
				end = rec.end_date.strftime('%d/%m/%Y')
				rec.name = f"Commission Detail - {rec.user_name} ({start} - {end})"
			else:
				rec.name = f"Commission Detail - {rec.user_name}"

class XfCommissionDetailLineWizard(models.TransientModel):
	"""Line items untuk detail commission (invoices, pickings, tasks)"""
	_name = "xf.commission.detail.line.wizard"
	_description = "Commission Detail Line"

	wizard_id = fields.Many2one("xf.commission.detail.wizard", ondelete='cascade', required=True)
	sequence = fields.Integer("No")
	name = fields.Char("Reference", required=True)
	date = fields.Date("Date")
	amount = fields.Monetary("Commission")
	currency_id = fields.Many2one("res.currency", related='wizard_id.currency_id')
	

	res_model = fields.Char("Source Model")
	res_id = fields.Integer("Source ID")
	incentive_amount = fields.Monetary("Incentive Amount")
	is_incentive_line = fields.Boolean(default=False, store=True)
	def action_open_record(self):
		"""Open source document (invoice, picking, atau task)"""
		self.ensure_one()
		
		if not self.res_model or not self.res_id:
			return {'type': 'ir.actions.act_window_close'}
		
		return {
			'type': 'ir.actions.act_window',
			'res_model': self.res_model,
			'res_id': self.res_id,
			'view_mode': 'form',
			'target': 'current',
		}
	
