import json
import requests
import pytz
import logging
import base64

from odoo import http
from odoo.http import request, Response
from datetime import datetime
from dateutil.relativedelta import relativedelta 
from werkzeug.exceptions import Forbidden, NotFound
from odoo.exceptions import UserError
from werkzeug.urls import url_decode, url_encode, url_parse
from werkzeug.utils import redirect
from odoo.addons.room.controllers.main import RoomController

API_VERSION = '/v1'
API_URI = '/sgeede'
INVOICE_ENDPOINT = '/invoice/sync'
COMPANY_ENDPOINT = '/companies'

class SgeedeController(http.Controller):
	
	@http.route('/api/generate_bagiprofit_to_sgeede_invoice', type='json', auth='public', csrf=False)
	def api_generate_bagiprofit_to_sgeede_invoice(self, **args):
		print(request, 'MASKkkkkkkkkkkkkkkkkkkkkkk')
		json_data = request.httprequest.get_json()
		print('json_data: ', json_data, '===============')
		remote_ip = request.httprequest.environ.get('REMOTE_ADDR', 'Unknown')
		print('remote_ip: ', remote_ip, '============')

		# Verify the token
		token = json_data.get('token')
		if token != '9s8UXnLBoJqOyiB2':
			return {'result': False, 'error': 'Unauthorized', 'message': 'Token Error'}

		default_sgeede_account_id = int(request.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_account_id'))
		default_sgeede_product_id = int(request.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_product_id'))
		default_sgeede_partner_id = int(request.env['ir.config_parameter'].sudo().get_param('operasabun_custom.sgeede_partner_id'))
		sgeede_acount_id = request.env['account.account'].sudo().browse(default_sgeede_account_id)

		data = json_data.get('data', [])
		for check in data:
			if not default_sgeede_account_id:
				raise ValidationError("Sorry, default invoice account for SGEEDE invoice is not provided.")

			if not default_sgeede_product_id:
				raise ValidationError("Sorry, default product for SGEEDE invoice is not provided.")

			if not default_sgeede_partner_id:
				raise ValidationError("Sorry, default customer for SGEEDE invoice is not provided.")


		# Process income data
		invoice_data = json_data.get('data', [])
		result_list = []
		for invoice in invoice_data:
			print('INCOME DATA: ', invoice, '================')
			invoice_date = invoice['date'] if invoice['date'] else False
			price_unit = invoice['amount'] if invoice['amount'] != 0 else 0
			create_uid = invoice['create_uid'] if invoice['create_uid'] else False

			sgeede_product_id = request.env['product.product'].sudo().browse(default_sgeede_product_id)
			sgeede_acount_id = request.env['account.account'].sudo().browse(default_sgeede_account_id)
			sgeede_partner_id = request.env['res.partner'].sudo().browse(default_sgeede_partner_id)

			branch_name = ''
			if invoice['branch_name']:
				branch_name = invoice['branch_name']
				

			description = invoice['description'] if invoice['description'] else ''
			date = datetime.strptime(invoice_date, '%Y-%m-%d')
			date_name = date.strftime('%b %Y')
			name = f"{sgeede_product_id.name} {invoice['branch_name'].capitalize()} ({date_name})"

			invoice_line_vals = []
			lines = {
				'product_id': sgeede_product_id.id,
				'name': name,
				'account_id': sgeede_acount_id.id,
				'quantity': 1,
				'price_unit': price_unit,
				'company_id': sgeede_acount_id.company_id.id,
				'tax_ids': False,
			}
			invoice_line_vals.append((0,0,lines))
			new_invoice = request.env['account.move'].sudo().create({
				'invoice_date': invoice_date,
				'partner_id': sgeede_partner_id.id if sgeede_partner_id else False,
				'invoice_user_id': create_uid,
				'ref': description,
				'move_type': 'out_invoice',
				'company_id': sgeede_acount_id.company_id.id
			})
			today = datetime.now()
			invoice_date_due = today.strftime('%Y-%m-%d')
			new_invoice.sudo().write({
				'invoice_line_ids': invoice_line_vals,
				'invoice_date_due': invoice_date_due,
			})
			source_name = invoice['number'] if invoice['number'] else ''
			source_id = invoice['bagi_profit_id'] if invoice['bagi_profit_id'] else ''
			note_msg = "This invoice is created from sync"
			if source_name: 
				note_msg += "\n Name: %s" % (source_name)
			if source_id:
				note_msg += "\n ID: %s" % (source_id)
			new_invoice.message_post(body=note_msg)

			result_list.append({'branch_name': branch_name, 'invoice_id': new_invoice.id, 'bagi_profit': source_name})
		return result_list

class Main(http.Controller):

	def make_response(self, status=200, message='success', data=False):
		if data:
			return {
				'status': status,
				'message': message,
				'data': data
			}
		else:
			return {
				'status': status,
				'message': message,
			}

	@http.route(API_URI+API_VERSION+INVOICE_ENDPOINT, type='json', methods=['GET', 'POST'], auth='public', csrf=False, cors='*')
	def post_invoices(self, **post):
		context = dict(request.env.context or {})
		invoice_obj = request.env['account.move'].sudo()
		invoice_line_obj = request.env['account.move.line'].sudo()
		partner_obj = request.env['res.partner'].sudo()
		company_obj = request.env['res.company'].sudo()
		product_tmpl_obj = request.env['product.template'].sudo()
		product_obj = request.env['product.product'].sudo()
		currency_obj = request.env['res.currency'].sudo()
		uom_obj = request.env['uom.uom'].sudo()

		try:
			data = json.loads(request.httprequest.data)
			partner_data = data['customer']
			partner = partner_obj.search([('name', '=', partner_data['name']), ('email', '=', partner_data['email'])], limit=1)
			if not partner:
				partner = partner_obj.create(partner_data)

			currency = currency_obj.search([('name', 'ilike', data['currency'])], limit=1)
			
			invoice_value = {
				'invoice_date' : data['invoice_date'],
				'invoice_date_due' : data['invoice_date_due'],
				'partner_id': partner.id,
				'currency_id' : currency.id,
				'company_id' : data['company_id'],
			}
			line_values = []
			item_list = data['invoice_line']
			for line in item_list:
				product = False
				product_data = line['product']
				if not product and product_data['default_code']:
					product = product_tmpl_obj.search([('default_code', '=', product_data['default_code'])], limit=1)
				if not product and product_data['name']:
					product = product_tmpl_obj.search([('name', '=', product_data['name'])], limit=1)
				if not product:
					product_currency = currency_obj.search([('name', 'ilike', product_data['currency'])], limit=1)
					product_uom = uom_obj.search([('name', 'ilike', product_data['uom'])], limit=1)
					product = product_tmpl_obj.create({
						'name': product_data['name'],
						'active': product_data['active'],
						'sale_ok': product_data['sale_ok'],
						'standard_price': product_data['standard_price'],
						'default_code': product_data['default_code'],
						'qty_available': product_data['qty_available'],
						'list_price': product_data['list_price'],
						'detailed_type': product_data['detailed_type'],
						'recurring_invoice': product_data['recurring_invoice'],
						'uom_id': product_uom.id,
						'currency_id': product_currency.id,
						'taxes_id': False,
					})
				
				product_variant = product_obj.search([('product_tmpl_id', '=', product.id)], limit=1)
				line_values.append({
					'product_id': product_variant.id,
					'name': line['name'],
					'quantity': line['quantity'],
					'price_unit': line['price_unit'],
					'product_uom_id': product_variant.uom_id.id,
					'tax_ids': False,
				})

			invoice = invoice_obj.with_context(default_move_type='out_invoice').create(invoice_value)
			for line in line_values:
				line.update({
					'move_id': invoice.id,
					'partner_id': invoice.partner_id.id
				})
				invoice_line_obj.create(line)
			invoice.action_post()
			invoice.message_post(body=f"This journal entry has been created from : {data['invoice_name']}")
			return self.make_response(200, 'Success.')
		except Exception as msg:
			return self.make_response(500, msg)
	
	@http.route(API_URI+API_VERSION+COMPANY_ENDPOINT, type='json', methods=['GET', 'POST'], auth='public', csrf=False, cors='*')
	def companies(self, **post):
		context = dict(request.env.context or {})
		company_obj = request.env['res.company'].sudo()
		companies = company_obj.search([])

		list_company = []
		for company in companies:
			list_company.append({
				'id' : company.id,
				'name' : company.name,
				'currency': company.currency_id.name
			})

		return self.make_response(200, 'Success.', list_company)

	@http.route(['/attendee/search_read'], type='json', auth='public', methods=['POST'], website=True)
	def attendee_search_read(self, fields, domain, fetch=False):
		if fetch:
			attendees = request.env['hr.employee'].sudo().search_read(domain, fields)
			for attendee in attendees:
				attendee['text'] = attendee.pop('name')

			return attendees

		return {
			'read_results': request.env['hr.employee'].sudo().search_read(domain, fields),
			'can_create': False,
		}

class RoomController(RoomController):

	@http.route("/room/<string:access_token>/booking/create", type="json", auth="public")
	def room_booking_create(self, access_token, name, attendee_ids, start_datetime, stop_datetime):
		room_sudo = self._fetch_room_from_access_token(access_token)
		return request.env["room.booking"].sudo().create({
			"name": name,
			"attendee_ids": attendee_ids,
			"room_id": room_sudo.id,
			"start_datetime": start_datetime,
			"stop_datetime": stop_datetime,
		})

	@http.route("/room/<string:access_token>/booking/<int:booking_id>/update", type="json", auth="public")
	def room_booking_update(self, access_token, booking_id, **kwargs):
		fields_allowlist = {"name", "attendee_ids", "start_datetime", "stop_datetime"}
		return self._fetch_booking(booking_id, access_token).write({
			field: kwargs[field]
			for field in fields_allowlist
			if kwargs.get(field)
		})

	@http.route("/room/<string:access_token>/get_existing_bookings", type="json", auth="public")
	def get_existing_bookings(self, access_token):
		res = []
		room_sudo = self._fetch_room_from_access_token(access_token)
		bookings = request.env["room.booking"].sudo().search(
			[("room_id", "=", room_sudo.id), ("stop_datetime", ">", datetime.now())],
			order="start_datetime asc",
		)
		for booking in bookings:
			res.append({
				'id': booking.id,
				'name': booking.name,
				'attendee_ids': [{'id': attendee.id, 'text': attendee.name} for attendee in booking.attendee_ids],
				'organizer_id': [booking.organizer_id.id, booking.organizer_id.name],
				'start_datetime': booking.start_datetime,
				'stop_datetime': booking.stop_datetime
			})

		return res