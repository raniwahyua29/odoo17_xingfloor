import ast
import logging
import uuid
import jwt
import firebase_admin

from collections import defaultdict
from dateutil.relativedelta import relativedelta
from markupsafe import Markup
from http import HTTPStatus
from pathlib import Path

from odoo import api, fields, models, tools, _
from odoo.addons.http_routing.models.ir_http import slug, unslug
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import is_html_empty
from firebase_admin import credentials, messaging
from pyfcm import FCMNotification

cred = credentials.Certificate(str(Path(__file__).resolve().parents[1] / 'security/firebase-admin-sdk.json'))
firebase_admin.initialize_app(cred)

class ResUsers(models.Model):
    _inherit = 'res.users'

    xf_user_type_ids = fields.Many2many('xf.user.type', 'xf_user_type_user_rel','xf_user_type_id','user_id',string="User Type")
    xingfloor_user_type = fields.Selection([
        ('worker', 'Worker'),
        ('driver', 'Driver'),
        ('surveyor', 'Surveyor'),
        ('installer', 'Installer'),
        ('salesperson', 'Salesperson'),
        ('touch_up', 'Touch-Up Specialist'),
        ('preparer', 'Preparer'),
        ('other', 'Other'),
    ], string="Xingfloor User Type")
    share = fields.Boolean(compute='_compute_share', compute_sudo=True, string='Share User', store=True,
         help="External user with limited access, created only for the purpose of sharing data.", copy=True)
    sales_target = fields.Float(string="Sales Target", default=0.0)

    default_invoice_tnc = fields.Many2one('xf.terms.and.conditions.config')
    default_sale_tnc = fields.Many2one('xf.terms.and.conditions.config')
    
    default_invoice_tnc_lh = fields.Many2one('xf.terms.and.conditions.config')
    default_sale_tnc_lh = fields.Many2one('xf.terms.and.conditions.config')

    xf_user_crm_type = fields.Selection([
        ('indoor', 'Indoor'),
        ('outdoor', 'Outdoor')
    ], string="CRM Type", default='indoor')


    def _get_subcon_domain(self):
        return [('code', '!=', 'INTERNAL_AND_EXTERNAL')]

    subcon = fields.Many2one('xf.contractor', string='Subcon', domain=_get_subcon_domain)
    supervisor_ids = fields.Many2many('res.users', 'user_xingfloor_users_rel', 'user_xingfloor_id', 'users_id', string='Supervisors')

    menu_ids = fields.Many2many('ir.ui.menu', string="Menus")
    is_show_in_planning = fields.Boolean(
        string="Show in Planning",
        default=False,
        help="If enabled, this user may appear as an empty row in Planning Gantt when grouped by "
        "resource (for driver users linked to a resource).",
    )

    def write(self, vals):
        print('XXXXXXXXx')
        res = super(ResUsers, self).write(vals)
        for usr in res:
            driver_installer_menu_ids = usr.company_id.driver_installer_menu_ids
            if usr.xf_user_type_ids and driver_installer_menu_ids and vals.get('xf_user_type_ids'):
                user_types = usr.xf_user_type_ids.mapped('type')
                if ('driver' in user_types or 'installer' in user_types)\
                 and 'admin' not in user_types and 'salesperson' not in 'user_types':
                    menus = usr.menu_ids
                    default_menus = driver_installer_menu_ids
                    visible_menus = default_menus | menus
                    usr.menu_ids = visible_menus
                if 'salesperson' in user_types or 'admin' in user_types:
                    usr.menu_ids = False
        return res

    @api.onchange('xf_user_type_ids')
    def onchange_xf_user_type_ids(self):
        for usr in self:
            driver_installer_menu_ids = usr.company_id.driver_installer_menu_ids
            if usr.xf_user_type_ids and driver_installer_menu_ids:
                user_types = usr.xf_user_type_ids.mapped('type')
                if ('driver' in user_types or 'installer' in user_types)\
                 and 'admin' not in user_types and 'salesperson' not in 'user_types':
                    menus = usr.menu_ids
                    default_menus = driver_installer_menu_ids
                    visible_menus = default_menus | menus
                    usr.update({'menu_ids': visible_menus})
                if 'salesperson' in user_types or 'admin' in user_types:
                    usr.update({'menu_ids': False})

    @api.model
    def create(self, vals):
        res = super(ResUsers, self).create(vals)
        for usr in res:
            driver_installer_menu_ids = usr.company_id.driver_installer_menu_ids
            if usr.xf_user_type_ids and driver_installer_menu_ids and vals.get('xf_user_type_ids'):
                user_types = usr.xf_user_type_ids.mapped('type')
                if ('driver' in user_types or 'installer' in user_types)\
                 and 'admin' not in user_types and 'salesperson' not in 'user_types':
                    menus = usr.menu_ids
                    default_menus = driver_installer_menu_ids
                    visible_menus = default_menus | menus
                    usr.menu_ids = visible_menus
                if 'salesperson' in user_types or 'admin' in user_types:
                    usr.menu_ids = False
        return res

    @api.depends('groups_id')
    def _compute_share(self):
        check_users = self.env['res.users'].search([('share','=',True)])
        user_group_id = self.env['ir.model.data']._xmlid_to_res_id('xingfloor_custom.xf_license_users')
        internal_users = self.filtered_domain([('groups_id', 'in', [user_group_id])])
        internal_users.share = False
        (self - internal_users).share = True

    def _prepare_token_user(self):
        self.ensure_one()

        return {
            'id': self.id,
            'name': self.name,
            'email': self.login,
            'image': str(self.image_1920),
            'roles': self.xf_user_type_ids.mapped("type"),
            'is_admin': self.has_group('base.group_erp_manager'),
        }

    def get_user_by_token(self, token, isDict=False):
        try:
            vital_signature_token = self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_vital_signature_token')

            # Decode token for token validation
            jwt.decode(token, vital_signature_token, algorithms=['HS256'])

            user_signature_token_id = self.env['xf.access.token'].search([('access_token', '=', token)], limit=1)

            if not user_signature_token_id:
                return {
                    'code': HTTPStatus.UNAUTHORIZED.value,
                    'message': 'Invalid access token.'
                }

            user = user_signature_token_id.user_id
            
            if user:
                if isDict == True:
                    return {
                        'code': HTTPStatus.OK.value,
                        'data': user._prepare_token_user()
                    }
                else:
                    return user
            else:
                return {
                    'code': HTTPStatus.NOT_FOUND.value,
                    'message': 'User not found.'
                }

        except jwt.ExpiredSignatureError:
            return {
                'code': HTTPStatus.UNAUTHORIZED.value,
                'message': 'Access token has expired.'
            }
        except jwt.InvalidTokenError:
            return {
                'code': HTTPStatus.UNAUTHORIZED.value,
                'message': 'Invalid access token.'
            }
        
    def action_delete_all_expire_tokens(self):
        self.env['xf.access.token'].search([
            ('expired_at', '<', fields.Datetime.now()),
        ]).unlink()

        self.env['xf.refresh.token'].search([
            ('expired_at', '<', fields.Datetime.now()),
        ]).unlink()

    def send_batch_messages(self, tokens, title, body):
        # Prepare messages
        message = messaging.MulticastMessage(
            android=messaging.AndroidConfig(
                priority='high',
                notification=messaging.AndroidNotification(
                    title=title,
                    body=body,
                    priority='high',
                    channel_id='xf_notification_channel_id',
                ),
            ),
            apns=messaging.APNSConfig(
                payload=messaging.APNSPayload(
                    aps=messaging.Aps(
                        alert=messaging.ApsAlert(
                            title=title,
                            body=body,
                        ),
                    ),
                ),
            ),
            data={
                'title': title,
                'body': body,
            },
            
            tokens=tokens,
        )
        
        # Send batch messages
        try:
            response = messaging.send_each_for_multicast(message)
            
            # Check the response
            logging.info(f"Successfully sent message: {response.success_count}")
            logging.info(f"Failed to send message: {response.failure_count}")

            # Detailed error handling
            for resp in response.responses:
                if not resp.success:
                    logging.error(f'Failed message: {resp.exception}')

        except Exception as e:
            raise ValidationError(str(e))


    def firebase_fcm_send(self, title="Xingfloor", body=False):
        all_user_fcm_token = self.env['xf.fcm.token'].sudo().search([
            ('user_id', 'in', self.ids),
        ]).mapped('fcm_token')

        if all_user_fcm_token:
            self.send_batch_messages(all_user_fcm_token, title, body)
            
    def get_available_users(self, user_type, new_date=False, new_date_to=False):

        new_date_to = new_date_to or new_date
  
        if isinstance(user_type, str):
            user_type = [user_type]

        if not new_date:
            leave_ids = self.env['hr.leave']
        else:
            leave_ids = self.env['hr.leave'].sudo().search(
            [
                ("state", "=", "validate"),
                ("date_from", "<=", new_date_to),
                ("date_to", ">=", new_date),
            ]
        )
            
        user_ids = self.env['res.users'].sudo().search([('xf_user_type_ids.type', 'in', user_type)])

        users = user_ids.filtered(
            lambda user: not leave_ids.filtered(
                lambda leave: leave.employee_id.user_id.id == user.id
            )
        )

        if self.env.context.get('surveyor') == True:
            users = users.filtered(lambda x: 'surveyor' in x.xf_user_type_ids.mapped('type'))
        return users.ids

    def write(self, vals):    
        res = super(ResUsers, self).write(vals)
        if 'name' in vals:
            self.env['stock.picking'].search([('driver_id', 'in', self.ids)])._compute_combined_group_key()

        for user in self:
            if vals.get('xf_user_type_ids'):
                command = vals.get('xf_user_type_ids')

                ids_to_remove = [entry[1] for entry in command if entry[0] == 3]
                if ids_to_remove:
                    remove_groups = self.env['xf.user.type'].search([('id', 'in', ids_to_remove)])
                    remove_groups_ids = remove_groups.mapped('groups_ids')
                    # exist_groups = user.groups_id
                    groups_to_remove = []
                    other_role = user.mapped('xf_user_type_ids')
                    if other_role:
                        existing_groups = other_role.mapped('groups_ids')
                        groups_to_remove = remove_groups_ids - existing_groups
                    else:
                        groups_to_remove = remove_groups_ids
                    user.groups_id = [(3, group.id) for group in groups_to_remove]
                    
                ids_to_add = [entry[1] for entry in command if entry[0] in [4, 6]]
                if ids_to_add:
                    new_groups = self.env['xf.user.type'].search([('id', 'in', ids_to_add)])
                    new_groups_ids = new_groups.mapped('groups_ids')
                    existing_groups = user.groups_id
                    groups_to_add = new_groups_ids - existing_groups
                    if groups_to_add:
                        user.groups_id |= groups_to_add 
        return res

    # @api.onchange('xf_user_type_ids')
    # def onchange_xf_user_type_ids(self):
    #     if self.xf_user_type_ids:
    #         other_roles = self.env['xf.user.type'].sudo().search([('id', 'not in', self.xf_user_type_ids.ids)])
    #         groups_to_remove = other_roles.mapped('groups_ids')
    #         groups_to_add = self._origin.xf_user_type_ids.mapped('groups_ids').ids
            
    #         exist_group = self.groups_id
    #         for rm_group in groups_to_remove:
    #             groups = exist_group | rm_group
    #             # self.write({'groups_id': [(3, rm_group)]})
                
    #         # for add_group in groups_to_add:
    #             # self.write({'groups_id': [(4, add_group)]})
