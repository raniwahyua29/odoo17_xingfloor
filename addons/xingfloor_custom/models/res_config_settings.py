from odoo import api, fields, models, tools, _
import jwt
import random
import string
import uuid
import psutil

class ResConfigSettings(models.TransientModel):
	_inherit = 'res.config.settings'                                   

	xf_vital_signature_token = fields.Char(string='Signature Token', config_parameter='xingfloor_custom.xf_vital_signature_token')
	xf_vital_signature_refresh_token = fields.Char(string='Signature Refresh Token', config_parameter='xingfloor_custom.xf_vital_signature_refresh_token')
	xf_vital_signature_file_upload = fields.Char(string='Signature File Upload', config_parameter='xingfloor_custom.xf_vital_signature_file_upload')
	xf_sales_team_a_id = fields.Many2one('crm.team', 'Sales Team A')
	# xf_sales_team_b_id = fields.Many2one('crm.team', 'Sales Team B')
	xf_installation_product_tmpl_id = fields.Many2one('product.template', 'Installation Product')
	xf_supply_product_tmpl_id = fields.Many2one('product.template', 'Supply Product')
	xf_delivery_fee_product_id = fields.Many2one('product.product', 'Default Product')
	xf_delivery_fee = fields.Float('Max Delivery Fee')
	xf_delivery_amount = fields.Float('Default Delivery Amount')
	xf_use_installationdate_validation = fields.Boolean('Activate Installation Date Validation')
	xf_touchup_product_id = fields.Many2one('product.product', 'Product Touch Up')
	xf_touchup_amount = fields.Float('Installation Default Amount')
	xf_touchup_minimum_amount = fields.Float('Installation Minimum Amount')
	xf_repair_product_id = fields.Many2one('product.product', 'Product Repair')
	xf_repair_amount = fields.Float('Installation Repair Default Amount')
	xf_repair_minimum_amount = fields.Float('Installation Repair Minimum Amount')
	xf_rejected_work_permit_product_id = fields.Many2one('product.product', 'Rejected Work Permit Product')
	xf_rejected_work_permit_amount = fields.Float('Rejected Work Permit Amount')
	xf_rubbish_task_product_id = fields.Many2one('product.product', 'Rubbis Task Product')
	xf_rubbish_task_amount = fields.Float('Rubbish Task Amount')
	xf_activate_portal_user = fields.Boolean('Activate Portal User Custom')

	xf_account_payable_id = fields.Many2one('account.account', 'Account Payable')
	xf_account_receivable_id = fields.Many2one('account.account', 'Account Receivable')

	xf_person_payment_term_id = fields.Many2one('account.payment.term', 'Individual Payment Term')
	xf_company_payment_term_id = fields.Many2one('account.payment.term', 'Company Payment Term')
	xf_default_immediate_payment_term_id = fields.Many2one('account.payment.term', string='Default Immediate Payment', domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
	xf_person_credit_limit = fields.Integer('Individual Credit Limit', default=False)
	xf_company_credit_limit = fields.Integer('Company Credit Limit', default=False)
	xf_max_daily_deliveries = fields.Integer('Maximum Delivery Per Day', default=False)
	xf_max_daily_installations = fields.Integer('Maximum Installation Per Day', default=False)
	xf_max_site_survey = fields.Integer('Maximum Site Survey Per Day', default=False)

	xf_get_default_surveyor_user_id = fields.Many2one('res.users', string="Default Surveyor", help="Select Default Surveyor")
	xf_get_default_driver_user_id = fields.Many2one('res.users', string='Default Driver', help="Select Default Driver.")
	xf_get_default_helper_user_ids = fields.Many2one('res.users', string='Default Helper', help="Select Default Helper.")
	xf_get_default_installer_user_id = fields.Many2one('res.users', string='Default Installer', help="Select Default Installer.")

	xf_default_followup_email_template_id = fields.Many2one('mail.template', 'Use template')
	xf_rebate_account_id = fields.Many2one('account.account', 'Rebate Account')
	xf_sponsor_order_discount_account_label = fields.Char('Label Discount Sponsor Order')
	xf_sponsor_order_discount_account_id = fields.Many2one('account.account', 'Sponsor Order Discont Account')

	xf_touch_up_range = fields.Integer('Touch Up Range')

	xf_topup_journal_id = fields.Many2one('account.journal', 'Add On Order Journal')
	xf_touchup_journal_id = fields.Many2one('account.journal', 'Touch Up Order Journal')
	xf_repair_journal_id = fields.Many2one('account.journal', 'Repair Order Journal')
	xf_sponsor_journal_id = fields.Many2one('account.journal', 'Sponsor Order Journal')
	xf_exchange_journal_id = fields.Many2one('account.journal', 'Exchange Order Journal')
	xf_is_mandatory_floor_plan = fields.Boolean('Is Mandatory Floor Plan', default=False, config_parameter='xingfloor_custom.xf_is_mandatory_floor_plan')
	xf_material_usage_validation = fields.Boolean('Material Usage Validation', default=False, config_parameter='xingfloor_custom.xf_material_usage_validation')
	xf_sales_penalty_validation = fields.Boolean('Sales Penalty Validation', default=False, config_parameter='xingfloor_custom.xf_sales_penalty_validation')
 
	xf_remark_format_for_prepare = fields.Text('Format Instructin for Prepare')
	xf_activate_verification_contact = fields.Boolean('Activate Verification Contact')

	xf_labour_fee_account_id = fields.Many2one('account.account', 'Labour Fee Account')
	xf_trip_fee_account_id = fields.Many2one('account.account', 'Trip Fee Account')
	xf_trip_fee = fields.Float('Trip Fee')
	xf_touchup_trip_fee = fields.Float('Touch Up Trip Fee')
	xf_trip_fee_cogs_account_id = fields.Many2one('account.account', 'Trip Fee COGS Account')
	xf_labour_fee_cogs_account_id = fields.Many2one('account.account', 'Labour Fee COGS Account')
	xf_default_journal_entry_id = fields.Many2one('account.journal', 'Xingfloor Default Journal')
	xf_sales_auto_price_unit = fields.Boolean('Sales Auto Price Unit', default=False, config_parameter='xingfloor_custom.xf_sales_auto_price_unit')
	xf_activate_labour_fee_by_uom = fields.Boolean('Activate Labour Fee by UoM')
	xf_file_upload_memory_percentage = fields.Integer('File Upload Memory Limit', help="Set the file upload memory limit in percentage. Default is 20% of the total memory limit. This is used to calculate the maximum file size that can be uploaded.", config_parameter='xingfloor_custom.xf_file_upload_memory_percentage')
	xf_file_upload_memory_mb = fields.Integer('File Upload Memory Limit (MB)', store=True, compute='_compute_file_upload_memory_mb', help="This is the maximum file size that can be uploaded. This is calculated based on the total memory limit and the percentage set in the file upload memory limit field.", config_parameter='xingfloor_custom.xf_file_upload_memory_mb')

	xf_activate_stock_forecast_validation = fields.Boolean('Configuration to Activate Stock Forecast Validation', default=False, config_parameter='xingfloor_custom.xf_activate_stock_forecast_validation')
	xf_activate_credit_limit_validation = fields.Boolean('Configuration to Activate Credit Limit Validation', default=False, config_parameter='xingfloor_custom.xf_activate_credit_limit_validation')
	xf_activate_less_pricelist_validation = fields.Boolean('Configuration to Activate Less Pricelist Validation', default=False, config_parameter='xingfloor_custom.xf_activate_less_pricelist_validation')
	
	xf_sales_namecard_security = fields.Boolean(string='Sales Only Allowed to See Their Namecard Company', default=False, config_parameter='xingfloor_custom.xf_sales_namecard_security')
	xf_installer_admin = fields.Many2one('res.users', string='Installer Admin', default=False, config_parameter='xingfloor_custom.xf_installer_admin')
	xf_contractor_internal_and_external = fields.Many2one('xf.contractor', string='Contractor Internal and External', default=False, config_parameter='xingfloor_custom.xf_contractor_internal_and_external')
	xf_default_site_survey_customer_id = fields.Many2one(
        'res.partner',
        string="Default Site Survey Customer",
        config_parameter='xingfloor_custom.default_site_survey_customer_id' 
    )
	xf_soft_reservation_cutoff_date = fields.Date('Soft Reservation Cut-off Date')

	@api.onchange('xf_file_upload_memory_percentage')
	def _compute_file_upload_memory_mb(self):
		# Get the total memory limit in bytes
		total_memory_limit = psutil.virtual_memory().total
		# Convert the total memory limit to MB
		total_memory_limit_mb = total_memory_limit / (1024 * 1024)
		# Get the file upload memory limit in percentage
		file_upload_memory_percentage = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_file_upload_memory_percentage')
		
		if file_upload_memory_percentage:
			file_upload_memory_percentage = int(file_upload_memory_percentage)
			# Calculate the maximum file size that can be uploaded in MB
			max_file_size_mb = (file_upload_memory_percentage / 100) * total_memory_limit_mb
			self.xf_file_upload_memory_mb = max_file_size_mb
		else:
			self.xf_file_upload_memory_mb = 0

	xf_base_price_supply_install_repair = fields.Float('Base Price')

	def generate_signature_access_token(self):
		# Create Random String
		randomString = ''.join(random.choices(string.ascii_uppercase + string.digits, k=32))
		# Encode Signature Token
		encoded = jwt.encode({
			"company": "xingfloor",
			"system": "odoo",
			"by": "SGEEDE",
			"type": "access_token",
		}, randomString, algorithm="HS256")

		return encoded
	
	def generate_signature_refresh_token(self):
		# Create Random String
		randomString = ''.join(random.choices(string.ascii_uppercase + string.digits, k=32))
		# Encode Signature Token
		encoded = jwt.encode({
			"company": "xingfloor",
			"system": "odoo",
			"by": "SGEEDE",
			"type": "refresh_token",
		}, randomString, algorithm="HS256")

		return encoded
	
	def get_signature_file_upload(self):
		# Create Random String
		randomString = ''.join(random.choices(string.ascii_uppercase + string.digits, k=32))
		# Encode Signature Token
		encoded = jwt.encode({
			"company": "xingfloor",
			"system": "odoo",
			"by": "SGEEDE",
			"type": "file_upload",
		}, randomString, algorithm="HS256")

		return encoded

	def set_signature_token(self):
		"""
		! CAUTION : 
		! - This will delete all access token and refresh token
		! - This token is very sensitive, please keep it safe and do not share it with anyone.
		"""
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_vital_signature_file_upload', self.get_signature_file_upload())
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_vital_signature_token', self.generate_signature_access_token())
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_vital_signature_refresh_token', self.generate_signature_refresh_token())
		self.env.cr.execute("""
			DELETE FROM xf_access_token;
			DELETE FROM xf_refresh_token;
			DELETE FROM xf_fcm_token;	  
		""")

	# can use below to get and set values

	def set_values(self):
		res = super(ResConfigSettings, self).set_values()

		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sales_team_a_id', int(self.xf_sales_team_a_id))
		# self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sales_team_b_id', int(self.xf_sales_team_b_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_installation_product_tmpl_id', int(self.xf_installation_product_tmpl_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_supply_product_tmpl_id', int(self.xf_supply_product_tmpl_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_delivery_fee_product_id', int(self.xf_delivery_fee_product_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_delivery_fee', float(self.xf_delivery_fee))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_use_installationdate_validation', self.xf_use_installationdate_validation)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_delivery_amount', self.xf_delivery_amount)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touchup_amount', float(self.xf_touchup_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touchup_minimum_amount', float(self.xf_touchup_minimum_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touchup_product_id', int(self.xf_touchup_product_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_repair_amount', float(self.xf_repair_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_repair_minimum_amount', float(self.xf_repair_minimum_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_repair_product_id', int(self.xf_repair_product_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_portal_user', self.xf_activate_portal_user)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_account_payable_id', int(self.xf_account_payable_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_account_receivable_id', int(self.xf_account_receivable_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_get_default_surveyor_user_id', int(self.xf_get_default_surveyor_user_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_get_default_driver_user_id', int(self.xf_get_default_driver_user_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_get_default_helper_user_ids', int(self.xf_get_default_helper_user_ids))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_get_default_installer_user_id', int(self.xf_get_default_installer_user_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_rebate_account_id', int(self.xf_rebate_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sponsor_order_discount_account_label', self.xf_sponsor_order_discount_account_label)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sponsor_order_discount_account_id', int(self.xf_sponsor_order_discount_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_default_followup_email_template_id', int(self.xf_default_followup_email_template_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_person_payment_term_id', int(self.xf_person_payment_term_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_company_payment_term_id', int(self.xf_company_payment_term_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_default_immediate_payment_term_id', int(self.xf_default_immediate_payment_term_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_person_credit_limit', int(self.xf_person_credit_limit))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_company_credit_limit', int(self.xf_company_credit_limit))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_max_daily_deliveries', int(self.xf_max_daily_deliveries))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_max_daily_installations', int(self.xf_max_daily_installations))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_max_site_survey', int(self.xf_max_site_survey))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touch_up_range', int(self.xf_touch_up_range))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_topup_journal_id', int(self.xf_topup_journal_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touchup_journal_id', int(self.xf_touchup_journal_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_repair_journal_id', int(self.xf_repair_journal_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sponsor_journal_id', int(self.xf_sponsor_journal_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_exchange_journal_id', int(self.xf_exchange_journal_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_rejected_work_permit_product_id', int(self.xf_rejected_work_permit_product_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_rejected_work_permit_amount', int(self.xf_rejected_work_permit_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_rubbish_task_product_id', int(self.xf_rubbish_task_product_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_rubbish_task_amount', int(self.xf_rubbish_task_amount))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_remark_format_for_prepare', self.xf_remark_format_for_prepare)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_verification_contact', self.xf_activate_verification_contact)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_labour_fee_account_id', int(self.xf_labour_fee_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_trip_fee_account_id', int(self.xf_trip_fee_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_default_journal_entry_id', int(self.xf_default_journal_entry_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_trip_fee', float(self.xf_trip_fee))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_touchup_trip_fee', float(self.xf_touchup_trip_fee))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_trip_fee_cogs_account_id', int(self.xf_trip_fee_cogs_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_labour_fee_cogs_account_id', int(self.xf_labour_fee_cogs_account_id))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_labour_fee_by_uom', self.xf_activate_labour_fee_by_uom)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_file_upload_memory_percentage', int(self.xf_file_upload_memory_percentage))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_base_price_supply_install_repair', float(self.xf_base_price_supply_install_repair))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_stock_forecast_validation', self.xf_activate_stock_forecast_validation)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_credit_limit_validation', self.xf_activate_credit_limit_validation)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_activate_less_pricelist_validation', self.xf_activate_less_pricelist_validation)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_sales_namecard_security', self.xf_sales_namecard_security)
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_installer_admin', int(self.xf_installer_admin))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_contractor_internal_and_external', int(self.xf_contractor_internal_and_external))
		self.env['ir.config_parameter'].sudo().set_param('xingfloor_custom.xf_soft_reservation_cutoff_date', str(self.xf_soft_reservation_cutoff_date) if self.xf_soft_reservation_cutoff_date else '')
		return res

	def get_values(self):
		res = super(ResConfigSettings, self).get_values()

		xf_sales_team_a_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sales_team_a_id')
		# xf_sales_team_b_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sales_team_b_id')
		xf_installation_product_tmpl_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installation_product_tmpl_id')
		xf_supply_product_tmpl_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_supply_product_tmpl_id')
		xf_delivery_fee_product_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee_product_id')
		xf_delivery_fee = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_fee')
		xf_use_installationdate_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_use_installationdate_validation')
		xf_delivery_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_delivery_amount')
		xf_touchup_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_amount')
		xf_touchup_minimum_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_minimum_amount')
		xf_touchup_product_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_product_id')
		xf_repair_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_amount')
		xf_repair_minimum_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_minimum_amount')
		xf_repair_product_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_product_id')
		xf_activate_portal_user = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_portal_user')
		xf_account_payable_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_account_payable_id')
		xf_account_receivable_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_account_receivable_id')
		xf_get_default_surveyor_user_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id')
		xf_get_default_driver_user_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_driver_user_id')
		xf_get_default_helper_user_ids = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_helper_user_ids')
		xf_get_default_installer_user_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_installer_user_id')
		xf_rebate_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rebate_account_id')
		xf_sponsor_order_discount_account_label = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_order_discount_account_label')
		xf_sponsor_order_discount_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_order_discount_account_id')
		xf_default_followup_email_template_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_followup_email_template_id')
		xf_person_payment_term_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_person_payment_term_id')
		xf_company_payment_term_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_company_payment_term_id')
		xf_default_immediate_payment_term_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_immediate_payment_term_id')
		xf_person_credit_limit = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_person_credit_limit')
		xf_company_credit_limit = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_company_credit_limit')
		xf_max_daily_deliveries = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries')
		xf_max_daily_installations = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations')
		xf_max_site_survey = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_site_survey')
		xf_touch_up_range = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touch_up_range')
		xf_topup_journal_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_topup_journal_id')
		xf_touchup_journal_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_journal_id')
		xf_repair_journal_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_repair_journal_id')
		xf_sponsor_journal_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sponsor_journal_id')
		xf_exchange_journal_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_exchange_journal_id')
		xf_rejected_work_permit_product_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rejected_work_permit_product_id')
		xf_rejected_work_permit_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rejected_work_permit_amount')
		xf_rubbish_task_product_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rubbish_task_product_id')
		xf_rubbish_task_amount = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rubbish_task_amount')
		xf_remark_format_for_prepare = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_remark_format_for_prepare')
		xf_activate_verification_contact = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_verification_contact')
		xf_labour_fee_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_labour_fee_account_id')
		xf_trip_fee_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee_account_id')
		xf_default_journal_entry_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_journal_entry_id')
		xf_trip_fee = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee')
		xf_touchup_trip_fee = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_trip_fee')
		xf_trip_fee_cogs_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_trip_fee_cogs_account_id')
		xf_labour_fee_cogs_account_id = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_labour_fee_cogs_account_id')
		xf_activate_labour_fee_by_uom = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_labour_fee_by_uom')
		xf_file_upload_memory_percentage = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_file_upload_memory_percentage')
		xf_base_price_supply_install_repair = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_base_price_supply_install_repair')
		xf_activate_stock_forecast_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_stock_forecast_validation')
		xf_activate_credit_limit_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_credit_limit_validation')
		xf_activate_less_pricelist_validation = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_less_pricelist_validation')
		xf_sales_namecard_security = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_sales_namecard_security')
		xf_installer_admin = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installer_admin')
		xf_contractor_internal_and_external = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_contractor_internal_and_external')
		xf_soft_reservation_cutoff_date = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_soft_reservation_cutoff_date')

		if int(xf_sales_team_a_id):
			res.update(
				xf_sales_team_a_id=int(xf_sales_team_a_id))

		# if int(xf_sales_team_b_id):
		# 	res.update(
		# 		xf_sales_team_b_id=int(xf_sales_team_b_id))

		if int(xf_installation_product_tmpl_id):
			res.update(
				xf_installation_product_tmpl_id=int(xf_installation_product_tmpl_id))

		if int(xf_supply_product_tmpl_id):
			res.update(
				xf_supply_product_tmpl_id=int(xf_supply_product_tmpl_id))

		if int(xf_delivery_fee_product_id):
			res.update(
				xf_delivery_fee_product_id=int(xf_delivery_fee_product_id))

		if float(xf_delivery_fee):
			res.update(
				xf_delivery_fee=float(xf_delivery_fee))

		if xf_use_installationdate_validation:
			res.update(xf_use_installationdate_validation=xf_use_installationdate_validation)

		if float(xf_delivery_amount):
			res.update(
				xf_delivery_amount=float(xf_delivery_amount))

		if float(xf_touchup_amount):
			res.update(
				xf_touchup_amount=float(xf_touchup_amount))
		
		if float(xf_touchup_minimum_amount):
			res.update(
				xf_touchup_minimum_amount=float(xf_touchup_minimum_amount))

		if int(xf_touchup_product_id):
			res.update(
				xf_touchup_product_id=int(xf_touchup_product_id))
			
		if float(xf_repair_amount):
			res.update(
				xf_repair_amount=float(xf_repair_amount))
			
		if float(xf_repair_minimum_amount):
			res.update(
				xf_repair_minimum_amount=float(xf_repair_minimum_amount))

		if int(xf_repair_product_id):
			res.update(
				xf_repair_product_id=int(xf_repair_product_id))

		if xf_activate_portal_user:
			res.update(xf_activate_portal_user=xf_activate_portal_user)

		if int(xf_account_payable_id):
			res.update(
				xf_account_payable_id=int(xf_account_payable_id))
			
		if int(xf_account_receivable_id):
			res.update(
				xf_account_receivable_id=int(xf_account_receivable_id))

		if int(xf_get_default_surveyor_user_id):
			res.update(
				xf_get_default_surveyor_user_id=int(xf_get_default_surveyor_user_id))	

		if int(xf_get_default_driver_user_id):
			res.update(
				xf_get_default_driver_user_id=int(xf_get_default_driver_user_id))
			
		if int(xf_get_default_helper_user_ids):
			res.update(
				xf_get_default_helper_user_ids=int(xf_get_default_helper_user_ids))
		
		if int(xf_get_default_installer_user_id):
			res.update(
				xf_get_default_installer_user_id=int(xf_get_default_installer_user_id))

		if int(xf_rebate_account_id):
			res.update(
				xf_rebate_account_id=int(xf_rebate_account_id))
   
		if int(xf_sponsor_order_discount_account_id):
			res.update(
				xf_sponsor_order_discount_account_id=int(xf_sponsor_order_discount_account_id))

		if int(xf_default_followup_email_template_id):
			res.update(
				xf_default_followup_email_template_id=int(xf_default_followup_email_template_id))
			
		if int(xf_person_payment_term_id):
			res.update(
				xf_person_payment_term_id=int(xf_person_payment_term_id))
			
		if int(xf_company_payment_term_id):
			res.update(
				xf_company_payment_term_id=int(xf_company_payment_term_id))
			
		if int(xf_default_immediate_payment_term_id):
			res.update(
				xf_default_immediate_payment_term_id=int(xf_default_immediate_payment_term_id))
			
		if int(xf_person_credit_limit):
			res.update(
				xf_person_credit_limit=int(xf_person_credit_limit))
			
		if int(xf_company_credit_limit):
			res.update(
				xf_company_credit_limit=int(xf_company_credit_limit))
			
		if int(xf_max_daily_deliveries):
			res.update(
				xf_max_daily_deliveries=int(xf_max_daily_deliveries))
			
		if int(xf_max_daily_installations):
			res.update(
				xf_max_daily_installations=int(xf_max_daily_installations))

		if int(xf_max_site_survey):
			res.update(
				xf_max_site_survey=int(xf_max_site_survey))

		if int(xf_touch_up_range):
			res.update(
				xf_touch_up_range=int(xf_touch_up_range))

		if int(xf_topup_journal_id):
			res.update(
				xf_topup_journal_id=int(xf_topup_journal_id))

		if int(xf_touchup_journal_id):
			res.update(
				xf_touchup_journal_id=int(xf_touchup_journal_id))

		if int(xf_repair_journal_id):
			res.update(
				xf_repair_journal_id=int(xf_repair_journal_id))

		if int(xf_sponsor_journal_id):
			res.update(
				xf_sponsor_journal_id=int(xf_sponsor_journal_id))

		if int(xf_exchange_journal_id):
			res.update(
				xf_exchange_journal_id=int(xf_exchange_journal_id))
			
		if int(xf_rejected_work_permit_product_id):
			res.update(
				xf_rejected_work_permit_product_id=int(xf_rejected_work_permit_product_id))
		
		if int(xf_rejected_work_permit_amount):
			res.update(
				xf_rejected_work_permit_amount=int(xf_rejected_work_permit_amount))
   
		if int(xf_rubbish_task_product_id):
			res.update(
				xf_rubbish_task_product_id=int(xf_rubbish_task_product_id)
			)
   
		if int(xf_rubbish_task_amount):
			res.update(
				xf_rubbish_task_amount=int(xf_rubbish_task_amount)
			)
   
		if xf_sponsor_order_discount_account_label:
			res.update(
				xf_sponsor_order_discount_account_label=xf_sponsor_order_discount_account_label
			)
   
		if xf_remark_format_for_prepare:
			res.update(
				xf_remark_format_for_prepare=xf_remark_format_for_prepare
			)

		if xf_activate_verification_contact:
			res.update(xf_activate_verification_contact=xf_activate_verification_contact)

		if int(xf_labour_fee_account_id):
			res.update(
				xf_labour_fee_account_id=int(xf_labour_fee_account_id)
			)

		if int(xf_trip_fee_account_id):
			res.update(
				xf_trip_fee_account_id=int(xf_trip_fee_account_id)
			)

		if int(xf_default_journal_entry_id):
			res.update(
				xf_default_journal_entry_id=int(xf_default_journal_entry_id)
			)
		
		if int(xf_trip_fee_cogs_account_id):
			res.update(
				xf_trip_fee_cogs_account_id=int(xf_trip_fee_cogs_account_id)
			)

		if int(xf_labour_fee_cogs_account_id):
			res.update(
				xf_labour_fee_cogs_account_id=int(xf_labour_fee_cogs_account_id)
			)

		if float(xf_trip_fee):
			res.update(
				xf_trip_fee=float(xf_trip_fee)
			)
		
		if float(xf_touchup_trip_fee):
			res.update(
				xf_touchup_trip_fee=float(xf_touchup_trip_fee)
			)

		if xf_activate_labour_fee_by_uom:
			res.update(
				xf_activate_labour_fee_by_uom=xf_activate_labour_fee_by_uom
			)

		if int(xf_file_upload_memory_percentage):
			res.update(
				xf_file_upload_memory_percentage=int(xf_file_upload_memory_percentage)
			)
   

   
		if xf_sales_namecard_security:
			res.update(
				xf_sales_namecard_security=xf_sales_namecard_security
			)
				
		if float(xf_base_price_supply_install_repair):
			res.update(
				xf_base_price_supply_install_repair=float(xf_base_price_supply_install_repair)
			)

		if xf_activate_stock_forecast_validation:
			res.update(
				xf_activate_stock_forecast_validation=xf_activate_stock_forecast_validation
			)

		if xf_activate_credit_limit_validation:
			res.update(
				xf_activate_credit_limit_validation=xf_activate_credit_limit_validation
			)

		if xf_activate_less_pricelist_validation:
			res.update(
				xf_activate_less_pricelist_validation=xf_activate_less_pricelist_validation
			)

		if int(xf_installer_admin):
			res.update(
				xf_installer_admin=int(xf_installer_admin)
			)

		if int(xf_contractor_internal_and_external):
			res.update(
				xf_contractor_internal_and_external=int(xf_contractor_internal_and_external)
			)

		if xf_soft_reservation_cutoff_date:
			res.update(
				xf_soft_reservation_cutoff_date=fields.Date.from_string(xf_soft_reservation_cutoff_date)
			)
		return res