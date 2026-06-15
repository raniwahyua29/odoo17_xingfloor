from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
import re
from odoo.tools.misc import clean_context

class MailActivity(models.Model):
	_inherit = 'mail.activity'

	sale_id = fields.Many2one('sale.order','Sales Order Ref')
	is_less_pricelist = fields.Boolean('Is Less Pricelist')
	formatted_note = fields.Text(
		string='Formatted Note',
		compute='_compute_formatted_note',
		store=True,
	)
	is_touchup_less_amount = fields.Boolean('Is Touchup Less Amount')
	is_repair_less_amount = fields.Boolean('Is Repair Less Amount')
	is_credit_limit = fields.Boolean('Is Credit Limit')


	def action_create_calendar_event(self):
		""" Small override of the action that creates a calendar.

		If the activity is linked to a crm.lead through the "opportunity_id" field, we include in
		the action context the default values used when scheduling a meeting from the crm.lead form
		view.
		e.g: It will set the partner_id of the crm.lead as default attendee of the meeting. """

		action = super(MailActivity, self).action_create_calendar_event()
		opportunity = self.calendar_event_id.opportunity_id
		if not opportunity and self.res_model == 'crm.lead' and self.res_id:
			opportunity = self.env['crm.lead'].browse(self.res_id)
		if opportunity:
			opportunity_action_context = opportunity.action_schedule_meeting(smart_calendar=False).get('context', {})
			opportunity_action_context['initial_date'] = self.calendar_event_id.start

			action['context'].update(opportunity_action_context)

		return action


	@api.depends('note')
	def _compute_formatted_note(self):
		for record in self:
			if record.note:
				# Remove <p> tags and replace <br> with <br/> for proper HTML
				formatted_text = re.sub(r'</?p.*?>', '', record.note)
				formatted_text = re.sub(r'<br>', '', formatted_text)
				formatted_text = formatted_text.replace('&gt;', '>')
				record.formatted_note = formatted_text
			else:
				record.formatted_note = ''


	def activity_format(self):
		activities = super(MailActivity, self).activity_format()
		for activity in activities:
			activity["note"] = self.browse(activity["id"]).note or ""  # Add the `note` field
		return activities
	
	def action_feedback(self, feedback=False, attachment_ids=None):
		res_id = self.res_id
		res_model = self.res_model

		messages, _next_activities = self.with_context(
			clean_context(self.env.context)
		)._action_done(feedback=feedback, attachment_ids=attachment_ids)

		self.env['mail.activity'].search([
			('res_id', '=', res_id),
			('res_model', '=', res_model),
			'|',
			('is_less_pricelist', '=', True),
			('is_credit_limit', '=', True),
		])._action_done(feedback=feedback, attachment_ids=attachment_ids)

		return messages[0].id if messages else False

	@api.model
	def _action_done(self, feedback=False, attachment_ids=None):
		for mail in self:
			if self.env.ref('xingfloor_custom.xf_mail_activity_installation_approve').id == mail.activity_type_id.id and mail.user_id:
				if self.env.user.id != mail.user_id.id:
					raise ValidationError(_(f"Only the salesperson - {mail.user_id.name} can approve this installation."))
				else:
					task = self.env['project.task'].browse(mail.res_id)
					task.is_approved = 'approved'
			else:
				pass

			if mail.user_id and mail.res_model in ['sale.order', 'project.task', 'xf.site.survey']:
				current_user_is_admin = self.env.user.has_group('xingfloor_custom.xf_group_admin')
				assigned_user_is_admin = mail.user_id.has_group('xingfloor_custom.xf_group_admin')
				if current_user_is_admin:
					if mail.user_id.id != self.env.user.id and not assigned_user_is_admin:
						raise ValidationError(_("Admin can only mark done activities assigned to themselves or other admins."))
				else:
					if mail.user_id.id != self.env.user.id:
						raise ValidationError(_("You can only mark done activities assigned to you."))
			
			if mail.is_less_pricelist and mail.sale_id:
				mail.sale_id.action_unlock()
				order_line = mail.sale_id.order_line.filtered(lambda x: x.is_less_pricelist)
				for sol in order_line:
					sol.write({'is_less_pricelist': False})
			if mail.is_touchup_less_amount and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.write({'is_touchup_less_amount': False})
			if mail.is_repair_less_amount and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.write({'is_repair_less_amount': False})
			if mail.is_credit_limit and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.sale_id.write({ 'is_credit_limit_approved': True })
				mail.write({'is_credit_limit': False})

			if mail.res_model == 'sale.order' and mail.res_id:
				sale_order_id = self.env['sale.order'].browse(mail.res_id)
				
				if sale_order_id.state != 'sale':
					sale_order_id.with_context(skip_less_amount=True, activity_confirm=True).action_confirm()

		return super(MailActivity, self)._action_done()
	
	def action_feedback_reject(self, feedback=False, attachment_ids=None):
		for mail in self:
			if mail.is_less_pricelist and mail.sale_id:
				mail.sale_id.action_unlock()
				order_line = mail.sale_id.order_line.filtered(lambda x: x.is_less_pricelist)
				for sol in order_line:
					sol.write({'is_less_pricelist': False})
			if mail.is_touchup_less_amount and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.write({'is_touchup_less_amount': False})
			if mail.is_repair_less_amount and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.write({'is_repair_less_amount': False})
			if mail.is_credit_limit and mail.sale_id:
				mail.sale_id.action_unlock()
				mail.sale_id.write({ 'is_credit_limit_approved': False })
				mail.write({'is_credit_limit': False})

			user = mail.sale_id.user_id
			summary = "Unlocked Order"
			notes = "You may revise your order before confirming again."
			mail.sale_id.sudo().activity_schedule(
							summary=summary,
							note=notes,
							user_id=user.id,
						)
			user.firebase_fcm_send(title=summary, body=notes)
		return

	@api.model
	def write(self, vals):
		for mail in self:
			if mail.user_id.id != self.env.user.id and mail.user_id and mail.res_model in ['sale.order', 'project.task', 'xf.site.survey']:
				raise ValidationError(_("You can't modification an activity that doesn't belong to you."))
		return super(MailActivity, self).write(vals)
	
	def unlink(self):
		for mail in self:
			if not self.env.context.get('force_unlink') and mail.res_model in ['sale.order', 'project.task', 'xf.site.survey']:
				assigned_user = mail.user_id
				if not assigned_user:
					raise ValidationError(_("You can only delete activities that are assigned."))

				current_user_is_admin = self.env.user.has_group('xingfloor_custom.xf_group_admin')
				assigned_user_is_admin = assigned_user.has_group('xingfloor_custom.xf_group_admin')

				# if current_user_is_admin:
				# 	if not assigned_user_is_admin and assigned_user.id != self.env.user.id:
				# 		raise ValidationError(_("Admins can only delete activities assigned to themselves or other admins."))
				# 	continue

				# if assigned_user.id != self.env.user.id:
				# 	raise ValidationError(_("You can't delete an activity that doesn't belong to you."))

		return super(MailActivity, self).unlink()

 
	def action_open_history(self):
		histories = self.env['mail.activity']
		mail_activities = self.env['mail.activity'].sudo().search([('user_id','=',self.env.user.id)])
		for mail in mail_activities:
			if mail.res_id:
				data = self.env[mail.res_model].sudo().search([('id','=',mail.res_id)])
				if data:
					histories += mail
		return {
			"name": "History",
			"type": "ir.actions.act_window",
			"view_mode": "tree",
			"domain": [("id", "in", histories.ids)],
			"res_model": "mail.activity",
			"context": {
				"group_by": "res_model_id",
				"tree_view_ref": "xingfloor_custom.xf_history_tree",
			},
			"target": "current",
		}

	def action_view_order(self):
		data = self.env[self.res_model].sudo().browse(self.res_id)
		return {
			"name": "To Do",
			"type": "ir.actions.act_window",
			"view_mode": "form",
			"res_id": data.id,
			"res_model": self.res_model,
			"target": "current",
		}


class MailActivityMixin(models.AbstractModel):
	_inherit = 'mail.activity.mixin'
	
	def _get_activity_domain(self):
		user_types = self.env.user.xf_user_type_ids.mapped('type')
		domain = [('res_model', '=', self._name)]
		
		if 'admin' in user_types:
			domain.append(('summary', '!=', 'Sales Order Waiting Approval')) 
		else:
			domain.append(('summary', '!=', 'Sales Order Waiting Approval'))
			domain.append(('user_id', '=', self.env.user.id))
		return domain

	activity_ids = fields.One2many(
		'mail.activity', 'res_id', 'Activities',
		domain= lambda self: self._get_activity_domain(),
		auto_join=True,
		groups="base.group_user",
	)

	def unlink(self):
		self.env.context = dict(self.env.context, force_unlink=True)
		return super(MailActivityMixin, self).unlink()