# from odoo import http, models, fields, api, _
# from odoo.http import request, Response
# from http import HTTPStatus
# from datetime import datetime, timezone, timedelta
# from dateutil import parser
# from firebase_admin import credentials, messaging
# from odoo.exceptions import ValidationError

# #Portal User
# from odoo.addons.web.controllers.home import Home as WebHome
# from odoo.addons.web.controllers.utils import is_user_internal
# from odoo.addons.portal.controllers.portal import Portal
# import hashlib
# from odoo.tools import ustr

# import json
# import jwt
# import pytz
# import base64
# import requests
# import logging

# TIME_ZONE = pytz.timezone('Asia/Jakarta')

# _logger = logging.getLogger(__name__)

# class CustomPortalController(http.Controller):
# 	@http.route(['/my', '/my/home'], type='http', auth="user", website=True)
# 	def home(self, **kw):
# 		# Custom logic or parameters from your config
# 		xf_activate_portal_user = request.env['ir.config_parameter'].sudo().get_param(
# 			'xingfloor_custom.xf_activate_portal_user'
# 		)

# 		if xf_activate_portal_user:
# 			# Custom context and template rendering
# 			context = request.env['ir.http'].webclient_rendering_context()
# 			return request.render('web.webclient_bootstrap', qcontext=context)

# 		# Default behavior (you can adapt this to return a modified version of portal's home page)
# 		values = request.env['portal.portal'].get_portal_values()
# 		return request.render("portal.portal_my_home", values)



from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal

class CustomerPortal(CustomerPortal):
	@http.route(['/my', '/my/home'], type='http', auth="user", website=True)
	def home(self, **kw):
		xf_activate_portal_user = request.env['ir.config_parameter'].sudo().get_param(
			'xingfloor_custom.xf_activate_portal_user'
		)

		if xf_activate_portal_user:
			# Custom context and template rendering
			context = request.env['ir.http'].webclient_rendering_context()
			return request.render('web.webclient_bootstrap', qcontext=context)

		# Default behavior (you can adapt this to return a modified version of portal's home page)
		values = request.env['portal.portal'].get_portal_values()
		return super(CustomerPortal, self).home(**kw)