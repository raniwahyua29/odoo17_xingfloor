from odoo import http, models, fields, api, _
from odoo.http import request, Response
from http import HTTPStatus
from datetime import datetime, timezone, timedelta
from dateutil import parser
from odoo.tools import date_utils
from odoo.exceptions import ValidationError, AccessDenied, UserError
from odoo.osv import expression

#Portal User
from odoo.addons.web.controllers.home import Home as WebHome
from PIL import Image

import io
import json
import jwt
import pytz
import base64
import requests
import logging
import werkzeug
import cairosvg
import hmac
import hashlib
import time
import os
import psutil
import re

SYSTEM_TOTAL_BYTES_MEMORY = psutil.virtual_memory().total
SYSTEM_TOTAL_MEGABYTES_MEMORY = SYSTEM_TOTAL_BYTES_MEMORY / (1024 * 1024)

_logger = logging.getLogger(__name__)

class XingFloorController(http.Controller):
    """
    NOTE:
    - Every endpoint in this controller is secured by a token.
    - The token will be generated after the user is authenticated.
    - If the token expires, the user can generate a new token using the refresh token.
    - The token will be validated before the system processes the request.
    - If the token is invalid, the system will return an error message.
    - The token need to be passed in the header of the request, with the key 'Authorization'.
    - The token must be in the format 'Bearer <token>'.
    - The token will be validated using the signature token that has been set in the Xingfloor Configuration.
    - Expired tokens will be removed from the database, during the token validation process.

    ! IMPORTANT: (Always use token validation in every private endpoint, to ensure the security of the system)
    ! If any unwanted security-related incidents occur, access token (xf.access.token) and refresh token (xf.refresh.token) can be deleted manually from database.
    """

    def split_bearer_token(self, token):
        if token:
            token = token.split(' ')
            if len(token) == 2:
                return token[1]
        return False
    
    def time_to_utc(self, datetime, user):
        time_zone = pytz.timezone(user.tz)
        return time_zone.localize(datetime).astimezone(pytz.utc).replace(tzinfo=None)
    
    def bad_request_response(self, fields):
        return Response(json.dumps({
            'code': HTTPStatus.BAD_REQUEST.value,
            'message': 'Please fill in the required fields.',
            'data': fields
        }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')
    
    def unauthorized_response(self, message='Unauthorized access.'):
        return Response(json.dumps({
            'code': HTTPStatus.UNAUTHORIZED.value,
            'message': message
        }), status=HTTPStatus.UNAUTHORIZED.value, content_type='application/json')
    
    def internal_server_error_response(self, message='Internal server error.'):
        _logger.error(message)
        return Response(json.dumps({
            'code': HTTPStatus.INTERNAL_SERVER_ERROR.value,
            'message': message
        }), status=HTTPStatus.INTERNAL_SERVER_ERROR.value, content_type='application/json')
    
    def not_found_error_response(self, message='Not found.'):
        return Response(json.dumps({
            'code': HTTPStatus.NOT_FOUND.value,
            'message': message
        }))
    
    def forbidden_response(self, message='Forbidden access.'):
        return Response(json.dumps({
            'code': HTTPStatus.FORBIDDEN.value,
            'message': message
        }), status=HTTPStatus.FORBIDDEN.value, content_type='application/json')

    def conflict_response(self, message='Conflict.'):
        return Response(json.dumps({
            'code': HTTPStatus.CONFLICT.value,
            'message': message
        }), status=HTTPStatus.CONFLICT.value, content_type='application/json')
    
    def svg_to_base64_jpg(self, base64_svg):
        svg_data = base64.b64decode(base64_svg)

        # Convert SVG directly to PNG using cairosvg
        png_data = cairosvg.svg2png(bytestring=svg_data)

        # Open the PNG data with PIL
        image = Image.open(io.BytesIO(png_data))

        # Convert to JPG
        buffer = io.BytesIO()
        image.convert('RGB').save(buffer, format="JPEG", quality=90)

        # Get the JPG data and encode as base64
        jpg_data = buffer.getvalue()
        base64_jpg = base64.b64encode(jpg_data).decode('utf-8')

        return base64_jpg
    
    def _get_current_date_time(self, user):
        user_tz = pytz.timezone(user.tz or 'UTC')
        current_date_time = datetime.now(user_tz)
        current_date = current_date_time.date()

        # Create local boundaries
        start_date_time_loc = user_tz.localize(datetime.combine(current_date, datetime.min.time()))
        end_date_time_loc = user_tz.localize(datetime.combine(current_date, datetime.max.time()))
        next_date_start_date_time_loc = start_date_time_loc + timedelta(days=1)

        # Convert to UTC and strip timezone to match Odoo's naive UTC storage
        start_date_time = start_date_time_loc.astimezone(pytz.UTC).replace(tzinfo=None)
        end_date_time = end_date_time_loc.astimezone(pytz.UTC).replace(tzinfo=None)
        next_date_start_date_time = next_date_start_date_time_loc.astimezone(pytz.UTC).replace(tzinfo=None)
        
        return start_date_time, end_date_time, current_date_time, current_date, next_date_start_date_time
        
    @http.route('/api/authenticate', auth='none', methods=['POST'], csrf=False, cors="*")
    def authenticate(self, **kw):
        """
        NOTE:
        - After the user is authenticated, the system will generate a token and a refresh token.
        - The token will be used to access the system and will expire in 15 minutes.
        - The refresh token will be used to generate a new token and will expire in 30 days.
        - The access token and refresh token will be stored in the database for security purposes.
        """

        try:
            data = json.loads(request.httprequest.data)
            email = data.get('login')
            password = data.get('password')
            database = data.get('database')
            device_id = data.get('device_id', False)

            """
            TODO: Please generate a signature token in the Xingfloors Configuration
            ! WARNING : This token is very sensitive, please keep it safe and do not share it with anyone.
            """

            vital_signature_access_token = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_token')
            vital_signature_refresh_token = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_refresh_token')

            # Data validation
            if not vital_signature_access_token or not vital_signature_refresh_token:
                return self.internal_server_error_response(message='Signature token is not set, please contact your administrator.')

            if not email or not password or not database:
                return self.bad_request_response(['login', 'password', 'database'])
            
            # Check if the user is already registered in the system
            user = request.env['res.users'].sudo().search([('login', '=', email)], limit=1)
            if user:
                is_valid_user = request.session.authenticate(database, email, password)

                if not is_valid_user:
                    return self.unauthorized_response(message='Invalid email or password.')
            else:
                return self.unauthorized_response(message='Invalid email or password.')
            
            # token and refresh token expiration
            token_expiration = datetime.now(timezone.utc).timestamp() + 900   # 15 minutes expiration
            refresh_token_expiration = datetime.now(timezone.utc).timestamp() + 2592000   # 30 days expiration

            token_payload = {
                'user_id': user.id,
                'exp': token_expiration
            }

            refresh_token_payload = {
                'user_id': user.id,
                'exp': refresh_token_expiration
            }
            
            # Generate token and refresh token
            token = jwt.encode(token_payload, vital_signature_access_token, algorithm='HS256')
            refresh_token = jwt.encode(refresh_token_payload, vital_signature_refresh_token, algorithm='HS256')

            # Save access token to the database
            request.env['xf.access.token'].sudo().create({
                'user_id': user.id,
                'access_token': token,
                'user_agent': request.httprequest.headers.get('User-Agent'),
                'ip_address': request.httprequest.remote_addr,
                'expired_at': datetime.fromtimestamp(token_expiration),
                'device_id': device_id
            })

            # Save refresh token to the database
            request.env['xf.refresh.token'].sudo().create({
                'user_id': user.id,
                'refresh_token': refresh_token,
                'user_agent': request.httprequest.headers.get('User-Agent'),
                'ip_address': request.httprequest.remote_addr,
                'expired_at': datetime.fromtimestamp(refresh_token_expiration),
                'device_id': device_id
            })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'User authenticated successfully.',
                'data': {
                    'id': user.id,
                    'name': user.name,
                    'email': user.login,
                    'token': token,
                    'refresh_token': refresh_token
                }
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/refresh_token', auth='none', methods=['POST'], csrf=False, cors="*")
    def refresh_token(self, **kw):
        """
        NOTE:
        - This endpoint is used to generate a new token using the refresh token.
        - The refresh token will be validated and if it is valid, a new token will be generated.
        - The new token will expire in 15 minutes.
        """

        try:
            data = json.loads(request.httprequest.data)
            refresh_token = data.get('refresh_token')
            vital_signature_token = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_token')
            vital_signature_refresh_token = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_refresh_token')

            if refresh_token:
                if not vital_signature_token or not vital_signature_refresh_token:
                    return self.internal_server_error_response(message='Signature token is not set, please contact your administrator.')
                
                # Check refresh token expiration
                try:
                    jwt.decode(refresh_token, vital_signature_refresh_token, algorithms=["HS256"])
                except jwt.ExpiredSignatureError:
                    return self.unauthorized_response(message='Refresh token has expired.')
                except jwt.InvalidTokenError:
                    return self.unauthorized_response(message='Invalid refresh token.')
            else:
                return self.bad_request_response(['refresh_token'])

            user_refresh_token = request.env['xf.refresh.token'].sudo().search([('refresh_token', '=', refresh_token)], limit=1)
            # Remove expired access token
            if not user_refresh_token:
                return self.unauthorized_response(message='Invalid refresh token.')
            
            user_id = user_refresh_token.user_id.id
            email = user_refresh_token.user_id.login
            name = user_refresh_token.user_id.name
        
            # Generate a new token
            token_expiration = datetime.now(timezone.utc).timestamp() + 900   # 15 minutes expiration
            token_payload = {
                'user_id': user_id,
                'exp': token_expiration
            }

            token = jwt.encode(token_payload, vital_signature_token, algorithm='HS256')

            # Save access token to the database
            request.env['xf.access.token'].sudo().create({
                'device_id': user_refresh_token.device_id,
                'user_id': user_id,
                'access_token': token,
                'user_agent': request.httprequest.headers.get('User-Agent'),
                'ip_address': request.httprequest.remote_addr,
                'expired_at': datetime.fromtimestamp(token_expiration)
            })
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Refresh token success',
                'token': token
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    # buat reset password
    @http.route('/api/resetpasswd', auth='none', methods=['POST'], csrf=False, cors="*")
    def reset_password(self, **kw):
        try:
            data = json.loads(request.httprequest.data)

            # Extract token from Authorization header
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            user = request.env['res.users'].sudo().get_user_by_token(token)

            # Get the old, new, and confirmation passwords
            old = data.get('old', '').strip()
            new1 = data.get('new1', '').strip()
            new2 = data.get('new2', '').strip()

            # Check if all fields are filled
            for field_name, value in [('Old Password', old), ('New Password', new1), ('Confirm Password', new2)]:
                if not value:
                    return Response(json.dumps({
                        'code': HTTPStatus.BAD_REQUEST.value,
                        'message': f'Field {field_name} must be filled.',
                    }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')

            # Check if new passwords match
            if new1 != new2:
                return Response(json.dumps({
                    'code': HTTPStatus.BAD_REQUEST.value,
                    'message': 'Confirmation password does not match the New Password.',
                }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')

            # Validate old password using Odoo's authentication
            dbname = request.env.cr.dbname
            if not request.env['res.users'].sudo().authenticate(dbname, user.login, old, None):
                return Response(json.dumps({
                    'code': HTTPStatus.BAD_REQUEST.value,
                    'message': 'The Old Password you provided is incorrect.',
                }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')

            # Update the password
            user.sudo().write({'password': new1})

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Password is successfully changed!',
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
    
    @http.route('/api/logout', auth='none', methods=['POST'], csrf=False, cors="*")
    def logout(self, **kw):
        try:
            data = json.loads(request.httprequest.data)

            device_id = data.get('device_id', False)

            required_fields = []

            if not device_id:
                required_fields.append('device_id')

            if required_fields:
                return self.bad_request_response(fields=required_fields)
            
            fcm_token = request.env['xf.fcm.token'].sudo().search([
                ('device_id', '=', device_id),
            ])

            request.env.cr.execute(f"""
                DELETE FROM xf_access_token WHERE device_id = '{device_id}';
                DELETE FROM xf_refresh_token WHERE device_id = '{device_id}';
            """)
            
            # Delete FCM Token
            if fcm_token:
                fcm_token.unlink()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Logout Successfully',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_user_by_token', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_user_by_token(self, **kw):
        """
        NOTE:
        - This endpoint is used to get user information by token.
        - The token will be validated and if it is valid, the user information will be returned.
        """
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            if token:  
                user_by_token = request.env['res.users'].sudo().get_user_by_token(token, isDict=True)
                return Response(json.dumps(user_by_token), status=user_by_token.get('code'), content_type='application/json')
            else:
                return self.unauthorized_response()
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    def _check_role(self, user, role):
        return role in user.xf_user_type_ids.mapped('type')
        
    def _get_linked_objects(self, user, res_model, res_id):
        linked_objects = []

        if res_model == 'xf.site.survey':
            xf_site_survey_id = request.env['xf.site.survey'].sudo().browse(res_id)

            if not xf_site_survey_id.sale_id:
                return linked_objects

            linked_objects = request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id('sale.order', xf_site_survey_id.sale_id.id)

        elif res_model == 'stock.picking':
            stock_picking_id = request.env['stock.picking'].sudo().browse(res_id)

            if not stock_picking_id.sale_id:
                return linked_objects

            linked_objects = request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id('sale.order', stock_picking_id.sale_id.id)

            if stock_picking_id.sale_id and stock_picking_id.sale_id.survey_id:
                linked_objects += request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id('xf.site.survey', stock_picking_id.sale_id.survey_id.id)

        elif res_model == 'project.task':
            project_task_id = request.env['project.task'].sudo().browse(res_id)

            if not project_task_id.sale_order_id:
                return linked_objects


            linked_objects = request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id(
                'sale.order', project_task_id.sale_order_id.id
            )


            if project_task_id.sale_order_id.survey_id:
                linked_objects += request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id(
                    'xf.site.survey', project_task_id.sale_order_id.survey_id.id
                )


            stock_pickings = request.env['stock.picking'].sudo().search([
                ('sale_id', '=', project_task_id.sale_order_id.id)
            ])
            for picking in stock_pickings:
                linked_objects += request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id(
                    'stock.picking', picking.id
                )

        elif res_model == 'sale.order':
            sale_order_id = request.env['sale.order'].sudo().browse(res_id)

            if not sale_order_id.survey_id:
                return linked_objects

            linked_objects = request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id('xf.site.survey', sale_order_id.survey_id.id)

        return linked_objects
        
    def get_objects(self, res_model, res_id, user):
        objects = request.env['sgeede.amazon.object'].with_user(user).get_all_objects_by_model_and_id(res_model, res_id)
        
        linked_objects = self._get_linked_objects(user, res_model, res_id)

        for linked_object in linked_objects:
            if linked_object not in objects:
                linked_object['readonly'] = True
                objects.append(linked_object)

        return objects
    
    def _get_site_survey_state(self, site_survey):
        if site_survey and site_survey.state:
            return dict(site_survey._fields['state'].selection).get(site_survey.state)  
        else:
            return False

    def _get_site_survey_value(self, site_survey, user, isDetail=False):
        uploaded_files = self.get_objects('xf.site.survey', site_survey.id, user)
        is_admin = 'admin' in user.xf_user_type_ids.mapped('type')
        is_salesperson_flag = self._check_role(user, 'salesperson')
        data = {
            'id': site_survey.id,
            'is_admin_access': is_admin,
            'is_salesperson': is_salesperson_flag,
            'name': site_survey.name,
            'customer_id': {
                'id': site_survey.customer_id.id,
                'name': site_survey.customer_id.name,
            } if site_survey.customer_id else False,
            'visible_address': site_survey.jobsite_address,
            'padlock_no': site_survey.padlock_no,
            'jobsite_address': site_survey.jobsite_address,
            'contact': site_survey.contact,
            'date': site_survey.survey_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if site_survey.survey_date else False,
            'survey_day': site_survey.survey_day,
            'user_id': {
                'id': site_survey.surveyor_id.id,
                'name': site_survey.surveyor_id.name
            } if site_survey.surveyor_id else False,
            'salesperson_id': {
                'id': site_survey.salesperson_id.id,
                'name': site_survey.salesperson_id.name,
                'work_phone': site_survey.salesperson_id.employee_id.work_phone if site_survey.salesperson_id.employee_id else False,
            } if site_survey.salesperson_id else False,
            'installation_date': site_survey.installation_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if site_survey.installation_date else False,
            'installation_day': site_survey.installation_day,
            'padlock_no': site_survey.padlock_no,
            'remark': site_survey.remark,
            'house_type': site_survey.house_type,
            'dismantle_vinyl': site_survey.dismantle_vinyl,
            'dismantle_skirting': site_survey.dismantle_skirting,
            'leveling': site_survey.leveling,
            'protection_sheet': site_survey.protection_sheet,
            'shifting_furniture': site_survey.shifting_furniture,
            'clear_rubbish': site_survey.clear_rubbish,
            'code_pvc_l': site_survey.code_pvc_l,
            'code_pvc_t': site_survey.code_pvc_t,
            'code_pvc_d': site_survey.code_pvc_d,
            'alum_1': site_survey.alum_1,
            'alum_2': site_survey.alum_2,
            'trim_door': site_survey.trim_door,
            'edging': site_survey.edging,
            'is_floor_uneven': site_survey.is_floor_uneven,
            'sale_id': {
                'id': site_survey.sale_id.id,
                'name': site_survey.sale_id.name
            } if site_survey.sale_id else False,
            'contractor_id': {
                'id': site_survey.xf_contractor_id.id,
                'name': site_survey.xf_contractor_id.name
            } if site_survey.xf_contractor_id else False,
            'state': self._get_site_survey_state(site_survey),
            'house_type': site_survey.house_type,
            'is_dismantle_vinyl': site_survey.dismantle_vinyl,
            'is_dismantle_skirting': site_survey.dismantle_skirting,
            'is_leveling': site_survey.leveling,
            'is_protection_sheet': site_survey.protection_sheet,
            'is_shifting_furniture': site_survey.shifting_furniture,
            'is_clear_rubbish': site_survey.clear_rubbish,
            'is_bring_patty': site_survey.bring_patty,
            'is_bring_hand_cutter': site_survey.bring_hand_cutter,
            'is_grinder_machine': site_survey.is_grinder_machine,
            'is_dismantle_carpentry': site_survey.is_dismantle_carpentry,
            'is_hand_cutter': site_survey.is_hand_cutter,
            'code_pvc_l': site_survey.code_pvc_l,
            'code_pvc_t': site_survey.code_pvc_t,
            'code_pvc_d': site_survey.code_pvc_d,
            'code_alum_1': site_survey.alum_1,
            'code_alum_2': site_survey.alum_2,
            'trim_door': site_survey.trim_door, 
            'edging': site_survey.edging, 
            'is_floor_uneven': site_survey.is_floor_uneven,
            'metal_door': site_survey.metal_door,
            'led_concept': site_survey.led_concept,
            'estimate_total_plywood_needed': site_survey.estimate_total_plywood_needed,
            'attention': site_survey.attention,
            'surveyor_remarks': site_survey.surveyor_remarks,
            'other_details': site_survey.other_details,
            'is_meeting': site_survey.is_request_datetime,  # depend on is_request_datetime
            'is_request_datetime': site_survey.is_request_datetime,
            'duration': site_survey.duration,
        }

        site_survey_sale_id = site_survey.sale_id

        if site_survey_sale_id:
            if site_survey_sale_id.is_touch_up_order:
                data['extra_label'] = 'Touch Up Order'
            elif site_survey_sale_id.is_topup_order:
                data['extra_label'] = 'Add On Order'
            elif site_survey_sale_id.is_repair_order:
                data['extra_label'] = 'Repair Order'
            elif site_survey_sale_id.is_exchange_order:
                data['extra_label'] = 'Exchange Order'
            elif site_survey_sale_id.is_sponsor:
                data['extra_label'] = 'Sponsor Order'
            elif site_survey_sale_id.is_other_order:
                data['extra_label'] = 'Other Order'

        if isDetail:
            data['area_ids'] = [{
                'id': item.id,
                'area_id': {
                    'id': item.area_id.id,
                    'name': item.area_id.name,
                    'type': item.area_id.area_type,
                } if item.area_id else False,
                'area_name': item.area_name,
                'dismantle_vinyl': item.dismantle_vinyl,
                'product_category': {
                    'value': item.product_category_id.id,
                    'label': item.product_category_id.display_name,
                },
                'dismantle_skirting': item.dismantle_skirting,
                'leveling': item.leveling,
                "protection_sheet": item.protection_sheet,
                "shifting_furniture": item.shifting_furniture,
                "clear_rubbish": item.clear_rubbish,
                'is_floor_uneven': item.is_floor_uneven,
                'measurement_data': [{
                    'id': measurement_data.id,
                    'measurement': measurement_data.measurement
                } for measurement_data in item.xf_site_survey_area_item_ids]
            } for item in site_survey.area_ids]
            data['platform_ids'] = [{
                'id': item.id,
                'thickness_of_plywood': item.thickness_of_plywood,
                'area': item.area,
                'height': item.height,
                'full_pcs': item.full_pcs,
                'half_pcs': item.half_pcs,
                'cut_pcs': item.cut_pcs,
            } for item in site_survey.platform_ids]

            data['attachment_ids'] = uploaded_files

            data['floor_plan_image_ids'] = [{
                'id': floor_plan.id,
            } for floor_plan in site_survey.floor_plan_image_ids]

        return data


    def _get_site_survey_domain(self, user, search, salesperson_id, initial_state):
        is_admin = self._check_role(user, 'admin')

        domain = [
            ('state', '!=', 'cancelled'),
        ]

        if salesperson_id and not is_admin:
            domain.extend(['|', ('surveyor_id', '=', int(salesperson_id)), ('salesperson_id', '=', int(salesperson_id))])

        if search:
            domain.append('|')
            domain.append(('name', 'ilike', search))
            domain.append(('jobsite_address', 'ilike', search))

        if initial_state == 'POSTED':
            domain += [('state', '=', 'posted')]
        elif initial_state == 'ONGOING':
            domain += [('state', '=', 'ongoing')]
        elif initial_state == 'COMPLETED':
            domain += [('state', '=', 'completed')]
        elif initial_state == 'DELAYED':
            domain += [('state', '=', 'delayed')]

        return domain

    @http.route('/api/get_all_site_survey', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_site_survey(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            body = json.loads(request.httprequest.data)
            loaded_ids = body.get('loaded_ids')
            search = body.get('search')
            initial_state = body.get('initial_state', False)

            filter_salesperson_id = body.get('salesperson_id', False)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            domain = self._get_site_survey_domain(check_user_access, search, filter_salesperson_id, initial_state)
            
            is_admin = self._check_role(check_user_access, 'admin') 
        
            domain.append(('id', 'not in', loaded_ids))

            LIMIT = int(request.httprequest.args.get('limit', 10))
            order = "is_request_datetime desc, survey_date asc"
            
            if initial_state == 'COMPLETED':
                order = "write_date desc"

            site_survey = request.env['xf.site.survey'].with_user(check_user_access).search(domain, limit=LIMIT, order=order)
            data = []

            for survey in site_survey:
                _prepare_survey_value = self._get_site_survey_value(survey.sudo(), check_user_access)
                _prepare_survey_value['initial_state'] = initial_state
                _prepare_survey_value['is_new'] = False
                data.append(_prepare_survey_value)
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': data,
                'limit': LIMIT,
                'is_admin': is_admin,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
            
    @http.route('/api/get_site_survey_months', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_site_survey_months(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            body = json.loads(request.httprequest.data)
            search = body.get('search')
            initial_state = body.get('initial_state', False)
            filter_salesperson_id = body.get('salesperson_id', False)
            
            limit = int(body.get('limit', 12))
            offset = int(body.get('offset', 0))

            domain = self._get_site_survey_domain(check_user_access, search, filter_salesperson_id, initial_state)
            
            # Using read_group to get months
            # We want to group by survey_date:month
            groups = request.env['xf.site.survey'].with_user(check_user_access).read_group(
                domain=domain,
                fields=['survey_date'],
                groupby=['survey_date:month'],
                lazy=True,
                offset=offset,
                limit=limit,
                orderby='survey_date asc'
            )

            months = []
            for group in groups:
                month_label = group.get('survey_date:month')
                count = group.get('survey_date_count')
                group_domain = group.get('__domain')

                months.append({
                    'month': month_label,
                    'count': count,
                    'domain': group_domain,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': months,
            }, default=date_utils.json_default), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/get_site_survey_days', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_site_survey_days(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            body = json.loads(request.httprequest.data)
            limit = int(body.get('limit', 31))
            offset = int(body.get('offset', 0))
            
            # The client should pass the 'domain' received from the previous step (get_site_survey_months)
            domain = body.get('domain')
            
            if not domain:
                # Fallback: try to construct if parameters are present, 
                # but typically this endpoint expects a base domain from the month group.
                # If no domain is provided, we might return empty or try to respect other filters like 'search' etc.
                # But grouping by day without a month filter might be too broad or not what intended.
                return self.bad_request_response(['domain'])

            groups = request.env['xf.site.survey'].with_user(check_user_access).read_group(
                domain=domain,
                fields=['survey_date'],
                groupby=['survey_date:day'],
                lazy=True,
                offset=offset,
                limit=limit,
                orderby='survey_date asc'
            )

            user_counts_map = {}
            
            user_domain = list(domain) 

            user_domain.append(('salesperson_id', '=', check_user_access.id))
            
            user_groups = request.env['xf.site.survey'].sudo().read_group(
                domain=user_domain,
                fields=['survey_date'],
                groupby=['survey_date:day'],
                lazy=True
            )
            
            user_counts_map = {
                g.get('survey_date:day'): g.get('survey_date_count') 
                for g in user_groups
            }

            days = []
            for group in groups:
                day_label = group.get('survey_date:day')
                total_count = group.get('survey_date_count')
                
                my_count = user_counts_map.get(day_label, 0)

                is_admin_flag = self._check_role(check_user_access, 'admin')
                is_salesperson_flag = self._check_role(check_user_access, 'salesperson')

                days.append({
                    'day': day_label, 
                    'count': total_count,
                    'my_count': my_count,
                    'domain': group.get('__domain'),
                    'is_admin': is_admin_flag,
                    'is_salesperson': is_salesperson_flag,
                    'user_id': check_user_access.id,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': days,
            }, default=date_utils.json_default), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/get_site_survey_day_items', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_site_survey_day_items(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            body = json.loads(request.httprequest.data)
            loaded_ids = body.get('loaded_ids', [])
            limit = int(body.get('limit', 10))
            initial_state = body.get('initial_state', False)
            
            # The client should pass the 'domain' received from the previous step (get_site_survey_days)
            domain = body.get('domain')
            
            if not domain:
                    return self.bad_request_response(['domain'])

            # Apply loaded_ids exclusion on top of the drill-down domain

            is_admin = self._check_role(check_user_access, 'admin') 

            domain.append(('id', 'not in', loaded_ids))

            order = "is_request_datetime desc, survey_date asc"
            if initial_state == 'COMPLETED':
                order = "write_date desc"

            site_surveys = request.env['xf.site.survey'].with_user(check_user_access).search(domain, limit=limit, order=order)
            
            data = []
            for survey in site_surveys:
                _prepare_survey_value = self._get_site_survey_value(survey.sudo(), check_user_access)
                _prepare_survey_value['initial_state'] = initial_state
                _prepare_survey_value['is_new'] = False
                data.append(_prepare_survey_value)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': data,
            }, default=date_utils.json_default), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
            
        
    @http.route('/api/get_create_site_survey_data', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_create_site_survey_data(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            area_master = request.env['xf.area.master'].sudo().search([])
            width_ids = request.env['xf.floor.width'].sudo().search([])
            reason_master_ids = request.env['xf.reason.list.master'].sudo().search([])

            choose_area = []
            width_list = []
            reason_master_list = []

            for reason in reason_master_ids:
                reason_master_list.append({
                    'id': reason.id,
                    'name': reason.name,
                })

            for width in width_ids:
                width_list.append({
                    'id': width.id,
                    'name': width.name,
                })

            for area in area_master:
                choose_area.append({
                    'id': area.id,
                    'name': area.name,
                    'icon': str(area.icon)[2:-1] if area.icon else False,
                    'area_type': area.area_type,
                })
 
            default_contractor_id = request.env['xf.contractor'].sudo().search([('is_default','=', True)], limit=1)
            default_salesperson_id = check_user_access
            default_surveyor_id = int(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id'))
            default_surveyor_id = request.env['res.users'].sudo().browse(default_surveyor_id)

            default_cust_param = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.default_site_survey_customer_id')

            default_customer_data = False
            if default_cust_param:
                def_partner = request.env['res.partner'].sudo().browse(int(default_cust_param))
                if def_partner.exists():
                    default_customer_data = {
                        'id': def_partner.id,
                        'name': def_partner.name,
                        'jobsite_address': def_partner.contact_address_complete or '',
                        'phone': def_partner.phone or '',
                    }

            employee = request.env['hr.employee'].sudo().search(
                [('user_id', '=', default_salesperson_id.id)], limit=1
            )
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'contractor_default_id': {
                    'id': default_contractor_id.id,
                    'name': default_contractor_id.name
                } if default_contractor_id else False,
                'salesperson_default_id': {
                    'id': default_salesperson_id.id,
                    'name': default_salesperson_id.name,
                    'work_phone': employee.work_phone,
                } if default_salesperson_id else False,
                "surveyor_default_id": {
                    'id': default_surveyor_id.id,
                    'name': default_surveyor_id.name,
                } if default_surveyor_id else False,
                "customer_default_id": default_customer_data,
                'choose_area': choose_area,
                'width_list': width_list,
                'reason_master_list': reason_master_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/create_site_survey', auth='none', methods=['POST'], csrf=False, cors="*")
    def create_site_survey(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
                
            data = json.loads(request.httprequest.data)
            customer_id = data.get('customer_id')
            jobsite_address = data.get('jobsite_address')
            contact = data.get('contact', False)
            survey_date_time = data.get('survey_date_time')
            surveyor_id = data.get('surveyor_id')
            salesperson_id = data.get('salesperson_id')
            installation_date = data.get('installation_date')
            padlock_no = data.get('padlock_no')
            contractor_id = data.get('contractor_id')
            remark = data.get('remark')
            survey_date_time = data.get('survey_date_time')

            house_type = data.get('house_type')
            is_dismantle_vinyl = data.get('is_dismantle_vinyl')
            is_dismantle_skirting = data.get('is_dismantle_skirting')
            is_leveling = data.get('is_leveling')
            is_bring_patty = data.get('is_bring_patty')
            is_bring_hand_cutter = data.get('is_bring_hand_cutter')
            is_protection_sheet = data.get('is_protection_sheet')
            is_shifting_furniture = data.get('is_shifting_furniture')
            is_clear_rubbish = data.get('is_clear_rubbish')
            is_grinder_machine = data.get('is_grinder_machine')
            is_dismantle_carpentry = data.get('is_dismantle_carpentry')
            is_hand_cutter = data.get('is_hand_cutter')

            code_pvc_l = data.get('code_pvc_l')
            code_pvc_t = data.get('code_pvc_t')
            code_pvc_d = data.get('code_pvc_d')
            code_alum_1 = data.get('code_alum_1')
            code_alum_2 = data.get('code_alum_2')
            trim_door = data.get('trim_door')
            edging = data.get('edging')
            metal_door = data.get('metal_door')
            is_floor_uneven = data.get('is_floor_uneven')
            measurement_items = data.get('measurement_items')
            platform_items = data.get('platform_items')
            attention = data.get('attention', False)

            surveyor_remarks = data.get('surveyor_remarks', False)
            other_details = data.get('other_details', False)
            is_meeting = data.get('is_meeting', False)
            is_request_datetime = data.get('is_request_datetime', False)
            duration = data.get('duration', False)
            led_concept = data.get('led_concept', False)
            estimate_total_plywood_needed = data.get('estimate_total_plywood_needed', False)

            # Prepare area_ids with proper product_category_id handling
            area_ids_values = []
            for item in measurement_items:
                # Handle product_category_id - can be int or dict with 'value' key
                product_category = item.get('product_category_id')
                if isinstance(product_category, dict):
                    product_category = product_category.get('value')
                
                area_ids_values.append((0, 0, {
                    'area_id': item.get('area_id'),
                    'area_name': item.get('area_name'),
                    'product_category_id': product_category,
                    'dismantle_vinyl': item.get('dismantle_vinyl'),
                    'dismantle_skirting': item.get('dismantle_skirting'),
                    'leveling': item.get('leveling'),
                    'protection_sheet': item.get('protection_sheet'),
                    'shifting_furniture': item.get('shifting_furniture'),
                    'clear_rubbish': item.get('clear_rubbish'),
                    'is_floor_uneven': item.get('is_floor_uneven'),
                    'xf_site_survey_area_item_ids': [(0, 0, {
                        'measurement': measurement_data.get('measurement')
                    }) for measurement_data in item.get('measurement_data')]
                }))

            # Create site survey
            site_survey = request.env['xf.site.survey'].with_user(check_user_access).create({
                'customer_id': customer_id,
                'jobsite_address': jobsite_address,
                'contact': contact,
                'survey_date': self.time_to_utc(datetime.strptime(survey_date_time, '%Y-%m-%d %H:%M:%S'), check_user_access) if survey_date_time else False,
                'surveyor_id': surveyor_id,
                'salesperson_id': salesperson_id,
                'installation_date': self.time_to_utc(datetime.strptime(installation_date, '%Y-%m-%d %H:%M:%S'), check_user_access) if installation_date else False,
                'padlock_no': padlock_no,
                'remark': remark,
                'house_type': house_type,
                'dismantle_vinyl': is_dismantle_vinyl,
                'dismantle_skirting': is_dismantle_skirting,
                'leveling': is_leveling,
                'bring_patty': is_bring_patty,
                'bring_hand_cutter': is_bring_hand_cutter,
                'protection_sheet': is_protection_sheet,
                'shifting_furniture': is_shifting_furniture,
                'clear_rubbish': is_clear_rubbish,
                'is_grinder_machine': is_grinder_machine,
                'is_dismantle_carpentry': is_dismantle_carpentry,
                'is_hand_cutter': is_hand_cutter,
                'code_pvc_l': code_pvc_l,
                'code_pvc_t': code_pvc_t,
                'code_pvc_d': code_pvc_d,
                'alum_1': code_alum_1,
                'alum_2': code_alum_2,
                'trim_door': trim_door,
                'edging': edging,
                'is_floor_uneven': is_floor_uneven,
                'state': 'posted',
                'xf_contractor_id': contractor_id,
                'metal_door': metal_door,
                'led_concept': led_concept,
                'estimate_total_plywood_needed': estimate_total_plywood_needed,
                'attention': attention,
                'area_ids': area_ids_values,
                'surveyor_remarks': surveyor_remarks,
                'other_details': other_details,
                'is_meeting': is_meeting,
                'is_request_datetime': is_request_datetime,
                'duration': duration,
                'platform_ids': [(0, 0, {
                    'thickness_of_plywood': item.get('thickness_of_plywood'),
                    'area': item.get('area'),
                    'height': item.get('height'),
                    'full_pcs': item.get('full_pcs'),
                    'half_pcs': item.get('half_pcs'),
                    'cut_pcs': item.get('cut_pcs'),
                }) for item in platform_items],
            })

            _prepare_survey_value = self._get_site_survey_value(site_survey.sudo(), check_user_access)
            _prepare_survey_value['is_new'] = True

            return Response(json.dumps({ 'code': HTTPStatus.OK.value, 'data': _prepare_survey_value }), status=HTTPStatus.OK.value, content_type='application/json')
                
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_site_survey_detail/<int:survey_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_site_survey_detail(self, survey_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            site_survey = request.env['xf.site.survey'].sudo().browse(survey_id).with_user(check_user_access)

            if site_survey:
                data = self._get_site_survey_value(site_survey.sudo(), check_user_access, isDetail=True)
        
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'data': data
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/update_site_survey/<int:survey>', auth='none', methods=['PUT'], csrf=False, cors="*")
    def update_site_survey(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            customer_id = data.get('customer_id', False)
            jobsite_address = data.get('jobsite_address', False)
            contact = data.get('contact', False)
            survey_date_time = data.get('survey_date_time', False)
            surveyor_id = data.get('surveyor_id', False)
            salesperson_id = data.get('salesperson_id', False)
            installation_date = data.get('installation_date', False)
            padlock_no = data.get('padlock_no', False)
            contractor_id = data.get('contractor_id', False)
            remark = data.get('remark', False)

            house_type = data.get('house_type', False)
            is_dismantle_vinyl = data.get('is_dismantle_vinyl', False)
            is_dismantle_skirting = data.get('is_dismantle_skirting', False)
            is_leveling = data.get('is_leveling', False)
            is_bring_patty = data.get('is_bring_patty', False)
            is_bring_hand_cutter = data.get('is_bring_hand_cutter', False)
            is_protection_sheet = data.get('is_protection_sheet', False)
            is_shifting_furniture = data.get('is_shifting_furniture', False)
            is_clear_rubbish = data.get('is_clear_rubbish', False)
            is_grinder_machine = data.get('is_grinder_machine', False)
            is_dismantle_carpentry = data.get('is_dismantle_carpentry', False)
            is_hand_cutter = data.get('is_hand_cutter', False)

            code_pvc_l = data.get('code_pvc_l', False)
            code_pvc_t = data.get('code_pvc_t', False)
            code_pvc_d = data.get('code_pvc_d', False)
            code_alum_1 = data.get('code_alum_1', False)
            code_alum_2 = data.get('code_alum_2', False)
            trim_door = data.get('trim_door', False)
            edging = data.get('edging', False)
            is_floor_uneven = data.get('is_floor_uneven', False)
            metal_door = data.get('metal_door', False)
            surveyor_remarks = data.get('surveyor_remarks', False)
            other_details = data.get('other_details', False)
            is_meeting = data.get('is_meeting', False)
            is_request_datetime = data.get('is_request_datetime', False)
            duration = data.get('duration', False)

            measurement_items = data.get('measurement_items', False)
            platform_items = data.get('platform_items', [])
            attachment_to_delete_ids = data.get('attachment_to_delete_ids', False)

            led_concept = data.get('led_concept', False)
            estimate_total_plywood_needed = data.get('estimate_total_plywood_needed', False)

            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            if not site_survey:
                return self.not_found_error_response(message='Site survey not found.')
            
            vals = {
                'customer_id': customer_id,
                'jobsite_address': jobsite_address,
                # 'contact': contact,
                'survey_date': self.time_to_utc(datetime.strptime(survey_date_time, '%Y-%m-%d %H:%M:%S'), check_user_access) if survey_date_time else False,
                'surveyor_id': surveyor_id,
                'salesperson_id': salesperson_id,
                # 'installation_date': self.time_to_utc(datetime.strptime(installation_date, '%Y-%m-%d %H:%M:%S'), check_user_access) if installation_date else False,
                'padlock_no': padlock_no,
                'remark': remark,
                'house_type': house_type,
                'dismantle_vinyl': is_dismantle_vinyl,
                'dismantle_skirting': is_dismantle_skirting,
                'leveling': is_leveling,
                'bring_patty': is_bring_patty,
                'bring_hand_cutter': is_bring_hand_cutter,
                'protection_sheet': is_protection_sheet,
                'shifting_furniture': is_shifting_furniture,
                'clear_rubbish': is_clear_rubbish,
                'is_grinder_machine': is_grinder_machine,
                'is_dismantle_carpentry': is_dismantle_carpentry,
                'is_hand_cutter': is_hand_cutter,
                'code_pvc_l': code_pvc_l,
                'code_pvc_t': code_pvc_t,
                'code_pvc_d': code_pvc_d,
                'alum_1': code_alum_1,
                'alum_2': code_alum_2,
                'trim_door': trim_door,
                'edging': edging,
                'is_floor_uneven': is_floor_uneven,
                'xf_contractor_id': contractor_id,
                'metal_door': metal_door,
                'led_concept': led_concept,
                'estimate_total_plywood_needed': estimate_total_plywood_needed,
                'surveyor_remarks': surveyor_remarks,
                'other_details': other_details,
                'is_meeting': is_meeting,
                'is_request_datetime': is_request_datetime,
                'duration': duration,
            }

            if site_survey.surveyor_id.id != surveyor_id:
                vals['surveyor_id'] = surveyor_id
            
            site_survey.with_user(check_user_access).write(vals)

            # Check is any area is deleted
            for area in site_survey.area_ids:
                if area.id not in [item.get('id') for item in measurement_items]:
                    area.with_user(check_user_access).unlink()

            # Check is any platform is deleted
            for platform in site_survey.platform_ids:
                if platform.id not in [item.get('id') for item in platform_items]:
                    platform.with_user(check_user_access).unlink()
                    
            # Update or create area
            for item in measurement_items:
                xf_site_survey_area_id = request.env['xf.site.survey.area'].with_user(check_user_access).browse(item.get('id'))

                # Check is any measurement data deleted
                if xf_site_survey_area_id:
                    for xf_site_survey_area_item_id in xf_site_survey_area_id.xf_site_survey_area_item_ids:
                        if xf_site_survey_area_item_id.id not in [measurement_data.get('id') for measurement_data in item.get('measurement_data')]:
                            xf_site_survey_area_item_id.with_user(check_user_access).unlink()
                
                if isinstance(item.get('id'), int):
                    product_category = item.get('product_category_id') if isinstance(item.get('product_category_id'), int) else item.get('product_category_id').get('value')
                    if xf_site_survey_area_id:
                        xf_site_survey_area_id.with_user(check_user_access).write({
                            'area_id': item.get('area_id'),
                            'area_name': item.get('area_name'),
                            'product_category_id': product_category,
                            'dismantle_vinyl': item.get('dismantle_vinyl'),
                            'dismantle_skirting': item.get('dismantle_skirting'),
                            'leveling': item.get('leveling'),
                            'protection_sheet': item.get('protection_sheet'),
                            'shifting_furniture': item.get('shifting_furniture'),
                            'clear_rubbish': item.get('clear_rubbish'),
                            'is_floor_uneven': item.get('is_floor_uneven'),
                        })
                else:
                    xf_site_survey_area_id = request.env['xf.site.survey.area'].with_user(check_user_access).create({
                        'survey_id': site_survey.id,
                        'area_id': item.get('area_id'),
                        'area_name': item.get('area_name'),
                        'product_category_id': item.get('product_category_id'),
                        'dismantle_vinyl': item.get('dismantle_vinyl'),
                        'dismantle_skirting': item.get('dismantle_skirting'),
                        'leveling': item.get('leveling'),
                        'protection_sheet': item.get('protection_sheet'),
                        'shifting_furniture': item.get('shifting_furniture'),
                        'clear_rubbish': item.get('clear_rubbish'),
                        'is_floor_uneven': item.get('is_floor_uneven'),
                    })
                    

                for measurement_data in item.get('measurement_data'):
                    if isinstance(measurement_data.get('id'), int):
                        xf_site_survey_area_item = request.env['xf.site.survey.area.item'].with_user(check_user_access).browse(measurement_data.get('id'))

                        if xf_site_survey_area_item:
                            xf_site_survey_area_item.write({
                                'measurement': measurement_data.get('measurement')
                            })
                    else:
                        request.env['xf.site.survey.area.item'].with_user(check_user_access).create({
                            'xf_site_survey_area_id': xf_site_survey_area_id.id,
                            'measurement': measurement_data.get('measurement')
                        })

            # Update or create platform
            for platform_item in platform_items:
                if isinstance(platform_item.get('id'), int):
                    platform = request.env['xf.site.survey.platform'].with_user(check_user_access).browse(platform_item.get('id'))
                    platform.with_user(check_user_access).write({
                        'thickness_of_plywood': platform_item.get('thickness_of_plywood'),
                        'area': platform_item.get('area'),
                        'height': platform_item.get('height'),
                        'full_pcs': platform_item.get('full_pcs'),
                        'half_pcs': platform_item.get('half_pcs'),
                        'cut_pcs': platform_item.get('cut_pcs'),
                    })
                else:
                    request.env['xf.site.survey.platform'].with_user(check_user_access).create([{
                        'survey_id': site_survey.id,
                        'thickness_of_plywood': platform_item.get('thickness_of_plywood'),
                        'area': platform_item.get('area'),
                        'height': platform_item.get('height'),
                        'full_pcs': platform_item.get('full_pcs'),
                        'half_pcs': platform_item.get('half_pcs'),
                        'cut_pcs': platform_item.get('cut_pcs'),
                    }])

            if attachment_to_delete_ids:
                for attachment in attachment_to_delete_ids:
                    request.env['sgeede.amazon.object'].with_user(check_user_access).browse(attachment).unlink()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Site survey updated successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
                
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/survey_mark_as_posted/<int:survey>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def survey_mark_as_posted(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            if site_survey:
                site_survey.with_user(check_user_access).write({ 'state': 'posted' })

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Site Survey Mark As Posted Successfully.',
                    'data': {
                        'is_new': True,
                        'id': site_survey.id,
                        'name': site_survey.name,
                        'date': site_survey.survey_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if site_survey.survey_date else False,
                        'customer_id': {
                            'id': site_survey.customer_id.id,
                            'name': site_survey.customer_id.name,
                        } if site_survey.customer_id else False,
                        'contact': site_survey.contact,
                        'address': site_survey.address,
                        'user_id': {
                            'id': site_survey.surveyor_id.id,
                            'name': site_survey.surveyor_id.name,
                        } if site_survey.surveyor_id else False,
                        'salesperson_id': {
                            'id': site_survey.salesperson_id.id,
                            'name': site_survey.salesperson_id.name,
                            'work_phone': site_survey.salesperson_id.employee_id.work_phone if site_survey.salesperson_id.employee_id else False,
                        } if site_survey.salesperson_id else False,
                        'state': site_survey.state,
                    }
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/survey_mark_as_ongoing/<int:survey>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def survey_mark_as_ongoing(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            if site_survey:
                site_survey.with_user(check_user_access).write({ 'state': 'ongoing' })

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Site Survey Mark As On Going Successfully.',
                    'data': {
                        'is_new': True,
                        'id': site_survey.id,
                        'name': site_survey.name,
                        'date': site_survey.survey_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if site_survey.survey_date else False,
                        'customer_id': {
                            'id': site_survey.customer_id.id,
                            'name': site_survey.customer_id.name,
                        } if site_survey.customer_id else False,
                        'contact': site_survey.contact,
                        'address': site_survey.address,
                        'user_id': {
                            'id': site_survey.surveyor_id.id,
                            'name': site_survey.surveyor_id.name,
                        } if site_survey.surveyor_id else False,
                        'salesperson_id': {
                            'id': site_survey.salesperson_id.id,
                            'name': site_survey.salesperson_id.name,
                            'work_phone': site_survey.salesperson_id.employee_id.work_phone if site_survey.salesperson_id.employee_id else False,
                        } if site_survey.salesperson_id else False,
                        'state': site_survey.state
                    }
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/survey_mark_as_completed/<int:survey>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def survey_mark_as_completed(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            if site_survey:
                site_survey.with_user(check_user_access).write({ 'state': 'completed' })

                if site_survey.salesperson_id:
                    summary = "Site Survey Completed"
                    message = f"Survey {site_survey.name} has been marked as completed by {check_user_access.name}."
                    
                    site_survey.sudo().send_notification(
                        recipients=site_survey.salesperson_id, 
                        summary=summary, 
                        message=message
                    )

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Site Survey Mark As Completed Successfully.',
                    'data': {
                        'is_new': True,
                        'id': site_survey.id,
                        'name': site_survey.name,
                        'date': site_survey.survey_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if site_survey.survey_date else False,
                        'customer_id': {
                            'id': site_survey.customer_id.id,
                            'name': site_survey.customer_id.name,
                        } if site_survey.customer_id else False,
                        'contact': site_survey.contact,
                        'address': site_survey.address,
                        'user_id': {
                            'id': site_survey.surveyor_id.id,
                            'name': site_survey.surveyor_id.name,
                        } if site_survey.surveyor_id else False,
                        'salesperson_id': {
                            'id': site_survey.salesperson_id.id,
                            'name': site_survey.salesperson_id.name,
                            'work_phone': site_survey.salesperson_id.employee_id.work_phone if site_survey.salesperson_id.employee_id else False,
                        } if site_survey.salesperson_id else False,
                        'state': site_survey.state
                    }
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/cancel_site_survey/<int:survey>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def cancel_site_survey(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            cancel_reason = data.get('cancel_reason')
            other_reason = data.get('other_reason')
            
            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            missing_request = []

            if site_survey:
                if site_survey.salesperson_id:
                    if not cancel_reason or cancel_reason == 'other' and not other_reason:
                        if not cancel_reason:
                            missing_request.append('cancel_reason')
                        if cancel_reason == 'other' and not other_reason:
                            missing_request.append('other_reason')
                            
                        return self.bad_request_response(missing_request)
                    
                    elif cancel_reason == 'other' and other_reason:
                        reason_label = other_reason
                    elif cancel_reason == 'not_available':
                        reason_label = 'Customer is not available'
                    elif cancel_reason == 'postpone':
                        reason_label = 'Customer asks to postpone'
                    elif cancel_reason == 'wrong_info':
                        reason_label = 'Wrong information from Salesperson'

                    site_survey.with_user(check_user_access).action_cancel_site_survey(reason_label)

                    return Response(json.dumps({
                        'code': HTTPStatus.OK.value,
                        'message': 'Site survey cancelled successfully.',
                    }), status=HTTPStatus.OK.value, content_type='application/json')
                else:
                    return self.forbidden_response(message='You are not allowed to cancel this site survey.')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    def _get_file_upload_memory_percentage(self):
        """
        Get the file upload memory limit from the system configuration.
        """
        file_upload_encoder_memory_limit = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_file_upload_memory_percentage')

        if file_upload_encoder_memory_limit and int(file_upload_encoder_memory_limit) > 0:
            return int(file_upload_encoder_memory_limit)
        else:
            raise ValueError('File upload memory percentage is not set or invalid, please contact your administrator.')

    @http.route('/api/upload_file', auth='none', methods=['POST'], csrf=False, cors="*")
    def upload_file(self, **kw):
        """
        NOTE: Make sure request content type is 'multipart/form-data'
        """
        try:
            file_upload_token = request.httprequest.headers.get('Authorization')
            file_upload_token = self.split_bearer_token(file_upload_token)
            xf_vital_signature_file_upload = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_file_upload')

            if file_upload_token:
                if not xf_vital_signature_file_upload:
                    return self.internal_server_error_response(message='Signature file upload is not set, please contact your administrator.')
                
                # Check refresh token expiration
                try:
                    jwt.decode(file_upload_token, xf_vital_signature_file_upload, algorithms=["HS256"])
                except jwt.ExpiredSignatureError:
                    return self.unauthorized_response(message='File upload token has expired.')
                except jwt.InvalidTokenError:
                    return self.unauthorized_response(message='Invalid file upload token.')
            else:
                return self.bad_request_response(['Authorization'])
                
            index = 0

            file_upload_encoder_memory_limit = self._get_file_upload_memory_percentage()
            file_upload_encoder_memory_size = int(SYSTEM_TOTAL_BYTES_MEMORY / 100 * file_upload_encoder_memory_limit)

            for attachment in kw:
                if kw.get(f"attachments[{index}][file]"):
                    file_content = base64.b64encode(kw.get(f"attachments[{index}][file]").read(file_upload_encoder_memory_size))
                    name = kw.get(f"attachments[{index}][name]")
                    
                    request.env['ir.attachment'].sudo().create({
                        'name': name,
                        'datas': file_content,
                        'res_model': kw.get('res_model'),
                        'res_id': kw.get('res_id'),
                    })
                    index += 1

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'File uploaded successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
                                
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/site_survey_create_so', auth='none', methods=['POST'], csrf=False, cors="*")
    def site_survey_create_so(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            survey = data.get('id')

            if not survey:
                return self.bad_request_response(['id'])

            site_survey = request.env['xf.site.survey'].sudo().browse(survey)
            
            if site_survey:
                site_survey.with_user(check_user_access).action_create_sale_order_id()

                return Response(json.dumps({
                    'code': HTTPStatus.CREATED.value,
                    'message': 'Sale order created successfully.',
                }), status=HTTPStatus.CREATED.value, content_type='application/json')
            else:    
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/site_survey_reschedule_date/<int:survey>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def site_survey_reschedule_date(self, survey, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)

            site_survey = request.env['xf.site.survey'].sudo().browse(survey)

            reason_id = data.get('reason_id')
            reschedule_text_reason = data.get('reschedule_text_reason')
            reschedule_date = data.get('reschedule_date')
            reschedule_name = data.get('reschedule_name')

            missing_request = []

            if not reschedule_date or not reschedule_name or not reason_id:
                if not reschedule_date:
                    missing_request.append('reschedule_date')
                if not reschedule_name:
                    missing_request.append('reschedule_name')
                if not reason_id:
                    missing_request.append('reason_id')
                
                return self.bad_request_response(missing_request)

            parsed_reschedule_date = self.time_to_utc(datetime.strptime(reschedule_date, '%Y-%m-%d %H:%M:%S'), check_user_access)
            reschedule_reason_id = request.env['xf.reason.list.master'].browse(reason_id)
            
            if site_survey:
                reason = f"{reschedule_reason_id.name}. {reschedule_text_reason + '.' if reschedule_text_reason else ''}"

                if reschedule_name == 'Installation Reschedule':
                    site_survey.with_context(reschedule_reason=reason).with_user(check_user_access).write({
                        'installation_date': parsed_reschedule_date
                    })
                elif reschedule_name == 'Survey Reschedule':
                    site_survey.with_context(reschedule_reason=reason).with_user(check_user_access).write({
                        'survey_date': parsed_reschedule_date
                    })
                
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Site survey date rescheduled successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Site survey not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_reschedule_date/<int:project_task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_reschedule_date(self, project_task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)

            project_task = request.env['project.task'].sudo().browse(project_task_id)

            reason_id = data.get('reason_id')
            reschedule_text_reason = data.get('reschedule_text_reason')
            reschedule_date = data.get('reschedule_date')
            reschedule_name = data.get('reschedule_name')

            missing_request = []

            if not reschedule_date or not reschedule_name or not reason_id:
                if not reschedule_date:
                    missing_request.append('reschedule_date')
                if not reschedule_name:
                    missing_request.append('reschedule_name')
                if not reason_id:
                    missing_request.append('reason_id')
                
                return self.bad_request_response(missing_request)

            parsed_reschedule_date = self.time_to_utc(datetime.strptime(reschedule_date, '%Y-%m-%d %H:%M:%S'), check_user_access)
            reschedule_reason_id = request.env['xf.reason.list.master'].browse(reason_id)
            
            if project_task:
                reason = f"{reschedule_reason_id.name}. {reschedule_text_reason + '.' if reschedule_text_reason else ''}"

                if project_task.project_task_type == 'installation':
                    project_task.with_context(reschedule_reason=reason).sudo().write({
                        'installation_date': parsed_reschedule_date
                    })
                elif project_task.project_task_type == 'delivery':
                    project_task.with_context(reschedule_reason=reason).sudo().write({
                        'delivery_date': parsed_reschedule_date
                    })
                
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Project Task date rescheduled successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Project Task not found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    def _strip_datetime_from_description(self, description):
        if not description:
            return description
        cleaned = str(description)
        cleaned = re.sub(r'((?:^|<p>))\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] ', r'\1', cleaned, flags=re.MULTILINE | re.IGNORECASE)
        cleaned = re.sub(r'<(?!br\s*/?>)([^>]+)>', '', cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

    def _get_project_task_value(self, project_task, user, isDetail=False):
        def _subtask_driver_json(subtask):
            driver = subtask.driver_id
            return {'id': driver.id, 'name': driver.name} if driver else False

        price_unit = 0
        default_amount = float(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_amount'))
        
        if default_amount:
            price_unit = default_amount
        
        project_timer = request.env['timer.timer'].sudo().search([
            ('res_id', '=', project_task.id),
            ('res_model', '=', 'project.task')
        ], limit=1, order='id desc')

        is_show_button_start = False
        is_show_button_stop = False
        is_show_button_pause = False
        is_show_button_resume = False
        is_show_button_mark_as_done = False
        state = ''
        is_postpone_task = False
        
        if project_task.state in ['05_postpone', '07_continue_next_time']:
            is_postpone_task = True
            state = dict(project_task._fields['state'].selection).get(project_task.previous_state)
        else:
            state = dict(project_task._fields['state'].selection).get(project_task.state)

        if project_timer:
            if project_timer.timer_pause:
                is_show_button_resume = True
                is_show_button_stop = True
            elif project_timer.is_timer_running:
                is_show_button_pause = True
                is_show_button_stop = True
            else:
                is_show_button_start = True
                is_show_button_mark_as_done = True
        else:
            is_show_button_start = True
            is_show_button_mark_as_done = True

        order_lines = []

        for line in project_task.sale_line_id.order_id.order_line:
            order_lines.append({
                'product_id': {
                    'id': line.product_id.id,
                    'name': line.product_id.display_name,
                    'virtual_available': line.product_id.qty_available,
                    'uom_ids': [
                        {
                            'id': uom.id,
                            'name': uom.name
                        }
                    for uom in line.product_id.uom_id.category_id.uom_ids] 
                },
                'sqft': line.sqft,
                'area': line.area,
                'quantity': line.product_uom_qty,
                'price_unit': line.price_unit,
                'product_uom': {
                    'id': line.product_uom.id,
                    'name': line.product_uom.name,
                },
            })

        uploaded_files = self.get_objects('project.task', project_task.id, user)

        data = {
            'id': project_task.id,
            'name': project_task.name,
            'customer_id': {
                'id': project_task.partner_id.id,
                'name': project_task.partner_id.name,
                'address': project_task.partner_id.without_company_contact_address(),
            } if project_task.partner_id else False,
            'address': project_task.jobsite_address,
            'jobsite_address': project_task.jobsite_address,
            'padlock_no': project_task.padlock_no,
            'laying_direction': project_task.laying_direction,
            'partner_phone': project_task.partner_phone,
            'salesperson_phone': project_task.salesperson_id.employee_id.work_phone if project_task.salesperson_id else False,
            'salesperson_name': project_task.salesperson_id.employee_id.name if project_task.salesperson_id else False,
            'sale_id': {
                'id': project_task.sale_order_id.id,
                'name': project_task.sale_order_id.name
            } if project_task.sale_order_id else False,
            'contractor_id': {
                'id': project_task.xf_contractor_id.id,
                'name': project_task.xf_contractor_id.name
            } if project_task.xf_contractor_id else False,
            'state': state,
            'remark': self._strip_datetime_from_description(project_task.description),
            'task_type': project_task.project_task_type,
            'touchup_amount': price_unit,
            'display_timer_stop': project_task.timer_start,
            'display_create_invoice_primary': project_task.display_create_invoice_primary,
            'display_mark_as_done_secondary': project_task.display_mark_as_done_secondary,
            'is_admin': self._check_role(user, 'admin'),
            'is_show_button_start': is_show_button_start,
            'is_show_button_stop': is_show_button_stop,
            'is_show_button_pause': is_show_button_pause,
            'is_show_button_resume': is_show_button_resume,
            'is_show_button_mark_as_done': is_show_button_mark_as_done,
            'order_lines': order_lines,
            'is_touch_up_order': project_task.is_touchup_order,
            'touch_up_reason': project_task.touch_up_reason,
            'is_topup_order': project_task.is_topup_order,
            'is_postpone_task': is_postpone_task,
            'attention': project_task.attention,
            'installation_day': project_task.installation_day,
            'current_subtask_id': False,
            'xf_project_subtask_ids': [],
            'xf_project_task_remarks_ids': [],
            'is_floor_uneven': project_task.is_floor_uneven,
            'is_exchange_order': project_task.sale_order_id.is_exchange_order,
            'exchange_reason': project_task.sale_order_id.exchange_reason,
            'is_bring_together': project_task.sale_order_id.is_bring_together,
            'is_done_self_leveling_or_cement_screed': project_task.is_done_self_leveling_or_cement_screed,
        }
        
        if project_task.sale_order_id:
            if project_task.sale_order_id.is_touch_up_order:
                data['extra_label'] = 'Touch Up Order'
            elif project_task.sale_order_id.is_topup_order:
                data['extra_label'] = 'Add On Order'
            elif project_task.sale_order_id.is_repair_order:
                data['extra_label'] = 'Repair Order'
            elif project_task.sale_order_id.is_exchange_order:
                data['extra_label'] = 'Exchange Order'
            elif project_task.sale_order_id.is_sponsor:
                data['extra_label'] = 'Sponsor Order'
            elif project_task.sale_order_id.is_other_order:
                data['extra_label'] = 'Other Order'
            elif project_task.sale_order_id.is_bring_together:
                data['extra_label'] = 'Bring Together'

        admin_user_id = int(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installer_admin'))
        admin_user_id = request.env['res.users'].browse(admin_user_id)


        def _is_admin_material_usage(usage, user_id):
            if (user_id.subcon.code == 'INTERNAL' and usage.user_id.subcon.code != 'INTERNAL') or (user_id.subcon.code == 'EXTERNAL' and user_id.id != usage.user_id.id):
                return True

            return False

        if isDetail:
            data['materials'] = [{
                'id': material.id,
                'product_id': {
                    'id': material.product_id.id,
                    'name': material.product_id.display_name,
                    'qty': project_task.sale_order_id.with_user(user).get_ordered_and_delivered_product(material.product_id.id),
                    'uom': material.product_uom_qty.name,
                },
                'supply_type': {
                    'id': material.supply_install_id.id,
                    'name': material.supply_install_id.name,
                },
                'sqft': material.sqft,
                'area': material.area,
                'balance_qty': material.quantity - material.used_qty,
                'quantity': material.quantity,
                'used_qty': material.used_qty,
                'product_uom_qty': {
                    'id': material.product_uom_qty.id,
                    'name': material.product_uom_qty.name
                },
                'return_ids': material.return_ids.ids,
                'material_usage_ids': [{
                    'id': usage.id,
                    'user_id': {
                        'id': admin_user_id.id if _is_admin_material_usage(usage, user) else usage.user_id.id,
                        'name': admin_user_id.name if _is_admin_material_usage(usage, user) else usage.user_id.name,
                    },
                    'used_qty': usage.used_qty,
                    'create_date': usage.create_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if usage.create_date else False,
                } for usage in material.material_usage_ids],
            } for material in project_task.xingfloor_project_task_materials_ids if not material.is_self_collect] if project_task.xingfloor_project_task_materials_ids else []

            data['attachment_ids'] = uploaded_files

            data['floor_plan_image_ids'] = [{
                'id': image.id,
            } for image in project_task.floor_plan_image_ids]

            xf_project_subtask_ids = project_task.xf_project_subtask_ids.filtered(lambda x: user.id in x.user_ids.ids)

            if xf_project_subtask_ids:
                data['current_subtask_id'] = {
                    'id': xf_project_subtask_ids[0].id if xf_project_subtask_ids else False,
                    'name': xf_project_subtask_ids[0].name if xf_project_subtask_ids else False,
                    'user_ids': [{
                        'id': user.id,
                        'installer': user.name,
                    } for user in xf_project_subtask_ids[0].user_ids] if xf_project_subtask_ids else [],
                    'date_type': xf_project_subtask_ids[0].date_type if xf_project_subtask_ids else False,
                    'date_deadline': xf_project_subtask_ids[0].date_deadline.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if xf_project_subtask_ids and xf_project_subtask_ids[0].date_deadline else False,
                    # 'date_deadline_to': xf_project_subtask_ids[0].date_deadline_to.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if xf_project_subtask_ids and xf_project_subtask_ids[0].date_deadline_to else False,
                    'progress': xf_project_subtask_ids[0].progress if xf_project_subtask_ids else 0,
                    'state': xf_project_subtask_ids[0].state if xf_project_subtask_ids else False,
                    'driver_id': _subtask_driver_json(xf_project_subtask_ids[0]) if xf_project_subtask_ids else False,
                }

                data['xf_project_subtask_ids'] = [{
                    'id': subtask.id,
                    'name': subtask.name,
                    'user_ids': [{
                        'id': user.id,
                        'name': user.name,
                    } for user in subtask.user_ids.filtered(lambda x: x.subcon.code == user.subcon.code)],
                    'date_type': subtask.date_type,
                    'date_deadline': subtask.date_deadline.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if subtask.date_deadline else False,
                    # 'date_deadline_to': subtask.date_deadline_to.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if subtask.date_deadline_to else False,
                    'progress': subtask.progress,
                    'state': subtask.state,
                    'driver_id': _subtask_driver_json(subtask),
                    'xf_project_subtask_line_ids': [{
                        'id': line.id,
                        'user_id': {
                            'id': line.user_id.id,
                            'name': line.user_id.name,
                        } if line.user_id else None,
                        'set_done': line.set_done,
                    } for line in subtask.xf_project_subtask_line_ids.filtered(lambda x: x.user_id.subcon.code == user.subcon.code)]
                } for subtask in xf_project_subtask_ids]

            xf_project_task_remarks = project_task.xf_project_task_remarks_ids

            if xf_project_task_remarks:
                data['xf_project_task_remarks_ids'] = [{
                    'id': remark.id,
                    'user_id': {
                        'id': remark.user_id.id,
                        'name': remark.user_id.name,
                    } if remark.user_id else None,
                    'remark_text': remark.remark_text,
                    'create_date': remark.create_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if remark.create_date else False,
                    'is_readonly': remark.user_id.id != user.id
                } for remark in xf_project_task_remarks]

            bring_together_order_lines = project_task.sale_order_id.order_line.filtered(
                lambda sol: sol.is_bring_together
            )

            bring_together_order_lines_array = []
            for sol in bring_together_order_lines:
                reference_uom_id = sol.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
                
                bring_together_order_lines_array.append({
                    'id': sol.id,
                    'product_template_id': {
                        'id': sol.product_template_id.id,
                        'name': sol.product_template_id.name
                    },
                    'quantity': sol.product_uom._compute_quantity(sol.product_uom_qty, reference_uom_id),
                    'bring_together_quantity': sol.bring_together_quantity,
                    'uom_id': {
                        'id': reference_uom_id.id,
                        'name': reference_uom_id.name
                    }
                })

            data['bring_together_order_lines'] = bring_together_order_lines_array

        return data 
        
    def _get_project_task_state(self, project_task):
        actual_state = project_task.state
                
        if actual_state == '1_done':
            state = "Done"
        elif actual_state == '01_in_progress':
            state = "In Progress"
        # elif actual_state == '05_postpone':
        #     state = "Postponed"
        elif actual_state == '06_postpone_requested':
            state = "Postpone Requested"
        # elif actual_state == '07_continue_next_time':
        #     state = "Continue Next Time"
        elif actual_state == '08_continue_next_time_requested':
            state = "Continue Next Time Requested"
        else:
            state = "Posted"

        return state

    @http.route('/api/get_all_project_task', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_project_task(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)

            loaded_ids = data.get('loaded_ids')
            search = data.get('search')
            project_task_type = data.get('project_task_type')
            initial_state = data.get('initial_state')
            
            is_admin = self._check_role(check_user_access, 'admin')
            is_salesperson = self._check_role(check_user_access, 'salesperson')

            if not project_task_type:
                return self.bad_request_response(['project_task_type'])

            domain = [
                ('id', 'not in', loaded_ids), 
                ('project_task_id.project_task_type', '=', project_task_type),
                ('project_task_id.is_reserve_order', '=', False),
            ]

            if not is_admin and not is_salesperson:
                team_leader_config = request.env['xf.installer.team'].sudo().search([('team_leader_id', '=', check_user_access.id)])
                
                if team_leader_config:
                    domain.append(('user_ids', 'in', team_leader_config.member_ids.ids))
                else:
                    domain.append(('user_ids', 'in', [check_user_access.id]))

            if search != "":
                domain.append('|')
                domain.append(('project_task_id.name', 'ilike', search))
                domain.append(('project_task_id.jobsite_address', 'ilike', search))

            LIMIT = int(request.httprequest.args.get('limit', 10))
            
            project_list = []

            start_date_time, end_date_time, current_date_time, current_date, next_date_start_date_time = self._get_current_date_time(check_user_access)

            xf_project_subtask_ids_domain = []

            state = ""

            if initial_state == 'POSTED':
                lines_domain = [
                    '|',
                    ('xf_project_subtask_id.date_deadline', '<', start_date_time),
                    ('xf_project_subtask_id.date_deadline', '>', next_date_start_date_time),
                    ('is_done', '=', False),
                ]
                if not is_admin:
                    lines_domain.append(('user_id', '=', check_user_access.id))

                if not is_salesperson:
                    lines = request.env['xf.project.subtask.line'].sudo().search(lines_domain)
                    xf_project_subtask_ids_domain = lines.mapped('xf_project_subtask_id').ids

                state = 'Posted'

            elif initial_state == 'ONGOING':
                lines_domain = [
                    ('is_done', '=', False),
                    ('xf_project_subtask_id.date_deadline', '>=', start_date_time),
                    ('xf_project_subtask_id.date_deadline', '<', next_date_start_date_time)
                ]
                if not is_admin:
                    lines_domain.append(('user_id', '=', check_user_access.id))
                
                if not is_salesperson:
                    lines = request.env['xf.project.subtask.line'].sudo().search(lines_domain)
                    xf_project_subtask_ids_domain = lines.mapped('xf_project_subtask_id').ids

                state = 'On Going'

            elif initial_state == 'TODAY':
                lines_domain = [
                    ('is_done', '=', False),
                    ('xf_project_subtask_id.date_deadline', '>=', start_date_time),
                    ('xf_project_subtask_id.date_deadline', '<', next_date_start_date_time)
                ]
                if not is_admin:
                    lines_domain.append(('user_id', '=', check_user_access.id))

                if not is_salesperson:
                    lines = request.env['xf.project.subtask.line'].sudo().search(lines_domain)
                    xf_project_subtask_ids_domain = lines.mapped('xf_project_subtask_id').ids

                state = 'Today'

            elif initial_state == 'COMPLETE':
                lines_domain = [
                    ('is_done', '=', True),
                ]
                if not is_admin:
                    lines_domain.append(('user_id', '=', check_user_access.id))

                if not is_salesperson:
                    lines = request.env['xf.project.subtask.line'].sudo().search(lines_domain)
                    xf_project_subtask_ids_domain = lines.mapped('xf_project_subtask_id').ids

                state = 'Completed'

            if is_salesperson:
                domain.append(('project_task_id.salesperson_id', '=', check_user_access.id))
            elif initial_state:
                domain.append(('id', 'in', xf_project_subtask_ids_domain))

            xf_project_subtask_ids = request.env['xf.project.subtask'].sudo().search(domain, limit=LIMIT, order='date_deadline desc')

            for subtask in xf_project_subtask_ids:
                project_data = {
                    'id': subtask.id,
                    'project_task_id': subtask.project_task_id.id,
                    'name': subtask.project_task_id.name,
                    'customer_id': {
                        'id': subtask.project_task_id.partner_id.id,
                        'name': subtask.project_task_id.partner_id.name,
                        'address': subtask.project_task_id.partner_id.street,
                    },
                    'visible_address': subtask.project_task_id.jobsite_address,
                    'jobsite_address': subtask.project_task_id.jobsite_address,
                    'state': state,
                    'is_touch_up_order': subtask.project_task_id.is_touchup_order,
                    'is_topup_order': subtask.project_task_id.is_topup_order,
                    'extra_label': '',
                    'initial_state': initial_state,
                    'driver_id': {
                        'id': subtask.driver_id.id,
                        'name': subtask.driver_id.name
                    } if subtask.driver_id else False,
                }

                if subtask.project_task_id.sale_order_id:
                    if subtask.project_task_id.sale_order_id.is_touch_up_order:
                        project_data['extra_label'] = 'Touch Up Order'
                    elif subtask.project_task_id.sale_order_id.is_topup_order:
                        project_data['extra_label'] = 'Add On Order'
                    elif subtask.project_task_id.sale_order_id.is_repair_order:
                        project_data['extra_label'] = 'Repair Order'
                    elif subtask.project_task_id.sale_order_id.is_exchange_order:
                        project_data['extra_label'] = 'Exchange Order'
                    elif subtask.project_task_id.sale_order_id.is_sponsor:
                        project_data['extra_label'] = 'Sponsor Order'
                    elif subtask.project_task_id.sale_order_id.is_other_order:
                        project_data['extra_label'] = 'Other Order'
                    elif subtask.project_task_id.sale_order_id.is_bring_together:
                        project_data['important_label'] = 'Bring Together'

                installer_list = []

                for subtask_user in subtask.user_ids:
                    if (check_user_access.subcon.code == 'INTERNAL' and check_user_access.subcon.code != subtask_user.subcon.code) or (check_user_access.subcon.code == 'EXTERNAL' and check_user_access.id != subtask_user.id):
                        continue

                    installer_list.append({
                        'id': subtask_user.id,
                        'name': subtask_user.name,
                    })
                
                project_data['date'] = subtask.date_deadline.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if subtask.date_deadline else False
                project_data['user_ids'] = installer_list

                if subtask.project_task_id.is_postpone:
                    project_data['important_label'] = 'Postpone'

                project_list.append(project_data)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': project_list,
                'limit': LIMIT,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/set_subtask_line_done', type='json', auth='none', methods=['POST'], csrf=False, cors="*")
    def set_subtask_line_done(self, **kwargs):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            user = request.env['res.users'].sudo().get_user_by_token(token)

            if not isinstance(user, models.Model):
                return self.unauthorized_response()

            raw_data = request.httprequest.get_data().decode('utf-8')
            data = json.loads(raw_data)

            subtask_line_id = data.get('subtask_line_id')
            set_done_value = data.get('set_done')


            if subtask_line_id is None or set_done_value is None:
                return self.bad_request_response(['subtask_line_id', 'set_done'])

            subtask_line = request.env['xf.project.subtask.line'].with_user(user).browse(subtask_line_id)
            
            try:
                subtask_line.ensure_one()
            except Exception as e:
                return self.bad_request_response(['subtask_line_id'])

            if not subtask_line.exists():
                return self.bad_request_response(['subtask_line_id'])

            subtask_line.write({
                'set_done': bool(set_done_value),
                'is_done': bool(set_done_value),    
            })

            response = {
                'code': HTTPStatus.OK.value,
                'message': 'Subtask line status updated successfully.',
                'data': {
                    'subtask_line_id': subtask_line.id,
                    'set_done': subtask_line.set_done,
                    'is_done': subtask_line.is_done,
                }
            }

            return Response(
                json.dumps(response),
                status=HTTPStatus.OK.value,
                content_type='application/json'
            )

        except Exception as e:
            _logger.error(f"Exception in set_subtask_line_done: {str(e)}", exc_info=True)
            return self.internal_server_error_response(message=str(e))

        except Exception as e:
            _logger.error(f"Exception in set_subtask_line_done: {str(e)}", exc_info=True)
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_project_task_detail/<int:project_task_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_project_task_detail(self, project_task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            project_task = request.env['project.task'].with_user(check_user_access).browse(project_task_id)
            
            if project_task:
                xf_touchup_product_id = int(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_touchup_product_id'))

                if not xf_touchup_product_id:
                    raise ValidationError("Please define default touch up product first!, Please contact your administrator.")
                
                data = self._get_project_task_value(project_task, check_user_access, isDetail=True)

                if project_task.project_task_type == 'delivery':
                    data['delivery_date'] = project_task.delivery_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if project_task.delivery_date else False
                    data['user_id'] = {
                        'id': project_task.driver_id.id,
                        'name': project_task.driver_id.name,
                    } if project_task.driver_id else False
                    data['do_installation'] = project_task.do_installation
                elif project_task.project_task_type == 'installation':
                    data['date'] = project_task.installation_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if project_task.installation_date else False
                    data['user_ids'] = [{
                        'id': installer.id,
                        'name': installer.name,
                    } for installer in project_task.installer_ids] if project_task.installer_ids else []

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'data': data
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Project task not found')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/update_project_task/<int:project_task_id>', auth='none', methods=['PUT'], csrf=False, cors="*")
    def update_project_task(self, project_task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            partner_id = data.get('partner_id', False)
            jobsite_address = data.get('jobsite_address', False)
            partner_phone = data.get('partner_phone', False)
            driver_id = data.get('driver_id', False)
            do_installation = data.get('do_installation', False)
            installer_ids = data.get('installer_ids', False)
            contractor_id = data.get('contractor_id', False)
            remark = data.get('remark', False)
            materials = data.get('materials', [])
            attachment_to_delete_ids = data.get('attachment_to_delete_ids', False)
            is_floor_uneven = data.get('is_floor_uneven', False)
            is_bring_together = data.get('is_bring_together', False)
            bring_together_reason = data.get('bring_together_reason', False)
            is_done_self_leveling_or_cement_screed = data.get('is_done_self_leveling_or_cement_screed', False)

            project_task = request.env['project.task'].sudo().browse(project_task_id)

            if not project_task:
                return self.not_found_error_response(message='Project Task not found.')
            
            vals = {
                'partner_id': partner_id,
                'jobsite_address': jobsite_address,
                'xf_contractor_id': contractor_id,
                'description': remark,
                'is_floor_uneven': is_floor_uneven,
                'is_bring_together': is_bring_together,
                'bring_together_reason': bring_together_reason,
                'is_done_self_leveling_or_cement_screed': is_done_self_leveling_or_cement_screed,
                'xingfloor_project_task_materials_ids': [(1, material.get('id'), {
                    'used_qty': material.get('used_qty', 0),
                }) for material in materials] if materials else []
            }
            
            if project_task.project_task_type == 'delivery' and project_task.do_installation != do_installation:
                vals['do_installation'] = do_installation
            if project_task.project_task_type == 'delivery' and project_task.driver_id.id != driver_id:
                vals['driver_id'] = driver_id
            elif project_task.project_task_type == 'installation' and installer_ids:
                vals['installer_ids'] = installer_ids

            with request.env.cr.savepoint():
                project_task.with_user(check_user_access).write(vals)

            # for material in materials:
            # 	material_id = request.env['xingfloor.project.task.material'].with_user(check_user_access).browse(material.get('id'))
            # 	# if material_id.used_qty != material.get('used_qty'):
            # 		material_id.with_user(check_user_access).write({
            # 			'id': material.get('id'),
            # 			'used_qty': material.get('used_qty'),
            # 		})

            if attachment_to_delete_ids:
                for attachment in attachment_to_delete_ids:
                    request.env['sgeede.amazon.object'].sudo().browse(attachment).unlink()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task updated successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
                
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    def _get_res_partner_value(self, partner, isDetail=False):
        data = {
            'id': partner.id,
            'name': partner.name,
            'address': partner.contact_address_complete,
            'jobsite_address': partner.jobsite_address,
            'phone': partner.phone,
        }

        return data
        
    @http.route('/api/get_res_partner_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_res_partner_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            domain = [('name', 'ilike', kw.get('search', '')), ('salesperson_ids', 'in', [check_user_access.id])]

            partner_ids = request.env['res.partner'].with_user(check_user_access).search(domain)

            partner_list = []

            for partner in partner_ids:
                partner_list.append(self._get_res_partner_value(partner))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': partner_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_res_partner', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_res_partner(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            # if survey.salesperson_id:
            #     user_type = self.env.user.xf_user_type_ids.mapped('type')
            #     partners = self.env['res.partner'].sudo().search([('parent_id', '=', False)])
            #     if user_type and 'salesperson' in user_type:
            #         partner = self.env['res.partner']

            #     child_ids = self.env['res.partner'].sudo().search([
            #         ('has_salesperson', '=', True),
            #         ('salesperson_ids', 'in', [self.env.user.id])
            #     ])
            #     parent_ids = child_ids.mapped('parent_id.id')
            #     parents = self.env['res.partner'].sudo().search([
            #         ('salesperson_ids', '=', False),
            #         ('company_type', '=', 'person')
            #     ])
            #     partner_list = list(set(parent_ids + parents.ids + child_ids.ids))
            #     partners = self.env['res.partner'].sudo().search([('id', 'in', partner_list)])
            #     survey.partners = partners
            # else:
            #     survey.partners = False

            partner_ids = request.env['res.partner'].with_user(check_user_access).search([
                ('name', '!=', False),
                ('salesperson_ids', 'in', [check_user_access.id])
            ], order="id desc", limit=10)

            partner_list = []

            for partner in partner_ids:
                partner_list.append(self._get_res_partner_value(partner))
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': partner_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    def _get_res_users_value(self, user, isDetail=False):
        data = {
            'id': user.id,
            'name': user.name,
            'address': user.contact_address_complete,
            'jobsite_address': user.jobsite_address,
            'user_type': user.xf_user_type_ids.mapped('type'),
        }

        return data
    
    @http.route('/api/get_surveyors_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_surveyors_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            domain = [('name', 'ilike', kw.get('search', ''))]
            surveyor_ids = request.env['res.users'].with_user(check_user_access).search(domain)

            available_users = request.env['res.users'].with_context(surveyor=True).sudo().get_available_users(['surveyor', 'salesperson'])
            default_surveyor_id = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id')
            default_surveyor_id = int(default_surveyor_id) if default_surveyor_id else False

            if not isinstance(available_users, models.BaseModel):
                available_users = request.env['res.users'].browse(available_users)
            
            users = []

            if default_surveyor_id:
                default_user = request.env['res.users'].browse(default_surveyor_id)
                users = available_users | default_user
            else:
                users = available_users

            surveyor_ids = surveyor_ids.filtered(lambda s: s.id in users.ids + [check_user_access.id])
            partner_list = []
            
            for surveyor in surveyor_ids:
                partner_list.append(self._get_res_partner_value(surveyor))
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': partner_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
    
    @http.route('/api/get_latest_surveyors', auth="none", method=['GET'], csrf=False, cors="*")
    def get_lastest_surveyors(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            env = request.env(user=check_user_access.id)

            available_users = request.env['res.users'].with_context(surveyor=True).sudo().get_available_users(['surveyor', 'salesperson'])
            default_surveyor_id = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_get_default_surveyor_user_id')
            default_surveyor_id = int(default_surveyor_id) if default_surveyor_id else False

            if not isinstance(available_users, models.BaseModel):
                available_users = env['res.users'].browse(available_users)
            
            user_ids = []

            if default_surveyor_id:
                default_user = env['res.users'].browse(default_surveyor_id)
                user_ids = available_users | default_user
            else:
                user_ids = available_users
            
            user_list = []
            
            for user in user_ids:
                user_list.append(self._get_res_users_value(user, env))
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': user_list
            }), status=HTTPStatus.OK.value, content_type='application/json')   
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    def _get_res_users_value(self, user, env, isDetail=False):

        data = {
            'id': user.id,
            'name': user.name,
            'work_phone': user.work_phone,
            'address': user.contact_address_complete,
            'jobsite_address': user.jobsite_address,
            'user_type': user.xf_user_type_ids.mapped('type'),
        }
        return data
        
    @http.route('/api/get_res_users_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_res_user_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            request_type = kw.get('type', False)
            user_type = False
            
            if request_type:
                user_type = request_type.split(',')
                
            domain = [
                ('name', 'ilike', kw.get('search', ''))
            ]

            if user_type:
                domain.append(('xf_user_type_ids.type', 'in', user_type))

            user_ids = request.env['res.users'].sudo().search(domain)

            user_list = []

            for user in user_ids:
                user_list.append(self._get_res_users_value(user))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': user_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_res_users', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_res_users(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            env = request.env(user=check_user_access.id)

            request_type = kw.get('type', False)
            user_type = False
            
            if request_type:
                user_type = request_type.split(',')
                
            domain = [
                ('name', '!=', False),
            ]
            if user_type:
                domain.append(('xf_user_type_ids.type', 'in', user_type))

            user_ids = env['res.users'].sudo().search(domain, limit=10, order="id desc")
            user_list = []

            for user in user_ids:
                user_list.append(self._get_res_users_value(user, env))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': user_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    def _get_res_company_value(self, company, isDetail=False):
        data = {
            'id': company.id,
            'name': company.name,
        }

        return data

    @http.route('/api/get_res_company_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_res_company_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            company_ids = request.env['res.company'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            company_list = []

            for company in company_ids:
                company_list.append(self._get_res_company_value(company))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': company_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_res_company', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_res_company(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            company_ids = request.env['res.company'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            company_list = []

            for company in company_ids:
                company_list.append(self._get_res_company_value(company))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': company_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    def _get_sale_order_value(self, sale_order, isDetail=False):
        data = {
            'id': sale_order.id,
            'name': sale_order.name,
        }

        return data

    @http.route('/api/get_sale_order_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_sale_order_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            sale_order_ids = request.env['sale.order'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            sale_order_list = []

            for sale_order in sale_order_ids:
                sale_order_list.append(self._get_sale_order_value(sale_order))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': sale_order_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_sale_order', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_sale_order(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            sale_order_ids = request.env['sale.order'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            sale_order_list = []

            for sale_order in sale_order_ids:
                sale_order_list.append(self._get_sale_order_value(sale_order))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': sale_order_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_area_master_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_area_master_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            area_ids = request.env['xf.area.master'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            area_list = []

            for area in area_ids:
                area_list.append({
                    'id': area.id,
                    'name': area.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': area_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_area_master', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_area_master(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            area_ids = request.env['xf.area.master'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            area_list = []

            for area in area_ids:
                area_list.append({
                    'id': area.id,
                    'name': area.name,
                    'type': area.area_type
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': area_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_floor_type_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_floor_type_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_type_ids = request.env['xf.floor.type'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            floor_type_list = []

            for floor_type in floor_type_ids:
                floor_type_list.append({
                    'id': floor_type.id,
                    'name': floor_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_type_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_floor_type', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_floor_type(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_type_ids = request.env['xf.floor.type'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            floor_type_list = []

            for floor_type in floor_type_ids:
                floor_type_list.append({
                    'id': floor_type.id,
                    'name': floor_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_type_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_skirting_type_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_skirting_type_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            skirting_type_ids = request.env['xf.skirting.type'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            skirting_type_list = []

            for skirting_type in skirting_type_ids:
                skirting_type_list.append({
                    'id': skirting_type.id,
                    'name': skirting_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': skirting_type_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_skirting_type', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_skirting_type(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            skirting_type_ids = request.env['xf.skirting.type'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            skirting_type_list = []

            for skirting_type in skirting_type_ids:
                skirting_type_list.append({
                    'id': skirting_type.id,
                    'name': skirting_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': skirting_type_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_floor_condition_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_floor_condition_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_condition_ids = request.env['xf.floor.condition'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            floor_condition_list = []

            for floor_condition in floor_condition_ids:
                floor_condition_list.append({
                    'id': floor_condition.id,
                    'name': floor_condition.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_condition_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_floor_condition', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_floor_condition(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_condition_ids = request.env['xf.floor.condition'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            floor_condition_list = []

            for floor_condition in floor_condition_ids:
                floor_condition_list.append({
                    'id': floor_condition.id,
                    'name': floor_condition.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_condition_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_color_code_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_color_code_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            color_code_ids = request.env['xf.color.code'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            color_code_list = []

            for color_code in color_code_ids:
                color_code_list.append({
                    'id': color_code.id,
                    'name': color_code.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': color_code_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_color_code', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_color_code(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            color_code_ids = request.env['xf.color.code'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            color_code_list = []

            for color_code in color_code_ids:
                color_code_list.append({
                    'id': color_code.id,
                    'name': color_code.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': color_code_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
    
    @http.route('/api/get_xf_floor_length_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_floor_length_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_length_ids = request.env['xf.floor.length'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            floor_length_list = []

            for floor_length in floor_length_ids:
                floor_length_list.append({
                    'id': floor_length.id,
                    'name': floor_length.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_length_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_floor_length', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_floor_length(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_length_ids = request.env['xf.floor.length'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            floor_length_list = []

            for floor_length in floor_length_ids:
                floor_length_list.append({
                    'id': floor_length.id,
                    'name': floor_length.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_length_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_floor_width_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_floor_width_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_width_ids = request.env['xf.floor.width'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            floor_width_list = []

            for floor_width in floor_width_ids:
                floor_width_list.append({
                    'id': floor_width.id,
                    'name': floor_width.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_width_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_floor_width', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_floor_width(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            floor_width_ids = request.env['xf.floor.width'].sudo().search([
                ('name', '!=', False),
            ], order="id desc", limit=10)

            floor_width_list = []

            for floor_width in floor_width_ids:
                floor_width_list.append({
                    'id': floor_width.id,
                    'name': floor_width.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': floor_width_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/xingfloor/get_schedule_configuration', type='json', auth='public', methods=['POST'], csrf=False)
    def xingfloor_get_schedule_configuration(self, **kwargs):
        months = kwargs.get('months')

        grouped_data = []
        if months:
            default_max_delivery = int(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
            weeks = False
            days = False

            for month in months:
                weeks = month.get('weeks') if month.get('weeks') else False
                if weeks:
                    for week in weeks:
                        days = week.get('days') if week.get('days') else False
                        if days:
                            for day in days:
                                date = day.get('id')

                                if date:
                                    date_obj = datetime.strptime(date, "%Y-%m-%d").date()
                                    start_of_day = datetime.combine(date_obj, datetime.min.time())
                                    end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)

                                    schedule_config = request.env['xf.schedule.configuration'].sudo().search([('date', '=', date_obj)], limit=1)

                                    max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery

                                    sale_orders = request.env['sale.order'].sudo().search_count([
                                        ('delivery_date','>=',start_of_day),
                                        ('delivery_date','<=',end_of_day),
                                            ('state','!=','cancel')
                                    ])
                                    if sale_orders:
                                        if sale_orders >= max_delivery_limit:
                                            grouped_data.append({
                                                'date': date,
                                                'color': '#b22727',
                                                'isRed': True,
                                            })
                                        else:
                                            grouped_data.append({
                                                'date': date,
                                                # 'color': '#006400',
                                                'color': '#12997e',
                                                'isGreen': True
                                            })
                                    else:
                                        grouped_data.append({
                                            'date': date,
                                            'color': '#12997e',
                                            'isGreen': True
                                        })                        
        return {
            'status': 'success',
            'data': grouped_data,
        }

    @http.route('/xingfloor/get_installer_schedule_configuration', type='json', auth='public', methods=['POST'], csrf=False)
    def xingfloor_get_installer_schedule_configuration(self, **kwargs):
        months = kwargs.get('months')
        
        grouped_data = []
        if months:
            default_max_installation = int(request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
            weeks = False
            days = False

            for month in months:
                weeks = month.get('weeks') if month.get('weeks') else False
                if weeks:
                    for week in weeks:
                        days = week.get('days') if week.get('days') else False
                        if days:
                            for day in days:
                                date = day.get('id')

                                if date:
                                    date_obj = datetime.strptime(date, "%Y-%m-%d").date()
                                    start_of_day = datetime.combine(date_obj, datetime.min.time())
                                    end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)

                                    schedule_config = request.env['xf.schedule.configuration'].sudo().search([('date', '=', date_obj)], limit=1)

                                    max_delivery_limit = schedule_config.wo_number_of_task if schedule_config else default_max_installation

                                    sale_orders = request.env['sale.order'].sudo().search_count([
                                        ('installation_date','>=',start_of_day),
                                        ('installation_date','<=',end_of_day),
                                        ('state','!=','cancel'),
                                    ])
                                    if sale_orders >= max_delivery_limit:
                                        grouped_data.append({
                                            'date': date,
                                            'color': '#b22727',
                                            'isRed': True
                                        })
                                    else:
                                        grouped_data.append({
                                            'date': date,
                                            'color': '#12997e',
                                            'isGreen': True
                                        })
        return {
            'status': 'success',
            'data': grouped_data,
        }

    def _get_picking_value(self, picking, state, user, isDetail=False):
        uploaded_files = self.get_objects('stock.picking', picking.id, user)

        if picking.picking_type_id.sequence_code == 'RET':
            if picking.state == 'done':
                state = 'Returned'
            else:
                state = 'Unreturn'

        data = {
            'id': picking.id,
            'name': picking.name,
            'customer_id': {
                'id': picking.partner_id.id,
                'name': picking.partner_id.name,
                'phone': picking.partner_id.phone,
            } if picking.partner_id else False,
            'contractor_id': {
                'id': picking.xf_contractor_id.id,
                'name': picking.xf_contractor_id.name,
            },
            'visible_address': picking.delivery_address,
            'jobsite_address': picking.jobsite_address,
            'delivery_address': picking.delivery_address,
            'padlock_no': picking.padlock_no,
            'contact': picking.partner_id.phone if picking.partner_id else False,
            'date': picking.scheduled_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if picking.scheduled_date else False,
            'scheduled_day': picking.scheduled_day,
            'sale_id': {
                'id': picking.sale_id.id,
                'name': picking.sale_id.name,
                'salesperson_name': picking.sale_id.user_id.name,
                'work_phone': picking.sale_id.user_id.employee_id.work_phone,
            } if picking.sale_id else False,
            'user_id': {
                'id': picking.driver_id.id,
                'name': picking.driver_id.name
            } if picking.driver_id else False,
            'helper_ids': [{'id': u.id, 'name': u.name} for u in picking.helper_ids],
            'do_installation': picking.do_installation,
            'reason': picking.reason,
            'origin': picking.origin,
            'create_backorder': picking.picking_type_id.create_backorder if picking.picking_type_id else False,
            'state': state,
            'picking_state': picking.state,
            'preparation_state': state,
            'prepared_date': picking.prepared_date.astimezone(pytz.timezone(user.tz)).strftime('%Y-%m-%d %H:%M:%S') if picking.prepared_date else False,
            'remark': picking.note,
            'picking_type_code': picking.picking_type_code,
            'has_self_collect': picking.has_self_collect,
            'is_touch_up_order': picking.is_touch_up_order,
            'touch_up_reason': picking.touch_up_reason,
            'is_topup_order': picking.is_topup_order,
            'is_postpone_pick': picking.state in ['postpone_requested', 'postponed'],
            'attention': picking.attention,
            'xf_delivery_status': picking.xf_delivery_status,
            'return_id': picking.return_id.id if picking.return_id else None,
            'has_self_collect': picking.has_self_collect,
            'is_floor_uneven': picking.is_floor_uneven,
            'picking_type_code': picking.picking_type_code,
            'picking_type_sequence_prefix': picking.picking_type_id.sequence_code,
            'is_bring_together': picking.is_bring_together,
            'bring_together_users': [
                {'id': u.id, 'name': u.name}
                for u in picking.bring_together_user_ids
            ],

        }

        picking_sale_id = picking.sale_id

        if picking_sale_id:
            if picking_sale_id.is_touch_up_order:
                data['extra_label'] = 'Touch Up Order'
            elif picking_sale_id.is_topup_order:
                data['extra_label'] = 'Add On Order'
            elif picking_sale_id.is_repair_order:
                data['extra_label'] = 'Repair Order'
            elif picking_sale_id.is_exchange_order:
                data['extra_label'] = 'Exchange Order'
            elif picking_sale_id.is_sponsor:
                data['extra_label'] = 'Sponsor Order'
            elif picking_sale_id.is_other_order:
                data['extra_label'] = 'Other Order'

            if picking_sale_id.is_bring_together:
                data['extra_label'] = 'Bring Together'

        if picking.is_postpone:
            data['important_label'] = 'Postpone'

        if isDetail:
            materials_data = []

            moves = picking.move_ids.filtered(
                lambda m: (m.is_self_collect and m.product_uom_qty > 0) if picking.has_self_collect else (not m.is_self_collect and m.product_uom_qty > 0)
            )

            for material in moves:
                moves_in_picking = picking.move_ids.filtered(
                    lambda m: m.product_id.id == material.product_id.id and m.picking_id.id == picking.id
                )

                dest_moves = material.move_dest_ids.filtered(lambda d: d.product_id.id == material.product_id.id and d.product_uom_qty > 0)

                split_lines_dict = {}

                for d in dest_moves:
                    split_lines_dict[d.id] = {
                        'id': d.id,
                        'product_id': {'id': d.product_id.id, 'name': d.product_id.display_name},
                        'ordered_qty': d.product_uom_qty,
                        'quantity': 0,
                        'picking_id': picking.id,
                    }

                for m in moves_in_picking:
                    if m.id not in split_lines_dict:
                        split_lines_dict[m.id] = {
                            'id': m.id,
                            'product_id': {'id': m.product_id.id, 'name': m.product_id.display_name},
                            'ordered_qty': m.product_uom_qty,
                            'quantity': 0,
                            'picking_id': picking.id,
                        }

                split_lines_all = list(split_lines_dict.values())
                split_lines = split_lines_all[:-1] if len(split_lines_all) > 1 else split_lines_all

                material_value = {
                    'id': material.id,
                    'is_bring_together': material.is_bring_together,
                    'product_id': {
                        'id': material.product_id.id,
                        'name': material.product_id.display_name,
                        'uom': material.product_uom.name,
                        'description': material.description_picking,
                    },
                    'prepared_qty': material.prepared_qty,
                    'quantity': material.quantity,
                    'ordered_qty': material.self_collect_qty if state == 'Self Collect' else material.product_uom_qty,
                    'move_line_ids': [{
                        'id': ml.id,
                        'move_id': ml.move_id.id,
                        'location_dest_id': {
                            'id': ml.location_dest_id.id,
                            'name': ml.location_dest_id.name,
                        },
                        'product_id': ml.product_id.display_name,
                        'quantity': ml.quantity,
                        'lot_id': ml.lot_id.name if ml.lot_id else '',
                        'uom': ml.product_uom_id.name,
                    } for ml in material.move_line_ids] if material.move_line_ids else [],
                    'split_lines': split_lines,
                    'has_multiple': len(split_lines) > 1,
                }

                materials_data.append(material_value)

            data['materials'] = materials_data
            data['attachment_ids'] = uploaded_files

        return data

    def _prepare_state(self, picking):
        state = ''

        if picking.has_self_collect and picking.picking_type_code == 'internal' and picking.state != 'done':
            state = 'Self Collect'
        elif picking.has_self_collect and picking.picking_type_code == 'outgoing' and picking.state == 'assigned':
            state = 'Collected'
        elif picking.is_prepared:
            state = 'Prepared'
        else:
            state = 'Unprepared'

        return state
        
    @http.route('/api/get_all_prepare', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_prepare(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)

            loaded_ids = data.get('loaded_ids', [])
            search = data.get('search', False)
            initial_state = data.get('initial_state', False)
            filter_state = data.get('filter_state', False)

            domain = [
                ('id', 'not in', loaded_ids),
                ('is_reserve_order', '=', False),
                ('state', '!=', 'cancel')
            ]

            if initial_state == "COLLECTED":
                domain.append(('state', '=', 'assigned'))

            has_prepare_role = check_user_access.has_group('xingfloor_custom.xf_group_prepare')
            is_salesperson = self._check_role(check_user_access, 'salesperson')

            if not (check_user_access._is_admin() or has_prepare_role):
                domain += [
                    '|', ('driver_id', '=', check_user_access.id), ('task_id.installer_ids', 'in', [check_user_access.id])
                ]

            if search != "":
                domain.append('|')
                domain.append(
                    ('name', 'ilike', search)
                )
                domain.append(
                    ('delivery_address', 'ilike', search)
                )

            LIMIT = int(request.httprequest.args.get('limit', 10))

            picking_list = []

            start_date_time, end_date_time, current_date_time, current_date, next_date_start_date_time = self._get_current_date_time(check_user_access)
            
            if initial_state:
                if initial_state == 'UNPREPARE':
                    picking_second_domain = [
                        # 1. Factored out common condition (Implicitly ANDed)
                        ('has_self_collect', '=', False),
                        # 2. The main OR block: (Internal + Unprepared) OR (Self Collect + Not Prepared + Touch Up)
                        '|', 
                        # -- Side A of the OR (2 conditions = 1 '&' needed)
                        '&', ('picking_type_code', '=', 'internal'), ('xf_prepare_state', '=', 'unprepared'),    
                        # -- Side B of the OR (3 conditions = 2 '&' needed to chain them)
                        '&', '&', '&', ('xf_prepare_state', '=', 'self_collect'), ('prepared_date', '=', False), ('sale_id.is_touch_up_order', '=', True), ('has_self_collect', '=', True),
                        # 3. Scheduled date condition (Implicitly ANDed)
                        '|',
                        ('scheduled_date', '<', start_date_time),
                        ('scheduled_date', '>=', next_date_start_date_time)
                    ]

                    if is_salesperson:
                        picking_second_domain.append(('sale_user_id', 'in', [check_user_access.id]))

                    picking_order = 'scheduled_date asc'
                    picking_initial_state = 'UNPREPARE'

                elif initial_state == 'PREPARED':
                    picking_second_domain = [
                        ('prepared_date', '!=', False), 
                        ('xf_prepare_state', '=', 'prepared'),
                        '|', ('picking_type_code', '=', 'internal'),
                        '|', ('scheduled_date', '<', start_date_time), ('scheduled_date', '>=', next_date_start_date_time)
                    ]

                    picking_order = 'prepared_date desc'
                    picking_initial_state = 'PREPARED'

                elif initial_state == 'SELF_COLLECT':
                    picking_second_domain = [
                        ('has_self_collect', '=', True), 
                        ('picking_type_code','in', ['internal', 'outgoing']),
                        ('xf_prepare_state', '=', 'self_collect'),
                        ('sale_id.is_touch_up_order', '=', False)
                    ]

                    picking_order = 'scheduled_date asc'
                    picking_initial_state = 'SELF_COLLECT'

                elif initial_state == 'COLLECTED':
                    picking_second_domain = [
                        ('has_self_collect', '=', True), 
                        ('picking_type_code','=', 'outgoing'),
                        ('xf_prepare_state', '=', 'collected')
                    ]

                    picking_order = 'prepared_date desc'
                    picking_initial_state = 'COLLECTED'

                elif initial_state == 'TODAY':
                    picking_second_domain = [
                        '|', ('picking_type_code', '=', 'internal'), ('picking_type_id.sequence_code', '=', 'RET'),
                        ('xf_prepare_state', 'in', ["prepared", "unprepared", "collected", "self_collect"]),
                        ('scheduled_date', '<', next_date_start_date_time),
                        ('scheduled_date', '>=', start_date_time),
                    ]

                    picking_order = 'scheduled_date desc'
                    picking_initial_state = 'TODAY'
                elif initial_state == 'PREPARED_COLLECTED_RETURN':
                    if filter_state == 'prepared':
                        prepare_state_domain = ['prepared']
                    elif filter_state == 'collected':
                        prepare_state_domain = ['collected']
                    else:
                        prepare_state_domain = ['prepared', 'collected']

                    # 1. Prepared & Collected Domain
                    domain_prepared = [
                        ('xf_prepare_state', 'in', prepare_state_domain),
                        '|', 
                        ('picking_type_code', '=', 'internal'),
                        '&', 
                        ('picking_type_code', '=', 'outgoing'),
                        ('xf_prepare_state', '=', 'collected'),
                    ]

                    # 2. Return Domain
                    domain_return = [
                        ('picking_type_code', '=', 'incoming'),
                        ('state', '=', 'done'),
                        ('return_id.picking_type_code', '=', 'internal')
                    ]

                    picking_second_domain_expression = expression.OR([domain_prepared, domain_return])
                    
                    if filter_state in ['prepared', 'collected']:
                        picking_second_domain_expression = domain_prepared
                    elif filter_state == 'return':
                        picking_second_domain_expression = domain_return

                    picking_second_domain = picking_second_domain_expression

                    picking_order = 'scheduled_date desc, prepared_date desc' 
                    picking_initial_state = 'PREPARED_COLLECTED_RETURN'

                elif initial_state == 'RETURN':
                    picking_second_domain = [
                        ('picking_type_id.sequence_code','=', 'RET'),
                        ('state', '!=', 'done'),
                        ('return_id.picking_type_code', '=', 'internal')
                    ]
                    picking_order = 'scheduled_date desc'
                    picking_initial_state = 'RETURN'

            else:
                picking_second_domain = [
                    '|', ('picking_type_code', 'in', ['internal', 'outgoing']), ('picking_type_id.sequence_code','=', 'RET')
                ]

                picking_order = 'scheduled_date desc'

            if is_salesperson:
                picking_second_domain.append(('sale_user_id', 'in', [check_user_access.id]))

            picking_ids = request.env['stock.picking'].with_user(check_user_access).search(domain + picking_second_domain, limit=LIMIT, order=picking_order)

            for picking in picking_ids:
                state = picking.xf_prepare_state

                picking_data = self._get_picking_value(picking, state, check_user_access, isDetail=False)

                if picking_initial_state:
                    picking_data['initial_state'] = picking_initial_state

                picking_list.append(picking_data)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': picking_list,
                'limit': LIMIT,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/get_prepare_detail/<int:picking_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_prepare_detail(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            picking = request.env['stock.picking'].with_user(check_user_access).browse(picking_id)

            if picking:
                state = picking.xf_prepare_state

                if picking.origin and 'Return Balance' in picking.origin and state == 'Unprepared':
                    state = 'Prepared'
                data = self._get_picking_value(picking, state, check_user_access, isDetail=True)
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'data': data
                }), status=HTTPStatus.OK.value, content_type='application/json')
            
            else:
                return self.internal_server_error_response(message='Stock Picking not found.')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_all_products', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_all_products(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            products = request.env['product.product'].sudo().search([])
            data = [{'id': p.id, 'name': p.display_name, 'detailed_type': p.detailed_type} for p in products]

            return Response(
                json.dumps({'code': HTTPStatus.OK.value, 'data': data}),
                status=HTTPStatus.OK.value,
                content_type='application/json'
            )
        except Exception as e:
            return self.internal_server_error_response(message=str(e))


    @http.route('/api/increase_qty_confirm/<int:picking_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def increase_qty_confirm(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            user = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(user, models.Model) or not user.exists():
                return self.unauthorized_response()
            user.ensure_one()

            picking = request.env['stock.picking'].with_user(user[:1]).browse(picking_id)
            if not picking.exists():
                return self.internal_server_error_response(message='Stock Picking not found.')

            data = json.loads(request.httprequest.data or '{}')
            increase_reason = data.get('increase_reason')
            move_lines = data.get('move_lines', [])

            if not increase_reason:
                return Response(json.dumps({
                    'code': HTTPStatus.BAD_REQUEST.value,
                    'message': 'Please Fill Up the Reason'
                }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')

            for move_data in move_lines:
                qty = float(move_data.get('quantity', 0))
                if qty <= 0:  
                    continue 

                move_id = move_data.get('id')
                multiple_lines = move_data.get('multiple_lines', [])

                if multiple_lines and len(multiple_lines) > 1:
                    for multi in multiple_lines:
                        multi_qty = float(multi.get('quantity', 0))
                        if multi_qty <= 0: 
                            continue 
                        multi_move = request.env['stock.move'].sudo().browse(multi.get('move_id'))
                        if multi_move.exists() and multi_qty < multi_move.product_uom_qty:
                            return Response(json.dumps({
                                'code': HTTPStatus.BAD_REQUEST.value,
                                'message': f'Quantity for {multi_move.product_id.display_name} must be >= demand ({multi_move.product_uom_qty})'
                            }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')
                elif move_id:
                    stock_move = request.env['stock.move'].sudo().browse(move_id)
                    if stock_move.exists() and qty < stock_move.product_uom_qty:
                        return Response(json.dumps({
                            'code': HTTPStatus.BAD_REQUEST.value,
                            'message': f'Quantity for {stock_move.product_id.display_name} must be >= demand ({stock_move.product_uom_qty})'
                        }), status=HTTPStatus.BAD_REQUEST.value, content_type='application/json')

            picking.sudo().write({'increase_reason': increase_reason})

            for move_data in move_lines:
                qty = float(move_data.get('quantity', 0))
                if qty <= 0:
                    continue

                move_id = move_data.get('id')
                product_id = move_data.get('product_id')
                multiple_lines = move_data.get('multiple_lines', []) or []

                if move_id:
                    stock_move = request.env['stock.move'].sudo().browse(move_id)
                    if stock_move.exists():
                        if multiple_lines and any(float(m.get('quantity', 0)) > 0 for m in multiple_lines):
                            total_qty = 0
                            for multi in multiple_lines:
                                multi_qty = float(multi.get('quantity', 0))
                                multi_move = request.env['stock.move'].sudo().browse(multi.get('move_id'))
                                if not multi_move.exists():
                                    continue

                                if multi_qty > 0:
                                    multi_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                        'product_uom_qty': multi_qty,
                                        'prepared_qty': multi_qty,
                                    })
                                    for dest_move in multi_move.move_dest_ids:
                                        dest_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                            'product_uom_qty': multi_qty,
                                            'prepared_qty': multi_qty,
                                        })
                                    total_qty += multi_qty
                                else:
                                    total_qty += multi_move.product_uom_qty

                            stock_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                'product_uom_qty': total_qty,
                                'prepared_qty': total_qty,
                            })
                        else:
                            stock_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                'product_uom_qty': qty,
                                'prepared_qty': qty,
                            })
                            for dest_move in stock_move.move_dest_ids:
                                dest_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                    'product_uom_qty': qty,
                                    'prepared_qty': qty,
                                })
                elif product_id:
                    product = request.env['product.product'].sudo().browse(product_id)
                    existing_move = picking.move_ids.filtered(lambda m: m.product_id.id == product.id)
                    if existing_move:
                        for mv in existing_move:
                            mv.with_context(is_increase=True).with_user(user.id).sudo().write({
                                'product_uom_qty': qty,
                                'prepared_qty': qty,
                            })
                            for dest_move in mv.move_dest_ids:
                                dest_move.with_context(is_increase=True).with_user(user.id).sudo().write({
                                    'product_uom_qty': qty,
                                    'prepared_qty': qty,
                                })
                    else:
                        new_prepare = request.env['stock.move'].with_user(user.id).sudo().create({
                            'product_id': product.id,
                            'product_uom_qty': qty,
                            'prepared_qty': qty,
                            'picking_id': picking.id,
                            'location_id': picking.location_id.id,
                            'location_dest_id': picking.location_dest_id.id,
                            'product_uom': product.uom_id.id,
                            'company_id': picking.company_id.id,
                            'name': product.display_name,
                        })

                        dest_pickings = picking.move_ids.mapped('move_dest_ids.picking_id')
                        for dest_picking in dest_pickings:
                            existing_dest_move = dest_picking.move_ids.filtered(lambda m: m.product_id.id == product.id)
                            if existing_dest_move:
                                for mv in existing_dest_move:
                                    mv.with_context(is_increase=True).with_user(user.id).sudo().write({
                                        'product_uom_qty': qty,
                                        'prepared_qty': qty,
                                    })
                                    new_prepare.write({'move_dest_ids': [(4, mv.id)]})
                                    mv.write({'move_orig_ids': [(4, new_prepare.id)]})
                            else:
                                new_dest = request.env['stock.move'].with_user(user.id).sudo().create({
                                    'product_id': product.id,
                                    'product_uom_qty': qty,
                                    'prepared_qty': qty,
                                    'picking_id': dest_picking.id,
                                    'location_id': dest_picking.location_id.id,
                                    'location_dest_id': dest_picking.location_dest_id.id,
                                    'product_uom': product.uom_id.id,
                                    'company_id': dest_picking.company_id.id,
                                    'name': product.display_name,
                                })
                                new_prepare.write({'move_dest_ids': [(4, new_dest.id)]})
                                new_dest.write({'move_orig_ids': [(4, new_prepare.id)]})

            picking.with_user(user.id).sudo().message_post(body="The delivery quantity has been increased.")

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': data,
                'message': 'Quantity increased successfully'
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            _logger.exception("Increase quantity failed")
            return Response(json.dumps({
                'code': HTTPStatus.INTERNAL_SERVER_ERROR.value,
                'message': str(e)
            }), status=HTTPStatus.INTERNAL_SERVER_ERROR.value, content_type='application/json')
    
    @http.route('/api/update_mark_as_done_prepare/<int:picking_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def update_mark_as_done_prepare(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            picking = request.env['stock.picking'].with_user(check_user_access).browse(picking_id)
            # sale_order = request.env['sale.order'].sudo().search([('name', '=', picking.origin)], limit=1)

            user_type = check_user_access.xf_user_type_ids.mapped('type')
            if user_type and ('preparer' not in user_type and not self._check_role(check_user_access, 'admin')):
                raise ValidationError("Sorry, you are not allowed to change this prepare transfer")

            if picking:
                if picking.state == 'done':
                    picking.action_prepare()
                else:
                    with request.env.cr.savepoint():
                        if all(move.quantity == 0 for move in picking.move_ids_without_package):
                            raise ValidationError(_("You cannot validate a transfer if no quantities are reserved. To force the transfer, encode quantities."))
                        
                        if not picking.has_self_collect:
                            unready_product = picking.move_ids_without_package.filtered(lambda x: x.quantity < x.product_uom_qty)
                            if unready_product:
                                raise ValidationError(picking._unready_product_validation_message())

                        if any(move.quantity < move.product_uom_qty for move in picking.move_ids_without_package) and picking.has_self_collect:
                            return Response(json.dumps({
                                'code': HTTPStatus.OK.value,
                                'message': 'Some items are understocked, backorder will be created.',
                                'backorder_required': picking.picking_type_id.create_backorder,
                            }), status=HTTPStatus.OK.value, content_type='application/json')
                        
                        picking.with_user(check_user_access).action_prepare()
                        picking.with_user(check_user_access).button_validate()
                    
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Successfully Marked as Prepared'
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Stock Picking Not Found.')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/update_prepare/<int:stock_picking_id>', auth='none', methods=['PUT'], csrf=False, cors="*")
    def update_prepared(self, stock_picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            materials = data.get('materials', [])
            remark = data.get('remark', False)
            attachment_to_delete_ids = data.get('attachment_to_delete_ids', [])
            is_floor_uneven = data.get('is_floor_uneven', False)
            
            stock_picking = request.env['stock.picking'].with_user(check_user_access).browse(stock_picking_id)
            
            if not stock_picking:
                return self.not_found_error_response(message='Stock Picking Not Found.')
            
            user_type = check_user_access.xf_user_type_ids.mapped('type')
            if user_type and ('preparer' not in user_type and not self._check_role(check_user_access, 'admin')):
                raise ValidationError("Sorry, you are not allowed to change this prepare transfer")

            for move in materials:
                if move.get('quantity') < 0:
                    raise ValidationError(_("Quantity can't less than 0"))
                if move.get('quantity') > 0 and move.get('quantity') > move.get('ordered_qty'):
                    raise ValidationError(_("Prepared quantity can't be greater than the ordered quantity."))
                
            vals = {
                'id': data.get('id'),
                'note': remark,
                'is_floor_uneven': is_floor_uneven,
                'move_ids': [(1, material.get('id'), {
                    'quantity': material.get('quantity', 0),
                }) for material in materials] if materials else []
            }
          
            with request.env.cr.savepoint():
                stock_picking.with_user(check_user_access).write(vals)

            if attachment_to_delete_ids:
                request.env['sgeede.amazon.object'].sudo().browse(attachment_to_delete_ids).unlink()
                
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Stock Picking Update Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/update_lot_number/<int:move_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def update_lot_number(self, move_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            move_lines = data.get('move_lines', [])

            user_type = check_user_access.xf_user_type_ids.mapped('type')
            if user_type and ('preparer' not in user_type and not self._check_role(check_user_access, 'admin')):
                raise ValidationError("Sorry, you are not allowed to change this prepare transfer")

            stock_move = request.env['stock.move'].with_user(check_user_access).browse(move_id)

            if stock_move.is_self_collect:
                if stock_move.self_collect_qty < sum(line.get('quantity') for line in move_lines):
                    raise ValidationError(_("Prepared quantity can't be greater than the ordered quantity."))
            else:
                if stock_move.product_uom_qty < sum(line.get('quantity') for line in move_lines):
                    raise ValidationError(_("Prepared quantity can't be greater than the ordered quantity."))

            vals = {
                'move_line_ids': [(1, move_line.get('id'), {
                    'id': move_line.get('id'),
                    'quantity': move_line.get('quantity', 0),
                }) for move_line in move_lines] if move_lines else []
            }
            
            with request.env.cr.savepoint():
                stock_move.with_user(check_user_access).write(vals)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Stock Move Update Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    def _get_delivery_move_value(self, move_id):
        return {
            'id': move_id.id,
            'product_id': {
                'id': move_id.product_id.id,
                'name': move_id.product_id.display_name,
            },
            'ordered_qty': move_id.product_uom_qty,
            'prepared_qty': move_id.prepared_qty,
            'delivered_qty': move_id.quantity,
        }
    
    def _get_delivery_state(self, picking):
        state = ''
        if picking.state == 'done':
            state = "Complete"
        elif picking.state == 'assigned':
            state = "Prepared"
        elif picking.state == 'postpone_requested':
            state = "Postpone Requested"
        elif picking.state not in ['done', 'assigned', 'postpone_requested']:
            state = "Unprepared"
        return state

    @http.route('/api/get_all_delivery', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_delivery(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)

            loaded_ids = data.get('loaded_ids')
            search = data.get('search')
            initial_state = data.get('initial_state', False)
            
            is_admin = self._check_role(check_user_access, 'admin')
            is_salesperson = self._check_role(check_user_access, 'salesperson')

            user_id = check_user_access.id


            if is_admin:
                domain = [
                    ('id', 'not in', loaded_ids), 
                    ('driver_id', '!=', False),
                    ('state', '!=', 'cancel'), 
                    ('sale_id', '!=', False),
                    ('is_reserve_order', '=', False),
                    '|',
                    ('picking_type_code', '=', 'outgoing'),
                    ('picking_type_id.sequence_code', '=', 'RET'),
                ]
            elif is_salesperson:
                domain = [
                    ('id', 'not in', loaded_ids), 
                    ('driver_id', '!=', False),
                    ('state', '!=', 'cancel'), 
                    ('sale_id', '!=', False),
                    ('is_reserve_order', '=', False),
                    ('sale_user_id', 'in', [check_user_access.id])
                ]
                
            else:
                domain = [
                    ('id', 'not in', loaded_ids),
                    ('state', '!=', 'cancel'),
                    ('sale_id', '!=', False),
                    ('is_reserve_order', '=', False),
                    '|', ('driver_id', '=', user_id), ('helper_ids', 'in', [user_id]),
                    '|', ('picking_type_code', '=', 'outgoing'), ('picking_type_id.sequence_code', '=', 'RET'),
                ] 
                

            if search != "":
                domain.append('|')
                domain.append(
                    ('name', 'ilike', search)
                )
                domain.append(
                    ('delivery_address', 'ilike', search)
                )

            LIMIT = int(request.httprequest.args.get('limit', 10))

            picking_list = []

            if initial_state == 'UNPREPARED':
                picking_second_domain = [
                    ('prepared_date', '=', False), 
                    ('xf_delivery_status', '=', 'no_action'), 
                    ('xf_delivery_state', '=', 'unprepared')
                ]

                picking_order = 'scheduled_date asc'
                picking_initial_state = 'UNPREPARED'

            elif initial_state == 'PREPARED':
                picking_second_domain = [
                    ('prepared_date', '!=', False), 
                    ('xf_delivery_status', '=', 'no_action'),
                    ('xf_delivery_state', 'in', ['prepared', 'postponed', 'postpone_requested'])
                ]

                picking_order = 'prepared_date desc'
                picking_initial_state = 'PREPARED'

            elif initial_state == 'ONGOING':
                picking_second_domain = [
                    ('xf_delivery_status', '=', 'ongoing')
                ]
                
                picking_order = 'scheduled_date asc'
                picking_initial_state = 'ONGOING'

            elif initial_state == 'DELAYED':
                picking_second_domain = [
                    ('xf_delivery_status', '=', 'delayed')
                ]
                
                picking_order = 'scheduled_date asc'
                picking_initial_state = 'DELAYED'

            elif initial_state == 'DONE':
                picking_second_domain = [
                    ('state', '=', 'done')
                ]

                picking_order = 'scheduled_date desc'
                picking_initial_state = 'DONE'

            picking_ids = request.env['stock.picking'].with_user(check_user_access).search(domain + picking_second_domain, limit=LIMIT, order=picking_order)

            for picking in picking_ids:
                state = picking.xf_delivery_state
                picking_data = self._get_picking_value(picking, state, check_user_access, isDetail=False)
                picking_data['initial_state'] = picking_initial_state
                picking_data['move_ids'] = [self._get_delivery_move_value(move_id) for move_id in picking.move_ids] if picking.move_ids else [],
                picking_list.append(picking_data)
                    
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': picking_list,
                'limit': LIMIT,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_all_return', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_return(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data or "{}")
            loaded_ids = data.get('loaded_ids', [])
            search = data.get('search') or ""

            user_id = check_user_access.id
            partner_id = check_user_access.partner_id.id
            has_prepare_role = check_user_access.has_group('xingfloor_custom.xf_group_prepare')
            domain = [
                ('id', 'not in', loaded_ids),
                ('state', '!=', 'cancel'),
                ('picking_type_id.code', '=', 'incoming'), 
            ]
            if not (check_user_access._is_admin() or has_prepare_role):
                domain += [
                    '|',
                        ('driver_id', '=', user_id),
                        ('task_id.installer_ids', 'in', [user_id]),
                ]
            if search:
                domain += ['|', ('name', 'ilike', search), ('jobsite_address', 'ilike', search)]

            picking_ids = request.env['stock.picking'].with_user(check_user_access).search(
                domain, order='scheduled_date asc'
            )

            picking_list = []
            for picking in picking_ids:
                tasks = []
                task_installers = []

                state = picking.xf_delivery_state
                picking_data = self._get_picking_value(picking, state, check_user_access, isDetail=False)
                picking_data['move_ids'] = [
                    self._get_delivery_move_value(m) for m in picking.move_ids
                ] if picking.move_ids else []
                picking_list.append(picking_data)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': picking_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_delivery_detail/<int:picking_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_delivery_detail(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            picking = request.env['stock.picking'].with_user(check_user_access).browse(picking_id)

            if picking:
                data = self._get_picking_value(picking, picking.xf_delivery_state, check_user_access, isDetail=True)

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'data': data
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.internal_server_error_response(message='Stock Picking not found.')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/update_delivery/<int:stock_picking_id>', auth='none', methods=['PUT'], csrf=False, cors="*")
    def update_delivery(self, stock_picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            materials = data.get('materials', False)
            do_installation = data.get('do_installation', False)
            remark = data.get('remark', False)
            reason = data.get('reason', False)
            is_floor_uneven = data.get('is_floor_uneven', False)

            user_type = check_user_access.xf_user_type_ids.mapped('type')
            if user_type and ('driver' not in user_type and not self._check_role(check_user_access, 'admin') and 'preparer' not in user_type):
                raise ValidationError("Sorry, you are not allowed to change this delivery transfer")
            attachment_to_delete_ids = data.get('attachment_to_delete_ids', [])
            
            for move in materials:
                if move.get('quantity') < 0:
                    raise ValidationError(_("Quantity can't less than 0."))
                if move.get('prepared_qty') > 0 and move.get('quantity') > move.get('prepared_qty'):
                    raise ValidationError(_("Delivery quantity can't be greater than the prepared quantity."))
            
            stock_picking = request.env['stock.picking'].with_user(check_user_access).browse(stock_picking_id)
            if not stock_picking:
                return self.not_found_error_response(message='Stock Picking Not Found.')
            
            vals = {
                    'reason': reason,
                    'note': remark,
                    'is_floor_uneven': is_floor_uneven,
                    'move_ids': [(1, material.get('id'), {
                        'quantity': material.get('quantity', 0),
                    }) for material in materials] if materials else []
                }
        
            if attachment_to_delete_ids:
                request.env['sgeede.amazon.object'].sudo().browse(attachment_to_delete_ids).unlink()

            if do_installation != stock_picking.do_installation:
                vals['do_installation'] = do_installation
            with request.env.cr.savepoint():
                stock_picking.write(vals)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Stock Picking Update Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
    
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/postpone_delivery/<int:stock_picking_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def postpone_delivery(self, stock_picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)

            picking = request.env['stock.picking'].with_user(check_user_access).browse(stock_picking_id)

            if picking:
                with request.env.cr.savepoint():
                    is_driver = data.get('is_driver')
                    requestor = request.env['res.users'].browse(data.get('requestor'))
                    postpone_request_date = self.time_to_utc(datetime.strptime(data.get('requested_delivery_date'), '%Y-%m-%d %H:%M:%S'), check_user_access)
                    postpone_reason = data.get('postpone_reason')
                    
                    if is_driver and postpone_request_date:
                        while request.env['stock.picking'].with_user(check_user_access)._check_red_date(postpone_request_date):
                            postpone_request_date += timedelta(days=1)
                    
                    if is_driver and requestor:
                        users = picking.sale_user_id + picking.driver_id - requestor
                        summary = "Driver Requesting Postpone"
                        note = f"Delivery Order is postponed by {requestor.name}. Reason: {postpone_reason}"
                        picking.sudo().send_notification(users, summary, note)

                    requested_postpone = request.env['xf.request.postpone.wizard'].sudo().create({
                        'picking_id': picking.id,
                        'postpone_reason': postpone_reason,
                        'postpone_request_date': postpone_request_date,
                    })

                    requested_postpone.with_user(check_user_access).action_submit_postpone_request();

                    picking.with_user(check_user_access).write({'state': "postpone_requested"})
                
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Request Postpone Succesfully!'
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Delivery Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/mark_as_done_delivery/<int:stock_picking_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def mark_as_done_delivery(self, stock_picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            picking = request.env['stock.picking'].with_user(check_user_access).browse(stock_picking_id)

            user_type = check_user_access.xf_user_type_ids.mapped('type')
            if user_type and ('driver' not in user_type and not self._check_role(check_user_access, 'admin') and 'preparer' not in user_type):
                raise ValidationError("Sorry, you are not allowed to change this delivery transfer")

            if picking:
                if all(move.quantity == 0 for move in picking.move_ids_without_package):
                    raise ValidationError(_("You cannot validate a transfer if no quantities are reserved. To force the transfer, encode quantities."))
                
                if picking.do_installation != 'yes' and not picking.reason and not picking.has_self_collect:
                    raise ValidationError(_("Please fill in the reason field first!"))
                
                if not picking.has_self_collect:
                    unready_product = picking.move_ids_without_package.filtered(lambda x: x.quantity < x.product_uom_qty)
                    if unready_product:
                        raise ValidationError(picking._unready_product_validation_message())

                if any(move.quantity < move.product_uom_qty for move in picking.move_ids_without_package) and picking.has_self_collect:
                    return Response(json.dumps({
                        'code': HTTPStatus.OK.value,
                        'message': 'Some items are understocked, backorder will be created.',
                        'backorder_required': picking.picking_type_id.create_backorder,
                    }), status=HTTPStatus.OK.value, content_type='application/json')
                
                with request.env.cr.savepoint():
                    picking.with_user(check_user_access).action_prepare()
                    picking.with_user(check_user_access).button_validate()
                
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Successfully Marked as Done'
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Delivery Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/create_backorder/<int:picking_id>', auth='none', methods=['POST'], csrf=False, cors="*")
    def create_backorder(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            confirm = data.get('confirm', False)

            picking = request.env['stock.picking'].with_user(check_user_access).browse(picking_id)

            data = False

            if picking:
                if confirm:
                    with request.env.cr.savepoint():
                        if picking.has_self_collect:
                            for move in picking.move_ids_without_package:
                                if not move.is_self_collect:
                                    move.write({ 'quantity': 0 })
                                else:
                                    pass

                        picking.with_user(check_user_access).action_prepare()
                        picking.with_user(check_user_access).with_context(skip_backorder=True).button_validate()

                        new_order = request.env['stock.picking'].with_user(check_user_access).search([
                            ('backorder_id', '=', picking.id),
                        ], limit=1)

                        state = ''

                        if new_order.state == 'done':
                            if new_order.picking_type_code == 'outgoing':
                                state = 'Completed'
                            elif new_order.picking_type_code == 'internal':
                                state = 'Prepared' if new_order.is_prepared else 'Unprepared'
                            else:
                                state = ''
                        elif new_order.state == 'assigned':
                            if new_order.picking_type_code == 'outgoing':
                                state = 'Prepared'
                            elif new_order.picking_type_code == 'internal':
                                state = 'Prepared' if new_order.is_prepared else 'Unprepared'
                            else:
                                state = ''
                        else:
                            state = ''

                        self_collect_material = new_order.move_ids.filtered(lambda m: m.is_self_collect)

                        if self_collect_material and picking.picking_type_code == 'internal':
                            state = "Self Collect"

                        data = {
                            'is_new': True,
                            'id': new_order.id,
                            'name': new_order.name,
                            'customer_id': {
                                'id': new_order.partner_id.id,
                                'name': new_order.partner_id.name,
                            } if new_order.partner_id else False,
                            'address': new_order.partner_id.without_company_contact_address(),
                            'jobsite_address': new_order.jobsite_address,
                            'contact': new_order.partner_id.phone,
                            'date': new_order.scheduled_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if new_order.scheduled_date else False,
                            'sale_id':{
                                'id':new_order.sale_id.id,
                                'name':new_order.sale_id.name
                            },
                            'user_id':{
                                'id':new_order.driver_id.id,
                                'name':new_order.driver_id.name
                            },
                            'materials': [{
                                'id': material.id,
                                'product_id': {
                                    'id': material.product_id.id,
                                    'name': material.product_id.display_name,
                                    'uom': material.product_uom.name,
                                },
                                'prepared_qty': material.prepared_qty,
                                'quantity': material.quantity,
                                'ordered_qty': material.product_uom_qty,
                                'move_line_ids': [{
                                    'id': move_line.id,
                                    'move_id': move_line.move_id.id,
                                    'location_dest_id': {
                                        'id': move_line.location_dest_id.id,
                                        'name': move_line.location_id.name,
                                    },
                                    'product_id': move_line.product_id.display_name,
                                    'quantity': move_line.quantity,
                                    'lot_id': move_line.lot_id.name,
                                    'uom': move_line.product_uom_id.name,
                                } for move_line in material.move_line_ids] if material.move_line_ids else []
                            } for material in (self_collect_material if self_collect_material else new_order.move_ids)] if new_order.move_ids else [],
                            'origin': new_order.origin,
                            'state': state,
                            'remark': new_order.note,
                        }

                        picking_sale_id = picking.sale_id

                        if picking_sale_id:
                            if picking_sale_id.is_touch_up_order:
                                data['extra_label'] = 'Touch Up Order'
                            elif picking_sale_id.is_topup_order:
                                data['extra_label'] = 'Add On Order'
                            elif picking_sale_id.is_repair_order:
                                data['extra_label'] = 'Repair Order'
                            elif picking_sale_id.is_exchange_order:
                                data['extra_label'] = 'Exchange Order'
                            elif picking_sale_id.is_sponsor:
                                data['extra_label'] = 'Sponsor Order'
                            elif picking_sale_id.is_other_order:
                                data['extra_label'] = 'Other Order'

                        return Response(json.dumps({
                            'code': HTTPStatus.OK.value,
                            'data': data,
                            'message': 'Create Backorder Successfully'
                        }), status=HTTPStatus.OK.value, content_type='application/json')
                else:
                    with request.env.cr.savepoint():
                        picking.with_user(check_user_access).action_prepare()

                        picking.with_user(check_user_access).with_context(skip_backorder=True, picking_ids_not_to_backorder=[picking.id]).button_validate()

                        return Response(json.dumps({
                            'code': HTTPStatus.OK.value,
                            'message': 'Confirm Successfully'
                        }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.internal_server_error_response(message='Stock Picking not found.')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
    
    @http.route('/api/get_reschedule_reason_list_master', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_reason_list_master(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            reason_master_ids = request.env['xf.reason.list.master'].with_user(check_user_access).search([])

            reason_master_list = []

            for reason in reason_master_ids:
                reason_master_list.append({
                    'id': reason.id,
                    'name': reason.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': reason_master_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_reschedule_reason_list_master', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_reason_list_master_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            reason_master_ids = request.env['xf.reason.list.master'].with_user(check_user_access).search([('name', 'ilike', kw.get('search', ''))])

            reason_master_list = []

            for reason in reason_master_ids:
                reason_master_list.append({
                    'id': reason.id,
                    'name': reason.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': reason_master_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_all_notifications', auth='none', methods=['POST'], csrf=False, cors="*")
    def get_all_notifications(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            body = json.loads(request.httprequest.data)
            loaded_ids = body.get('loaded_ids')

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            LIMIT = int(request.httprequest.args.get('limit', 10))
            activity_ids = request.env['mail.activity'].sudo().search([
                ('id', 'not in', loaded_ids),
                ('user_id.id', '=', check_user_access.id),
                ('res_model', 'in', ['xf.site.survey', 'project.task', 'stock.picking']),
                ('summary', '!=', False),
                ('active', '=', True),
            ], order='create_date desc', limit=LIMIT)

            valid_activity_ids = activity_ids.filtered(lambda act: request.env[act.res_model].sudo().search_count([
                ('id', '=', act.res_id),
                ('active', '=', True),
            ]) > 0)

            activity_list = []

            for activity in valid_activity_ids:
                activity_type = False
                if activity.res_model == 'stock.picking':
                    data = request.env[activity.res_model].sudo().browse(activity.res_id)
                    if data.is_prepare_type:
                        activity_type = 'prepare'
                    else:
                        activity_type = 'delivery'
                elif activity.res_model == 'xf.site.survey':
                    activity_type = 'site-survey'
                elif activity.res_model == 'project.task':
                    data = request.env[activity.res_model].sudo().browse(activity.res_id)
                    if data.project_task_type:
                        activity_type = 'installation'
                    else:
                        pass

                activity_list.append({
                    'id': activity.id,
                    "res_id": activity.res_id,
                    "type": activity_type,
                    'title': activity.summary,
                    'note': activity.note,
                    'active': activity.active,
                    'state': activity.state,
                    'created_at': activity.create_date.astimezone(pytz.timezone(check_user_access.tz)).strftime('%Y-%m-%d %H:%M:%S') if activity.create_date else False,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': activity_list,
                'limit': LIMIT,
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_count_notification', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_count_notification(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            activity_ids = request.env['mail.activity'].sudo().search([
                ('user_id.id', '=', check_user_access.id),
                ('res_model', 'in', ['xf.site.survey', 'project.task', 'stock.picking']),
                ('summary', '!=', False),
                ('active', '=', True),
            ])

            valid_activity_ids = activity_ids.filtered(lambda act: request.env[act.res_model].sudo().search_count([
                ('id', '=', act.res_id),
                ('active', '=', True),
            ]) > 0)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': len(valid_activity_ids),
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/notification/<int:notification_id>/mark_done', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def notification_mark_as_done(self, notification_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            notification = request.env['mail.activity'].sudo().browse(notification_id)

            if notification:
                notification.with_user(check_user_access)._action_done()

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Activity Mark As Done Successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Activity Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/notification/mark_all_as_done', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def notification_mark_all_as_done(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            body = json.loads(request.httprequest.data)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            loaded_ids = body.get('loaded_ids')

            notification_ids = request.env['mail.activity'].sudo().search([
                ('id', 'in', loaded_ids),
                ('user_id.id', '=', check_user_access.id),
                ('res_model', 'in', ['xf.site.survey', 'project.task', 'stock.picking']),
                ('summary', '!=', False),
                ('active', '=', True),
            ])

            if notification_ids:
                notification_ids.with_user(check_user_access)._action_done()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Notification Mark All As Done Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_start/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_start(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            project_task = request.env['project.task'].sudo().browse(task_id)
            if project_task:
                project_task.with_user(check_user_access).action_timer_start()
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Project Task Start Successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Project Task Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/postpone_installation/<int:project_task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def postpone_installation(self, project_task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)

            project_task = request.env['project.task'].with_user(check_user_access).browse(project_task_id)

            if project_task:
                with request.env.cr.savepoint():
                    is_installer = data.get('is_installer')
                    requestor = request.env['res.users'].browse(data.get('requestor'))
                    postpone_request_date = self.time_to_utc(datetime.strptime(data.get('requested_installation_date'), '%Y-%m-%d %H:%M:%S'), check_user_access) if data.get('is_request_date') else False
                    postpone_reason = data.get('postpone_reason')

                    if is_installer and postpone_request_date:
                        while request.env['project.task'].sudo()._check_red_installation_date(postpone_request_date):
                            postpone_request_date += timedelta(days=1)

                    if is_installer and requestor:
                        users = project_task.salesperson_id + project_task.installer_ids - requestor
                        summary = "Installer Requesting Postpone"
                        note = f"Work Order is postponed by {requestor.name}. Reason: {postpone_reason}"
                        project_task.sudo().send_notification(users, summary, note)

                    requested_postpone = request.env['xf.request.postpone.wizard'].sudo().create({
                        'task_id': project_task.id,
                        'is_rejected_work_permit': data.get('is_rejected_work_permit'),
                        'is_request_date': data.get('is_request_date'),
                        'postpone_reason': postpone_reason,
                        'postpone_request_date': postpone_request_date,
                    })

                    requested_postpone.with_user(check_user_access).action_submit_postpone_request();

                    project_task.with_user(check_user_access).write({'state': "06_postpone_requested"})
                
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Request Postpone Succesfully!'
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Installation Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
  
    @http.route('/api/project_task_mark_as_done/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_mark_as_done(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            project_task = request.env['project.task'].sudo().browse(task_id)

            if project_task:
                project_task.with_user(check_user_access).action_fsm_validate()

                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Project Task Mark As Done Successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return self.not_found_error_response(message='Project Task Not Found.')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_rejected_work_permit/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_rejected_work_permit(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)

            if not task:
                return self.not_found_error_response(message='Task not found.')

            with request.env.cr.savepoint():
                task.action_rejected_work_permit()
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Invoice Created Successfully.',
                }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_return_balance/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_return_balance(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            user = request.env['res.users'].sudo().get_user_by_token(token)
            if not isinstance(user, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            materials = data.get('materials')  # Already filtered by mobile
            driver_id = data.get('driver_id', False)
            reason = data.get('reason')
            _logger.info("Mobile sent materials: %s", materials)
            _logger.info("Driver ID: %s", driver_id)

            # Fetch the task
            task = request.env['project.task'].with_user(user).browse(task_id)
            if not task:
                return self.not_found_error_response("Task not found")

            # Fetch full material records based on IDs sent by mobile
            material_ids = [m['material_id'] for m in materials]
            material_records = request.env['xingfloor.project.task.material'].with_user(user).browse(material_ids)

            wizard_lines = []
            for mat in material_records:
                mobile_mat = next((m for m in materials if m['material_id'] == mat.id), {})
                wizard_lines.append((0, 0, {
                    'material_id': mat.id,
                    'used_qty': mobile_mat.get('used_qty', 0),
                    'product_uom_qty': mat.quantity,  # use actual quantity
                    'product_id': mat.product_id.id,
                    'product_uom_id': mat.product_id.uom_id.id,
                    'sale_line_id': mat.sale_line_id.id,
                }))

            # Create wizard
            wizard_vals = {
                'project_task_id': task.id,
                'driver_id': driver_id,
                'reason': reason,
                'jobsite_address': task.jobsite_address,
                'delivery_address': task.delivery_address,
                'xf_return_balance_material_ids': wizard_lines
            }
            wizard = request.env['xf.return.balance.wizard'].with_user(user).create(wizard_vals)

            # Call existing method to create return balance
            wizard.project_task_id.action_create_return_balance(
                wizard.xf_return_balance_material_ids,
                wizard.driver_id,
                reason=wizard.reason or ''
            )

            return Response(
                json.dumps({'code': 200, 'message': 'Return Balance Successfully'}),
                status=200,
                content_type='application/json'
            )

        except Exception as e:
            _logger.exception("Error in project_task_return_balance")
            return self.internal_server_error_response(message=str(e))

        
    @http.route('/api/project_task_touch_up/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_touch_up(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            task.action_touch_up()
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Touch Up Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_continue_next_time/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_continue_next_time(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            data = json.loads(request.httprequest.data)
            continue_next_time_reason = data.get('continue_next_time_reason')
            continue_next_time_request_date = data.get('continue_next_time_request_date')
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            request_continue_next_time = request.env['xf.request.continue.next.time.wizard'].with_user(check_user_access).create({
                "task_id": task.id,
                "requestor": check_user_access.id,
                "installation_date": task.installation_date,
                "continue_next_time_request_date": continue_next_time_request_date,
                "reason": continue_next_time_reason,
            })
            
            request_continue_next_time.action_request_continue_next_time()
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Request Continue Next Time Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_pause/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_pause(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            task.with_user(check_user_access).action_timer_pause()
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task Paused',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_resume/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_resume(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            task.with_user(check_user_access).action_timer_resume()
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task Resumed',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_get_stop_data/<int:task_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def project_task_get_stop_data(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)

            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            project_timer = request.env['timer.timer'].sudo().search([
                ('res_id', '=', task.id),
                ('res_model', '=', 'project.task')
            ], limit=1, order='id desc')

            rounded_hours = 0
            if project_timer.timer_start and task.display_timesheet_timer:
                rounded_hours = task._get_rounded_hours(project_timer._get_minutes_spent())
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': {
                    'rounded_hours': rounded_hours,
                }
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_stop/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_stop(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            time_spent = data.get('time_spent', False)
            description = data.get('description', False)

            if not time_spent:
                return self.bad_request_response(fields=['time_spent'])
            
            task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            project_task_create_timesheet = request.env['project.task.create.timesheet'].with_user(check_user_access).create({
                'task_id': task_id,
                'description': description,
                'time_spent': time_spent,
            })

            project_task_create_timesheet.save_timesheet()
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task Stop',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/get/announcement', tyoe='http', methods=['GET'], csrf=False, cors="*")
    def get_annoucement(self, **kw):
        announcement = request.env['xf.announcement'].search([('is_active','=',True)],limit=1, order='id desc')
        respon_api = []
        if announcement:
            respon_api.append({
                        'name': announcement.name,
                        'body': announcement.body,
                    })
        else:
            respon_api.append({
                    'name': "failed",
                })
        return json.dumps(respon_api)
        
    @http.route('/api/project_task_mark_as_inprogress/<int:task_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def project_task_mark_as_inprogress(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            task = request.env['project.task'].sudo().browse(task_id)
            
            if not task:
                return self.not_found_error_response(message='Task not found.')
            
            task.with_user(check_user_access).write({
                'state': '01_in_progress',
            })
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task Mark As In Progress',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/firebase_fcm_send', auth='none', methods=['POST'], csrf=False, cors="*")
    def firebase_fcm_send(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            title = data.get('title', False)
            body = data.get('body', False)

            required_fields = []

            if not title:
                required_fields.append('title')
            if not body:
                required_fields.append('body')

            if required_fields:
                return self.bad_request_response(fields=required_fields)
            
            check_user_access.sudo().firebase_fcm_send(title, body)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'FCM Message Sent',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/save_fcm_token', auth='none', methods=['POST'], csrf=False, cors="*")
    def save_fcm_token(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            data = json.loads(request.httprequest.data)
            fcm_token = data.get('fcm_token', False)
            device_id = data.get('device_id', False)

            required_fields = []

            if not fcm_token:
                required_fields.append('fcm_token')
            if not device_id:
                required_fields.append('device_id')

            if required_fields:
                return self.bad_request_response(fields=required_fields)
    
            request.env['xf.fcm.token'].sudo().create({
                'user_id': check_user_access.id,
                'device_id': device_id,
                'fcm_token': fcm_token,
                'user_agent': request.httprequest.headers.get('User-Agent'),
            })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'FCM Token Saved',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_product_product', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_product_product(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            product_product_ids = request.env['product.product'].with_user(check_user_access).search([], limit=10, order='id desc')

            product_product_list = []

            for product in product_product_ids:
                product_product_list.append({
                    'id': product.id,
                    'name': product.display_name,
                    'virtual_available': product.qty_available,
                    'uom_id': {
                        'id': product.uom_id.id,
                        'name': product.uom_id.name,
                    },
                    'uom_ids': product.uom_id.category_id.uom_ids.ids,
                    'installation_type_ids':[{'id':install_type.id,'name': install_type.name} for install_type in product.installation_type_ids]
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': product_product_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_product_product_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_product_product_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            # if type_id > 0:
            #     product_product_ids = request.env['product.product'].with_user(check_user_access).search([('name', 'ilike', search),('installation_type_ids','in',[type_id])], limit=10, order='id desc')

            #     product_product_list = []

            #     for product in product_product_ids:
            #         product_product_list.append({
            #             'id': product.id,
            #             'name': product.name,
            #             'virtual_available': product.virtual_available,
            #             'uom_id': {
            #                 'id': product.uom_id.id,
            #                 'name': product.uom_id.name,
            #             },
            #             'installation_type_ids':[{'id':install_type.id,'name': install_type.name} for install_type in product.installation_type_ids]
            #         })
            # else:
            product_product_ids = request.env['product.product'].with_user(check_user_access).search([('name', 'ilike', kw.get('search', ''))], limit=10, order='id desc')

            product_product_list = []

            for product in product_product_ids:
                uoms = request.env['uom.uom'].sudo().search([('category_id', '=', product.uom_id.category_id.id)])
                product_product_list.append({
                    'id': product.id,
                    'name': product.display_name,
                    'virtual_available': product.qty_available,
                    'uom_id': {
                        'id': product.uom_id.id,
                        'name': product.uom_id.name,
                    },
                    'uom_ids': [{
                        'id': uom.id,
                        'name': uom.name,
                    } for uom in uoms],
                    'installation_type_ids':[{'id':install_type.id,'name': install_type.name} for install_type in product.installation_type_ids]
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': product_product_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_product_category', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_product_category(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            product_category_ids = request.env['product.category'].with_user(check_user_access).search([], limit=10, order='id desc')

            product_category_list = []

            for product_category in product_category_ids:
                product_category_list.append({
                    'id': product_category.id,
                    'name': product_category.display_name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': product_category_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_product_category_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_product_category_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            product_category_ids = request.env['product.category'].with_user(check_user_access).search([('name', 'ilike', kw.get('search', ''))], limit=10, order='id desc')

            product_category_list = []

            for product_category in product_category_ids:
                product_category_list.append({
                    'id': product_category.id,
                    'name': product_category.display_name,
                })
                
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': product_category_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/get_latest_xf_supply_type', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_supply_type(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            xf_supply_type_ids = request.env['xf.supply.type'].with_user(check_user_access).search([], limit=10, order='id desc')

            xf_supply_type_list = []

            for supply_type in xf_supply_type_ids:
                xf_supply_type_list.append({
                    'id': supply_type.id,
                    'name': supply_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': xf_supply_type_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_supply_type_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_supply_type_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            xf_supply_type_ids = request.env['xf.supply.type'].with_user(check_user_access).search([('name', 'ilike', kw.get('search', ''))], limit=10, order='id desc')

            xf_supply_type_list = []

            for supply_type in xf_supply_type_ids:
                xf_supply_type_list.append({
                    'id': supply_type.id,
                    'name': supply_type.name,
                })

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': xf_supply_type_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_installation_type', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_installation_type(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            xf_installation_type_ids = request.env['xf.installation.type'].with_user(check_user_access).search([], limit=10, order='id desc')
            
            table_many2many_query = '''
                                        SELECT 
                                            type.id AS id, type.name AS installation_name, relation_model.installationtype_id AS product_id 
                                        FROM 
                                            xf_installation_type AS type 
                                        INNER JOIN 
                                            (SELECT 
                                                DISTINCT product_id,0 
                                            AS installationtype_id 
                                            FROM installation_product_rel 
                                            UNION ALL 
                                            SELECT 
                                                product_id,installationtype_id 
                                            FROM installation_product_rel) 
                                        AS relation_model 
                                        ON type.id=relation_model.product_id;
                                    '''
            request.env.cr.execute(table_many2many_query)
            table_res = request.env.cr.fetchall()
            

            xf_installation_type_list = []
            
            for pair in table_res:
                # for installation_type in xf_installation_type_ids:
                # if pair[0]==installation_type.id:
                xf_installation_type_list.append({
                    'id': pair[0],
                    'name': pair[1],
                    'product_id':pair[2]
                })
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': xf_installation_type_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_xf_installation_type_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_installation_type_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            # if product_id > 0:
            #     product_selected = request.env['product.product'].with_user(check_user_access).browse(int(product_id))
            #     xf_installation_type_ids = request.env['xf.installation.type'].with_user(check_user_access).search([('id','in',product_selected.installation_type_ids.mapped('id')),('name', 'ilike', search)], limit=10, order='id desc')

            #     xf_installation_type_list = []

            #     for installation_type in xf_installation_type_ids:
            #         xf_installation_type_list.append({
            #             'id': installation_type.id,
            #             'name': installation_type.name,
            #         })
            # else:
            xf_installation_type_ids = request.env['xf.installation.type'].with_user(check_user_access).search([('name', 'ilike', kw.get('search', ''))], limit=10, order='id desc')

            xf_installation_type_list = []

            for installation_type in xf_installation_type_ids:
                xf_installation_type_list.append({
                    'id': installation_type.id,
                    'name': installation_type.name,
                })
                

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': xf_installation_type_list,
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_topup_product/<int:task_id>', auth='none', methods=['POST'], csrf=False, cors="*")
    def proejct_task_top_up_product(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
           
            data = json.loads(request.httprequest.data)

            project_task = request.env['project.task'].with_user(check_user_access).browse(task_id)

            if not project_task:
                return self.not_found_error_response(message='Task not found.')
            
            topup_type = data.get('topup_type', False)
            topup_reason = data.get('topup_reason', False)
            topup_materials = data.get('topup_materials', [])

            required_fields = []

            # if not topup_type:
            #     required_fields.append('topup_type')
            if not topup_materials:
                required_fields.append('topup_materials')
            
            if required_fields:
                return self.bad_request_response(fields=required_fields)
            
            topup_wizard = request.env['xf.top.up.product.wizard'].with_user(check_user_access).create({
                'sale_id': project_task.sale_line_id.order_id.id,
                'reason_type': topup_type,
                'topup_reason': topup_reason,
                'xf_topup_product_line_ids': [(0,0,{
                    'product_id': material.get('product_id'),
                    'quantity': material.get('quantity'),
                    'product_uom': material.get('uom_id'),
                }) for material in topup_materials],
            })

            topup_wizard.action_create_topup_product()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Add On Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/project_task_touchup_product/<int:task_id>', auth='none', methods=['POST'], csrf=False, cors="*")
    def proejct_task_touch_up_product(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
           
            data = json.loads(request.httprequest.data)

            project_task = request.env['project.task'].with_user(check_user_access).browse(task_id)

            if not project_task:
                return self.not_found_error_response(message='Task not found.')
            
            touchup_charge = data.get('touchup_charge', 0)
            touchup_reason = data.get('touchup_reason', False)
            touchup_materials = data.get('touchup_materials', [])

            required_fields = []

            if not touchup_materials:
                required_fields.append('touchup_materials')
            
            if required_fields:
                return self.bad_request_response(fields=required_fields)
            
            touchup_wizard = request.env['xf.touch.up.order.wizard'].with_user(check_user_access).create({
                'sale_id': project_task.sale_line_id.order_id.id,
                'touchup_amount': touchup_charge,
                'touchup_reason': touchup_reason,
                'xf_touchup_order_line_ids': [(0,0,{
                    'product_id': material.get('product_id'),
                    'quantity': material.get('quantity'),
                    'product_uom': material.get('uom_id'),
                }) for material in touchup_materials],
            })

            touchup_wizard.action_create_touchup_order()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Touch Up Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_exchange_product/<int:task_id>', auth='none', methods=['POST'], csrf=False, cors="*")
    def project_task_exchange_product(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
        
            project_task = request.env['project.task'].with_user(check_user_access).browse(task_id)
            if not project_task:
                return self.not_found_error_response(message='Task not found.')

            sale_order = project_task.sale_line_id.order_id
            if not sale_order:
                return self.bad_request_response(fields=['sale_order'], message='Sale order not found.')

            data = json.loads(request.httprequest.data)
            exchange_reason = data.get('exchange_reason', False)
            exchange_materials = data.get('exchange_materials', [])

            if not exchange_materials:
                return self.bad_request_response(fields=['exchange_materials'], message='No products selected.')

            exchange_order = sale_order.sudo().copy({
                'is_exchange_order': True,
                'exchange_sale_id': sale_order.id,
                'exchange_reason': exchange_reason,
                'survey_date': False,
                'delivery_date': False,
                'installation_date': False,
                'surveyor_id': False,
                'driver_id': False,
                'installer_ids': False,
                'order_line': [],
            })

            order_line_vals = []

            for material in exchange_materials:
                product_id = int(material.get('product_id'))
                quantity = float(material.get('quantity'))
                uom_id = int(material.get('uom_id'))

                original_line = sale_order.order_line.filtered(lambda l: l.product_id.id == product_id)
                
                if not original_line:
                    _logger.warning("No original line found for product_id %s", product_id)
                    continue
                
                reference_line = original_line[0]
                
                line_vals = {
                    'product_id': reference_line.product_id.id,
                    'product_uom_qty': quantity,
                    'product_uom': uom_id,
                    'price_unit': reference_line.price_unit,
                    'supply_install_id': reference_line.supply_install_id.id if reference_line.supply_install_id else False,
                    'installation_group_id': reference_line.installation_group_id.id if reference_line.installation_group_id else False,
                    'area': reference_line.area,
                    'name': reference_line.name,
                    'tax_id': [(6, 0, reference_line.tax_id.ids)] if reference_line.tax_id else [],
                }
                order_line_vals.append((0, 0, line_vals))

            exchange_order.sudo().write({'order_line': order_line_vals})

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Exchange Order Created Successfully.',
                'action': {
                    'name': 'Exchange Order',
                    'type': 'ir.actions.act_window',
                    'view_mode': 'tree,form',
                    'res_model': 'sale.order',
                    'domain': [('id', '=', exchange_order.id)],
                }
            }), status=HTTPStatus.OK.value, content_type='application/json')

        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    def _get_xf_contractor_value(self, contractor):
        return {
            'id': contractor.id,
            'name': contractor.name,
        }

    @http.route('/api/get_xf_contractor_search', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_xf_contractor_search(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            contractor_ids = request.env['xf.contractor'].sudo().search([('name', 'ilike', kw.get('search', ''))])

            contractor_list = []

            for contractor in contractor_ids:
                contractor_list.append(self._get_xf_contractor_value(contractor))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': contractor_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_latest_xf_contractor', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_latest_xf_contractor(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            contractor_ids = request.env['xf.contractor'].sudo().search([
                ('name', '!=', 'All'),
                ('name', '!=', False),
            ], order="id desc", limit=10)

            contractor_list = []

            for contractor in contractor_ids:
                contractor_list.append(self._get_xf_contractor_value(contractor))

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'data': contractor_list
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/userImage/<int:user_id>', type='http', auth="public", cors="*")
    def user_image(self, user_id, **kw):
        try:
            user = request.env['res.users'].sudo().browse(user_id)
            user_image = user.image_1920

            if user_image:
                try:
                    image = base64.b64decode(self.svg_to_base64_jpg(user_image))
                except Exception as e:
                    image = base64.b64decode(user_image)

                return request.make_response(image, headers=[('Content-Type', 'image/jpeg')])
            else:
                return werkzeug.utils.redirect("/web/static/img/user_placeholder.jpg")
            
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/imageGallery/<int:gallery_id>', type='http', auth="public", cors="*")
    def image_gallery(self, gallery_id, **kw):
        try:
            gallery = request.env['xf.image.gallery'].sudo().browse(gallery_id)
            gallery_image = gallery.image

            if gallery_image:
                try:
                    image = base64.b64decode(self.svg_to_base64_jpg(gallery_image))
                except Exception as e:
                    image = base64.b64decode(gallery_image)

                return request.make_response(image, headers=[('Content-Type', 'image/jpeg')])
            else:
                return
            
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/update_installation_material_usage/<int:material_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def update_installation_material_usage(self, material_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            data = json.loads(request.httprequest.data)
            used_qty = data.get('used_qty', 0)

            add_material_usage_wizard = request.env['xf.add.material.usage.wizard'].with_user(check_user_access).create({
                'project_task_material_id': material_id,
                'user_id': check_user_access.id,
                'used_qty': used_qty
            })

            add_material_usage_wizard.action_add_material_usage()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Material Usage Updated Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_activity_by_id/<int:activity_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_activity_by_id(self, activity_id, **kw):
        try:
            activity_id = request.env['mail.activity'].sudo().browse(activity_id)

            if not activity_id:
                return self.not_found_error_response(message='Activity not found.')
            
            data =  {
                'id': activity_id.id,
                'res_model': activity_id.res_model,
                'res_id': activity_id.res_id,
                'is_less_pricelist': activity_id.is_less_pricelist,
                'is_credit_limit': activity_id.is_credit_limit,
            }
           
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Activity Found',
                'data': data
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/check_sale_order_activity/<int:sale_order_id>', auth='none', methods=['GET'], csrf=False, cors="*")
    def check_sale_order_activity(self, sale_order_id, **kw):
        try:
            if not sale_order_id:
                return self.bad_request_response(fields=['sale_order_id'])

            sale_order = request.env['sale.order'].sudo().browse(sale_order_id)

            if not sale_order:
                return self.not_found_error_response(message='Sale Order not found.')
            
            credit_limit_activity = request.env['mail.activity'].sudo().search([
                ('res_model', '=', 'sale.order'),
                ('res_id', '=', sale_order.id),
                ('is_credit_limit', '=', True),
            ], limit=1)
            
            less_price_order_line = sale_order.order_line.filtered(lambda x: x.is_less_pricelist)
            
            if credit_limit_activity and less_price_order_line:
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Activity Warning',
                    'data': True
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Activity Not Found',
                    'data': False
                }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/mark_as_done_activities/<int:res_id>/<string:res_model>', auth='none', methods=['GET'], csrf=False, cors="*")
    def action_mark_as_done_activities(self, res_id, res_model, **kw):
        try:
            if not res_id:
                return self.bad_request_response(fields=['res_id'])

            if not res_model:
                return self.bad_request_response(fields=['res_model'])
            
            activity = request.env['mail.activity'].sudo().search([
                ('res_model', '=', res_model),
                ('res_id', '=', res_id),
            ], limit=1)
            
            if activity:
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Activity Warning',
                    'data': True
                }), status=HTTPStatus.OK.value, content_type='application/json')
            else:
                return Response(json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Activity Not Found',
                    'data': False
                }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
      
    @http.route('/api/generate_file_upload_token', auth='none', methods=['GET'], csrf=False, cors="*")
    def generate_file_upload_token(self, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            xf_vital_signature_file_upload = request.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_file_upload')
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            self._get_file_upload_memory_percentage()

            user_id = check_user_access.id
        
            # Generate a new token
            token_expiration = datetime.now(timezone.utc).timestamp() + 1800   # 30 minutes expiration

            token_payload = {
                'user_id': user_id,
                'exp': token_expiration
            }

            file_upload_token = jwt.encode(token_payload, xf_vital_signature_file_upload, algorithm='HS256')
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'File Upload Token Generated',
                'token': file_upload_token
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/get_report_base64/<reportname>/<docids>', auth='none', methods=['GET'], csrf=False, cors="*")
    def get_report_base64(self, reportname, docids=None, **data):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            if not docids:
                return self.bad_request_response(fields=['docids'])

            report = request.env['ir.actions.report'].sudo()
            docids = [int(i) for i in docids.split(',') if i.isdigit()]
        
            pdf = report._render_qweb_pdf(reportname, docids, data=data)

            if not pdf:
                return self.not_found_error_response(message='Report not found or no data available.')
            
            encoded_pdf = base64.b64encode(pdf[0]).decode('utf-8') 

            return Response(
                json.dumps({
                    'code': HTTPStatus.OK.value,
                    'message': 'Report Generated',
                    'data': encoded_pdf
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/generate_presigned_post', auth='none', methods=['POST'], csrf=False, cors="*")
    def generate_presigned_post(self, **kwargs):
        """Generate a presigned URL for uploading to S3."""

        token = request.httprequest.headers.get('Authorization')
        token = self.split_bearer_token(token)

        # Validate token
        check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

        # Check if user is valid
        if not isinstance(check_user_access, models.Model):
            return self.unauthorized_response()

        data = json.loads(request.httprequest.data)
        filename = data.get("filename")
        mimetype = data.get("mimetype")
        res_model = data.get("res_model")
        res_id = data.get("res_id")

        try:
            if not filename or not mimetype or not res_model or not res_id:
                # return {"error": "Missing required parameters."}
                return self.bad_request_response(fields=['filename', 'mimetype', 'res_model', 'res_id'])
            
            # Get bucket from config
            bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')

            if not bucket_id:
                return self.bad_request_response(fields=['sgeede_amazon_s3_bucket_id'])
            
            bucket = request.env['sgeede.amazon.bucket'].sudo().browse(int(bucket_id))

            if not bucket.exists():
                return self.not_found_error_response(message='Configured S3 bucket does not exist.')
            
            presigned_post = bucket._generate_presigned_post(filename, mimetype, res_model, res_id)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Presigned URL generated successfully.',
                'data': {
                    'presigned_post': presigned_post,
                    'user': {
                        'id': check_user_access.id,
                        'name': check_user_access.name,
                    }
                }
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/create_object', auth='none', methods=['POST'], csrf=False, cors="*")
    def create_object(self, **kwargs):
        token = request.httprequest.headers.get('Authorization')
        token = self.split_bearer_token(token)

        # Validate token
        check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

        # Check if user is valid
        if not isinstance(check_user_access, models.Model):
            return self.unauthorized_response()

        data = json.loads(request.httprequest.data)
        filename = data.get("filename")
        mimetype = data.get("mimetype")
        res_model = data.get("res_model")
        res_id = data.get("res_id")
        object_name = data.get("object_name")
        extra = data.get("extra")

        bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')
        
        if not bucket_id:
            return self.not_found_error_response(message='No S3 bucket configured.')

        try:
            if not all([filename, mimetype, res_model, res_id, object_name, bucket_id]):
                return self.bad_request_response(fields=['filename', 'mimetype', 'res_model', 'res_id', 'object_name', 'bucket_id'])
            
            bucket_id = int(bucket_id)
            bucket_id = request.env['sgeede.amazon.bucket'].sudo().browse(bucket_id)
            res_id = int(res_id)
            prepared_file_name = bucket_id._prepare_file_name(res_model, res_id, check_user_access, filename, extra=extra)

            obj = request.env['sgeede.amazon.object'].with_user(check_user_access).create({
                'name': prepared_file_name,
                'mime_type': mimetype,
                'res_model': res_model,
                'res_id': res_id,
                'object_name': object_name,
                'bucket_id': bucket_id.id,
            })
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Object created successfully.',
                'data': {
                    'object_id': obj.id,
                    'object_name': obj.object_name,
                    'filename': obj.name,
                    'mimetype': obj.mime_type,
                    'res_model': obj.res_model,
                    'res_id': obj.res_id,
                }
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))
        
    @http.route('/api/delete_object', auth='none', methods=['POST'], csrf=False, cors="*")
    def delete_object(self, **kwargs):
        token = request.httprequest.headers.get('Authorization')
        token = self.split_bearer_token(token)

        # Validate token
        check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

        # Check if user is valid
        if not isinstance(check_user_access, models.Model):
            return self.unauthorized_response()
        
        data = json.loads(request.httprequest.data)
        object_id = data.get("object_id")
        object_name = data.get("object_name")
        try:
            if object_id:
                obj = request.env['sgeede.amazon.object'].sudo().browse(object_id)
                if not obj.exists():
                    return self.not_found_error_response(message='Object not found.')
                # Delete from S3
                obj.bucket_id.delete_object(obj.object_name)
                # Delete record
                obj.unlink()
            elif object_name:
                # Find bucket from config
                bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')

                if not bucket_id:
                    return self.not_found_error_response(message='No S3 bucket configured.')
                
                bucket = request.env['sgeede.amazon.bucket'].sudo().browse(int(bucket_id))
                bucket.delete_object(object_name)
            else:
                return self.bad_request_response(fields=['object_id', 'object_name'])
            
            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Object deleted successfully.'
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_send_remark/<int:task_id>', auth='none', methods=['POST'], csrf=False, cors="*")
    def project_task_send_remark(self, task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)
            
            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)
            
            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
           
            data = json.loads(request.httprequest.data)

            project_task = request.env['project.task'].with_user(check_user_access).browse(task_id)

            if not project_task:
                return self.not_found_error_response(message='Task not found.')
            
            remark_text = data.get('remark_text', False)

            if not remark_text:
                return self.bad_request_response(fields=['remark_text'])
            
            project_task.action_save_remark(remark_text)

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Remark Sent Successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/delete_project_task_remark/<int:remark_id>', auth='none', methods=['DELETE'], csrf=False, cors="*")
    def delete_project_task_remark(self, remark_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            remark = request.env['xf.project.task.remarks'].with_user(check_user_access).browse(remark_id)
            if not remark:
                return self.not_found_error_response(message='Remark not found.')
            
            remark.unlink()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Remark deleted successfully.'
            }), status=HTTPStatus.OK.value, content_type='application/json')
        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/update_mark_as_unprepare/<int:picking_id>', auth='none', methods=['PATCH'], csrf=False, cors="*")
    def update_mark_as_unprepare(self, picking_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()

            picking = request.env['stock.picking'].with_user(check_user_access).browse(picking_id)

            if not picking:
                return self.not_found_error_response(message='Stock Picking not found.')
            
            picking.action_unprepare()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Stock Picking marked as unprepared successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')


        except Exception as e:
            return self.internal_server_error_response(message=str(e))

    @http.route('/api/project_task_done_bring_together/<int:project_task_id>', auth='none', methods=['PUT'], csrf=False, cors="*")
    def project_task_done_bring_together(self, project_task_id, **kw):
        try:
            token = request.httprequest.headers.get('Authorization')
            token = self.split_bearer_token(token)

            # Validate token
            check_user_access = request.env['res.users'].sudo().get_user_by_token(token)

            # Check if user is valid
            if not isinstance(check_user_access, models.Model):
                return self.unauthorized_response()
            
            project_task = request.env['project.task'].with_user(check_user_access).browse(project_task_id)
            project_task.action_done_bring_together()

            return Response(json.dumps({
                'code': HTTPStatus.OK.value,
                'message': 'Project Task done bring together successfully.',
            }), status=HTTPStatus.OK.value, content_type='application/json')
                
        except Exception as e:
            return self.internal_server_error_response(message=str(e))