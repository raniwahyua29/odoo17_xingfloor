# -*- coding: utf-8 -*-
from typing import Dict, List

import babel.dates
import base64
import copy
import itertools
import json
import pytz

from odoo import _, _lt, api, fields, models
from odoo.fields import Command
from odoo.models import BaseModel, NewId
from odoo.osv.expression import AND, TRUE_DOMAIN, normalize_domain
from odoo.tools import date_utils, unique
from odoo.tools.misc import OrderedSet, get_lang
from odoo.exceptions import UserError
from collections import defaultdict

class Base(models.AbstractModel):
	_inherit = 'base'
	
	def web_save(self, vals, specification: Dict[str, Dict], next_id=None) -> List[Dict]:
		if self:
			user_type = self.env.user.xf_user_type_ids.mapped('type')
			context = self.env.context
			params = {}
			if context.get('params'):
				params = context.get('params')
			if user_type and 'assistant' in user_type and vals.get('user_id') and params and params.get('model') == 'sale.order':
				self.sudo().write(vals)
			else:
				self.write(vals)
		else:
			self = self.create(vals)
		if next_id:
			self = self.browse(next_id)
		return self.with_context(bin_size=True).web_read(specification)