import base64
from collections import defaultdict
from os.path import join as opj
import operator
import re

from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.osv import expression

class IrUiMenu(models.Model):
	_inherit = 'ir.ui.menu'

	@api.returns('self')
	def _filter_visible_menus(self):
		""" Filter `self` to only keep the menu items that should be visible in
			the menu hierarchy of the current user.
			Uses a cache for speeding up the computation.
		"""
		user_types = self.env.user.xf_user_type_ids.mapped('type')
		visible_ids = self._visible_menu_ids(request.session.debug if request else False)
		if self.env.user.menu_ids and ('driver' in user_types or 'installer' in user_types) and 'admin' not in user_types and 'salesperson' not in 'user_types':
			visible_menus = self.browse(list(visible_ids))
			ids = self.env.user.menu_ids.ids
			visible_menus = visible_menus.filtered(lambda x: x.id in ids)
			menus = set(visible_menus.ids)
			visible_ids = menus

		return self.filtered(lambda menu: menu.id in visible_ids)


	@api.model
	@tools.ormcache('frozenset(self.env.user.groups_id.ids)', 'debug')
	def _visible_menu_ids(self, debug=False):
		""" Return the ids of the menu items visible to the user. """
		# retrieve all menus, and determine which ones are visible
		context = {'ir.ui.menu.full_list': True}
		menus = self.with_context(context).search_fetch([], ['action', 'parent_id']).sudo()

		visible = self.browse()
		xf_activate_portal_user = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_activate_portal_user')
		internal = self.env.user.has_group('base.group_user')
		license = self.env.user.has_group('xingfloor_custom.xf_license_users')
		if self.env.user.has_group('base.group_user') and not self.env.user.has_group('xingfloor_custom.xf_license_users') and xf_activate_portal_user:
			groups = self.env.user.groups_id
			if not debug:
				groups = groups - self.env.ref('base.group_no_one')
			# first discard all menus with groups the user does not have
			menus = menus.filtered(
				lambda menu: not menu.groups_id or menu.groups_id & groups)

			# take apart menus that have an action
			actions_by_model = defaultdict(set)
			for action in menus.mapped('action'):
				if action:
					actions_by_model[action._name].add(action.id)

			existing_actions = {
				action
				for model_name, action_ids in actions_by_model.items()
				for action in self.env[model_name].browse(action_ids).exists()
			}
			visible_menus = self.env.user.menu_ids.mapped('id')
			action_menus = menus.filtered(lambda m: m.action and m.action in existing_actions)
			folder_menus = menus - action_menus
			visible = self.browse()
			# process action menus, check whether their action is allowed
			access = self.env['ir.model.access']
			MODEL_BY_TYPE = {
				'ir.actions.act_window': 'res_model',
				'ir.actions.report': 'model',
				'ir.actions.server': 'model_name',
			}
			# performance trick: determine the ids to prefetch by type
			prefetch_ids = defaultdict(list)
			for action in action_menus.mapped('action'):
				prefetch_ids[action._name].append(action.id)

			for menu in action_menus:
				action = menu.action
				action = action.with_prefetch(prefetch_ids[action._name])
				model_name = action._name in MODEL_BY_TYPE and action[MODEL_BY_TYPE[action._name]]
				if not model_name or access.check(model_name, 'read', False):
					# make menu visible, and its folder ancestors, too
					visible += menu
					menu = menu.parent_id
					while menu and menu in folder_menus and menu not in visible:
						visible += menu
						menu = menu.parent_id

		else:
			groups = self.env.user.groups_id
			if not debug:
				groups = groups - self.env.ref('base.group_no_one')
			# first discard all menus with groups the user does not have
			menus = menus.filtered(
				lambda menu: not menu.groups_id or menu.groups_id & groups)

			# take apart menus that have an action
			actions_by_model = defaultdict(set)
			for action in menus.mapped('action'):
				if action:
					actions_by_model[action._name].add(action.id)
			existing_actions = {
				action
				for model_name, action_ids in actions_by_model.items()
				for action in self.env[model_name].browse(action_ids).exists()
			}
			action_menus = menus.filtered(lambda m: m.action and m.action in existing_actions)
			folder_menus = menus - action_menus
			visible = self.browse()

			# process action menus, check whether their action is allowed
			access = self.env['ir.model.access']
			MODEL_BY_TYPE = {
				'ir.actions.act_window': 'res_model',
				'ir.actions.report': 'model',
				'ir.actions.server': 'model_name',
			}

			# performance trick: determine the ids to prefetch by type
			prefetch_ids = defaultdict(list)
			for action in action_menus.mapped('action'):
				prefetch_ids[action._name].append(action.id)

			for menu in action_menus:
				action = menu.action
				action = action.with_prefetch(prefetch_ids[action._name])
				model_name = action._name in MODEL_BY_TYPE and action[MODEL_BY_TYPE[action._name]]
				if not model_name or access.check(model_name, 'read', False):
					# make menu visible, and its folder ancestors, too
					visible += menu
					menu = menu.parent_id
					while menu and menu in folder_menus and menu not in visible:
						visible += menu
						menu = menu.parent_id

		return set(visible.ids)
