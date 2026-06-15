from odoo import models, fields, api, _
from datetime import datetime
from math import ceil
from odoo.exceptions import UserError, ValidationError
from odoo.tools import frozendict, is_html_empty, float_compare
from datetime import date, timedelta
import math
from decimal import Decimal, ROUND_DOWN
from collections import defaultdict
import json

class AccountAnalyticAccount(models.Model):
	_inherit = 'account.analytic.account'

	is_lh_order = fields.Boolean('LH Order')
	dest_company_id = fields.Many2one('res.company', 'Destination Company')