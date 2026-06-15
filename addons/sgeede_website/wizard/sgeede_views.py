# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
import logging
import os
from tempfile import TemporaryFile

from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SgeedeEnterprise(models.TransientModel):
	_name = "sgeede.enterprise.text"
	_description = 'Sgeede Enterprise'

	name = fields.Char('Rebrand Name', required=True, default="SGEEDE ERP")


	def init(self):
		self._cr.execute("""update ir_actions SET help = jsonb_set(help, '{en_US}', to_jsonb(REPLACE(CAST(help->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update ir_ui_view SET arch_db = jsonb_set(arch_db, '{en_US}', to_jsonb(REPLACE(CAST(arch_db->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update ir_ui_view SET arch_db = jsonb_set(arch_db, '{en_US}', to_jsonb(REPLACE(CAST(arch_db->>'en_US' AS TEXT), 'odoo.com', 'sgeede.com')), true)""")
		self._cr.execute("""update ir_ui_view SET arch_prev = REPLACE(arch_prev, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update ir_ui_view SET arch_prev = REPLACE(arch_prev, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view_custom SET arch = REPLACE(arch, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view_custom SET arch = REPLACE(arch, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update mail_template SET body_html = jsonb_set(body_html, '{en_US}', to_jsonb(REPLACE(CAST(body_html->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update mail_template SET body_html = jsonb_set(body_html, '{en_US}', to_jsonb(REPLACE(CAST(body_html->>'en_US' AS TEXT), 'odoo.com', 'sgeede.com')), true)""")
		self._cr.execute("""update mail_template SET subject = jsonb_set(subject, '{en_US}', to_jsonb(REPLACE(CAST(subject->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update mail_template SET name = jsonb_set(name, '{en_US}', to_jsonb(REPLACE(CAST(name->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update mail_template SET email_from = REPLACE(email_from, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update res_partner SET name = REPLACE(name, 'Odoo', 'SGEEDE')""")
		self._cr.execute("""update res_partner SET email = REPLACE(email, 'odoo', 'sgeede')""")
		self._cr.execute("""update res_partner SET website = REPLACE(website, 'odoo', 'sgeede')""")
		self._cr.execute("""update ir_model_fields SET help = jsonb_set(help, '{en_US}', to_jsonb(REPLACE(CAST(help->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update ir_model_fields SET field_description = jsonb_set(field_description, '{en_US}', to_jsonb(REPLACE(CAST(field_description->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")
		self._cr.execute("""update ir_model_fields_selection SET name = jsonb_set(name, '{en_US}', to_jsonb(REPLACE(CAST(name->>'en_US' AS TEXT), 'Odoo', 'SGEEDE ERP')), true)""")

	def enterprise_text(self):
		# abcd
		self._cr.execute("""update ir_actions SET help = REPLACE(help, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view SET arch_db = REPLACE(arch_db, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view SET arch_db = REPLACE(arch_db, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update ir_ui_view SET arch_prev = REPLACE(arch_prev, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update ir_ui_view SET arch_prev = REPLACE(arch_prev, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view_custom SET arch = REPLACE(arch, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_ui_view_custom SET arch = REPLACE(arch, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update mail_template SET body_html = REPLACE(body_html, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update mail_template SET body_html = REPLACE(body_html, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update mail_template SET subject = REPLACE(subject, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update mail_template SET name = REPLACE(name, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update mail_template SET email_from = REPLACE(email_from, 'odoo.com', 'sgeede.com')""")
		self._cr.execute("""update res_partner SET name = REPLACE(name, 'Odoo', 'SGEEDE')""")
		self._cr.execute("""update res_partner SET email = REPLACE(email, 'odoo', 'sgeede')""")
		self._cr.execute("""update res_partner SET website = REPLACE(website, 'odoo', 'sgeede')""")
		self._cr.execute("""update res_partner SET website = REPLACE(website, 'odoo', 'sgeede')""")
		self._cr.execute("""update ir_model_fields SET help = REPLACE(help, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_model_fields SET field_description = REPLACE(field_description, 'Odoo', 'SGEEDE ERP')""")
		self._cr.execute("""update ir_model_fields_selection SET name = REPLACE(name, 'Odoo', 'SGEEDE ERP')""")
			
		# self._cr.execute("""update res_users SET name = REPLACE(name, 'Odoo', 'SGEEDE')""")

		return {
			'type': 'ir.actions.client',
			'tag': 'reload',
		}
