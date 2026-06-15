# -*- coding: utf-8 -*-
import re
import base64
import requests
from odoo import models

class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def load_web_menus(self, debug):
        """ Loads all menu items (all applications and their sub-menus) and
        processes them to be used by the webclient. Mainly, it associates with
        each application (top level menu) the action of its first child menu
        that is associated with an action (recursively), i.e. with the action
        to execute when the opening the app.

        :return: the menus (including the images in Base64)
        """
        menus = self.load_menus(debug)

        web_menus = {}
        for menu in menus.values():
            if not menu['id']:
                # special root menu case
                web_menus['root'] = {
                    "id": 'root',
                    "name": menu['name'],
                    "children": menu['children'],
                    "appID": False,
                    "xmlid": "",
                    "actionID": False,
                    "actionModel": False,
                    "webIcon": None,
                    "webIconData": None,
                    "webIconDataMimetype": None,
                    "backgroundImage": menu.get('backgroundImage'),
                }
            else:
                action = menu['action']

                if menu['id'] == menu['app_id']:
                    # if it's an app take action of first (sub)child having one defined
                    child = menu
                    while child and not action:
                        action = child['action']
                        child = menus[child['children'][0]] if child['children'] else False

                action_model, action_id = action.split(',') if action else (False, False)
                action_id = int(action_id) if action_id else False

                web_menus[menu['id']] = {
                    "id": menu['id'],
                    "name": menu['name'],
                    "children": menu['children'],
                    "appID": menu['app_id'],
                    "xmlid": menu['xmlid'],
                    "actionID": action_id,
                    "actionModel": action_model,
                    "webIcon": menu['web_icon'],
                    "webIconData": menu['web_icon_data'],
                    "webIconDataMimetype": menu['web_icon_data_mimetype'],
                }

        my_icons = ['account', 'account_accountant', 'account_consolidation', 'appointment', 'approvals', 'apps', 'stock_barcode', 'spreadsheet_dashboard', 
        'calendar', 'contacts', 'crm', 'documents', 'fleet', 'frontdesk', 'helpdesk', 'hr', 'hr_appraisal', 'hr_attendance', 'hr_expense', 'hr_holidays', 
        'hr_payroll', 'hr_recruitment', 'knowledge', 'lunch', 'mail', 'maintenance', 'mass_mailing', 'mrp', 'planning', 'point_of_sale', 'pos_preparation_display', 
        'project', 'project_todo', 'purchase', 'quality_control', 'repair', 'room', 'sale_management', 'sale_renting', 'sale_subscription', 'settings', 'sign', 
        'social', 'stock', 'survey', 'hr_timesheet', 'website', 'event', 'website_slides', 'data_recycle', 'hr_referral', 'im_livechat', 'industry_fsm',
        'marketing_automation', 'mass_mailing_sms', 'mrp_plm', 'mrp_workorder', 'utm', 'whatsapp']

        for menu in web_menus.values():
            # web icons for app root web_menus
            if menu['id'] == menu['appID']:
                webIcon = menu.get('webIcon', '')
                webIconlist = webIcon and webIcon.split(',')
                iconClass = color = backgroundColor = None
                if webIconlist:
                    if len(webIconlist) >= 2:
                        iconClass, color = webIconlist[:2]
                    if len(webIconlist) == 3:
                        backgroundColor = webIconlist[2]

                is_theme_icon = False
                if menu.get('webIcon'):
                    module, path = menu.get('webIcon').split(',')
                    print(module)
                    if module in my_icons:
                        menu['webIconData'] = '/sgeede_theme/static/src/img/app_icon/%s.png' % module
                        is_theme_icon = True
                    elif module == 'base' and path == 'static/description/modules.png':
                        menu['webIconData'] = '/sgeede_theme/static/src/img/app_icon/apps.png'
                        is_theme_icon = True
                    elif module == 'base' and path == 'static/description/settings.png':
                        menu['webIconData'] = '/sgeede_theme/static/src/img/app_icon/settings.png'
                        is_theme_icon = True

                if is_theme_icon:
                    menu['webIconData'] = base64.b64encode(requests.get(self.env.company.get_base_url() + str(menu['webIconData'])).content)

                if menu.get('webIconData'):
                    menu['webIconData'] = re.sub(r'\s/g', "", ('data:%s;base64,%s' % (menu['webIconDataMimetype'], menu['webIconData'].decode('utf-8'))))
                elif backgroundColor is not None:  # Could split in three parts?
                    menu['webIcon'] = ",".join([iconClass or "", color or "", backgroundColor])
                else:
                    menu['webIconData'] = '/web_enterprise/static/img/default_icon_app.png'

        return web_menus