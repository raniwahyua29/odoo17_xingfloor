from odoo import fields, models, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression
import ast

class MailComposer(models.TransientModel):
	_inherit = 'mail.compose.message'

	# New field to link to mail.compose.line.wizard
	line_wizard_ids = fields.One2many(
		'mail.compose.line.wizard', 'composer_id', string=""
	)

	active_model = fields.Char('model')
	reply_to_mode = fields.Selection([
		('update', 'Store email and replies in the chatter of each record'),
		('new', 'Collect replies on a specific email address')],
		string='Replies', compute='_compute_reply_to_mode', inverse='_inverse_reply_to_mode',
		help="Original Discussion: Answers go in the original document discussion thread. \n Another Email Address: Answers go to the email address mentioned in the tracking message-id instead of original document discussion thread. \n This has an impact on the generated message-id.")

	is_template_readonly = fields.Boolean(
		compute="_compute_is_template_readonly",
		string="Is Template Readonly"
	)

	@api.depends('active_model')
	def _compute_is_template_readonly(self):
		for record in self:
			record.is_template_readonly = record.active_model == 'res.partner'


	@api.depends('reply_to_force_new')
	def _compute_reply_to_mode(self):
		for composer in self:
			composer.reply_to_mode = 'update'

	def _inverse_reply_to_mode(self):
		for composer in self:
			composer.reply_to_force_new = composer.reply_to_mode == 'new'

	@api.model
	def default_get(self, fields_list):
		res = super(MailComposer, self).default_get(fields_list)
		context = self._context or {}
		datas = self.env['res.partner'].browse(context.get('active_ids', []))
		active_model = context.get('active_model')
		
		data_list = []
		for data in datas:
	        # Use `.mapped('move_id.id')` to get a list of IDs instead of recordsets
			move_ids = data.unreconciled_aml_ids.mapped('move_id.id')
			data_list.append((0, 0, {  
	            'partner_id': data.id,
	            'invoice_ids': [(6, 0, move_ids)]  # Pass IDs, not recordsets
	        }))

	    # Fetch the default email template only if the active_model is 'res.partner'
		if active_model == 'res.partner':
			default_template_id = int(
				self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_default_followup_email_template_id')
			)

			if not default_template_id:
				raise ValidationError(_("Configure Default Followup Email Template in Settings First!"))

			
			default_email_from = self.env['ir.mail_server'].sudo().search([('default_mail', '=', True)], limit=1)
			if default_email_from:
				default_email_from = default_email_from.smtp_user
				
				res.update({
	                'email_from': default_email_from
	            })
			
			res.update({
	            'line_wizard_ids': data_list,
	            'template_id': default_template_id,
				
	            'active_model': active_model
	        })
		return res
	

	def _compute_authorship(self):
		Thread = self.env['mail.thread'].with_context(active_test=False)
		for composer in self:
			rendering_mode = composer.composition_mode == 'comment' and not composer.composition_batch
			updated_author_id = None
			
			if composer.template_id.email_from:
				composer._set_value_from_template('email_from')
			elif not composer.template_id or not composer.email_from:
				composer.email_from = self.env['ir.mail_server'].sudo().search(
	                [('default_mail', '=', True)], limit=1
	            ).smtp_user or self.env.user.email_formatted
				updated_author_id = self.env.user.partner_id.id

	        # Update author based on the rendered email_from
			if composer.email_from and rendering_mode and not updated_author_id:
				updated_author_id, _ = Thread._message_compute_author(
	                None, composer.email_from, raise_on_email=False,
	            )
				if not updated_author_id:
					updated_author_id = self.env.user.partner_id.id
			if not rendering_mode or not composer.template_id:
				updated_author_id = self.env.user.partner_id.id

			if updated_author_id:
				composer.author_id = updated_author_id

	def send_multiple_emails(self):
		""" Custom method to send emails with attachments, using the template rendering helper """
		for composer in self:
			result_mails_su = self.env['mail.mail']

			# Get the email template you want to use
			email_template = self.env.ref('xingfloor_custom.email_template_custom_followup')  # Replace with your actual template XML ID

			# Get the list of record IDs (e.g., partners) for which the template needs to be rendered
			res_ids = [line.partner_id.id for line in composer.line_wizard_ids]

			# Define the fields that need to be rendered from the template
			render_fields = ['body_html', 'subject', 'partner_ids']

			# Call the method to render the template for the given res_ids
			template_values = self._generate_template_for_composer(
				res_ids=res_ids,
				render_fields=render_fields,
				find_or_create_partners=True
			)

			for line in composer.line_wizard_ids:
				partner = line.partner_id
				# Get the rendered values for the partner
				rendered_values = template_values.get(partner.id, {})

				# Prepare the email values
				email_vals = {
					'subject':rendered_values.get('subject', 'Default Subject'),
					'body_html': rendered_values.get('body', 'Default Body'),
					'email_to': partner.email,
					'email_from': composer.email_from or self.env.user.email_formatted,
					'auto_delete': False,
					'attachment_ids': [(6, 0, line.attachment_ids.ids)]  # Attachments
				}

				# Create and send the email
				mail = self.env['mail.mail'].create(email_vals)
				# mail.send()
				mail.with_context(followup=True).send()

		return {'type': 'ir.actions.act_window_close'}


class MailComposerLineWizard(models.TransientModel):
	_name = 'mail.compose.line.wizard'
	_description = "SOA Line Wizard"

	partner_id = fields.Many2one('res.partner', string="Customer")
	invoice_ids = fields.Many2many('account.move', string="Invoices")
	composer_id = fields.Many2one('mail.compose.message', string="Mail Composer")
	attachment_ids = fields.Many2many(
		'ir.attachment', string="Attachments",
		help="You can upload or select attachments to include."
	)
	