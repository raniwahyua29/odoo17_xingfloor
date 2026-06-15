from odoo import _, fields, models, api
from odoo.tools.mail import is_html_empty

class ResCompany(models.Model):
	_inherit = 'res.company'

	xf_pre_confirm_user_type_ids = fields.Many2many(
		'xf.user.type', 
		'user_pre_confirm_user_rel',
		'company_id',
		'xf_user_type_id',
		string="Allowed User Before Confirmation",
		default=lambda self: self._get_default_pre_confirm_user_type(),
	)

	xf_post_confirm_user_type_ids = fields.Many2many(
		'xf.user.type', 
		'user_post_confirm_user_rel', 
		'company_id', 
		'xf_user_type_id', 
		string="Allowed Users After Confirmation",
		default=lambda self: self._get_default_post_confirm_user_type(),
	)
	xf_supply_tye_ids = fields.One2many('xf.supply.type.configuration', 'company_id', string="Supply & Install Configuration")
	is_contractor = fields.Boolean('Is Contractor')
	xf_report_header_logo = fields.Binary('Report Header Logo')
	xf_report_header = fields.Binary('Report Header')
	fax = fields.Char('Fax')
	xf_report_xlsx_header = fields.Char('Report Xlsx Header')
	xf_soa_report_xlsx_details = fields.Char('SOA Report Header Details')
	xf_soa_range_due_date = fields.Integer('SOA Range Due Date')
	xf_aging_report_xlsx_details = fields.Char('Aging Report Header Details')
	xf_aging_range_due_date = fields.Integer('Aging Range 1')
	xf_aging_range_due_date_2 = fields.Integer('Aging Range 2')
	xf_soa_note = fields.Text('SOA Note')
	sequence_ids = fields.Many2many('ir.sequence')
	invoice_main_terms_html = fields.Html(
		string="Main Terms & Conditions (HTML)",
		translate=True,
		help="Main Terms & Conditions in HTML format for invoices/quotations."
	)

	acc_number = fields.Char('Account Number', required=True)
	bank_id = fields.Many2one('res.bank', string='Bank')
	acc_holder_name = fields.Char(
		string='Account Holder Name',
		help="Account holder name, in case it is different than the name of the Account Holder",
		compute='_compute_account_holder_name',
		readonly=False,
		store=True
	)
	partner_id = fields.Many2one(
		'res.partner',
		'Account Holder',
		ondelete='cascade',
		index=True,
		domain=['|', ('is_company', '=', True), ('parent_id', '=', False)],
		required=True
	)
	currency_id = fields.Many2one('res.currency', string='Currency')
	paynow_qr = fields.Binary("PayNow QR Code", attachment=True)
	uen = fields.Char('UEN', required=True)
	bank_email = fields.Char('Bank Email', help="Email address for the bank to send the bank statement")

	xf_topup_journal_id = fields.Many2one('account.journal', 'Add On Order Journal')
	xf_touchup_journal_id = fields.Many2one('account.journal', 'Touch Up Order Journal')
	xf_repair_journal_id = fields.Many2one('account.journal', 'Repair Order Journal')
	xf_sponsor_journal_id = fields.Many2one('account.journal', 'Sponsor Order Journal')
	xf_exchange_journal_id = fields.Many2one('account.journal', 'Exchange Order Journal')

	xf_account_payable_id = fields.Many2one('account.account', 'Account Payable')
	xf_account_receivable_id = fields.Many2one('account.account', 'Account Receivable')

	xf_rebate_account_id = fields.Many2one('account.account', 'Rebate Account')
	xf_rebate_account_outdoor_id = fields.Many2one('account.account', 'Rebate Account Outdoor')
	xf_sponsor_order_discount_account_label = fields.Char('Discount Label')
	xf_sponsor_order_discount_account_id = fields.Many2one('account.account', 'Discount Account')

	xf_labour_fee_account_id = fields.Many2one('account.account', 'Labour Fee Account')
	xf_trip_fee_account_id = fields.Many2one('account.account', 'Trip Fee Account')
	xf_trip_fee = fields.Float('Trip Fee')
	xf_touchup_trip_fee = fields.Float('Touch Up Trip Fee')
	xf_trip_fee_cogs_account_id = fields.Many2one('account.account', 'Trip Fee COGS Account')
	xf_labour_fee_cogs_account_id = fields.Many2one('account.account', 'Labour Fee COGS Account')
	xf_default_journal_entry_id = fields.Many2one('account.journal', 'Xingfloor Default Journal')
	xf_activate_labour_fee_by_uom = fields.Boolean('Activate Labour Fee by UoM')
	xf_rounding_product_id = fields.Many2one('product.product', 'Rounding Product')
	xf_source_account_id = fields.Many2one('account.account', 'Source Account')
	xf_xtf_payable_acc_id = fields.Many2one('account.account', 'Destination Account')
	xf_xtf_partner_id = fields.Many2one('res.partner', 'XTF Vendor')
	xf_payable_journal_id = fields.Many2one('account.journal', 'Journal')
	xf_receivable_journal_id = fields.Many2one('account.journal', 'Journal')
	xf_inv_source_account_id = fields.Many2one('account.account', 'Source Location')
	xf_xtf_receivable_acc_id = fields.Many2one('account.account', 'Destination Account')
	xf_url_data = fields.Char('URL')
	xf_database_name = fields.Char('Database')
	xf_username_key = fields.Char('Username')
	xf_password_key = fields.Char('Password')
	special_lock_date = fields.Date('Special Lock Date')
	xf_report_footer_name = fields.Char('Report Footer Company Name')
	xf_payment_journal_id = fields.Many2one('account.journal', 'Payment Journal')
	driver_role_id = fields.Many2one('planning.role', 'Driver Role')
	installer_role_id = fields.Many2one('planning.role', 'Installer Role')
	book_role_id = fields.Many2one('planning.role', 'Book Role')
	driver_installer_menu_ids = fields.Many2many('ir.ui.menu', string="Driver/Installers Menus")
	planning_hours = fields.Float('Time Range (Hours)')
	planning_hours_to = fields.Float('Time Range To (Hours)')

	@api.depends('terms_type')
	def _compute_invoice_main_terms_html(self):
		for company in self.filtered(lambda c: is_html_empty(c.invoice_main_terms_html) and c.terms_type == 'html'):
			html = self.env['ir.qweb']._render(
				'account.account_default_terms_and_conditions',
				{'company_name': company.name, 'company_country': company.country_id.name},
				raise_if_not_found=False
			)
			if html:
				company.invoice_main_terms_html = html

	@api.depends('partner_id')
	def _compute_account_holder_name(self):
		for bank in self:
			bank.acc_holder_name = bank.partner_id.name

	def _get_default_pre_confirm_user_type(self):
		user_type_ids = self.env['xf.user.type'].sudo().search([('type', 'in', ['admin'])]).ids
		return [(6, 0, user_type_ids)]

	def _get_default_post_confirm_user_type(self):
		user_type_ids = self.env['xf.user.type'].sudo().search([('type', 'in', ['admin'])]).ids
		return [(6, 0, user_type_ids)]


