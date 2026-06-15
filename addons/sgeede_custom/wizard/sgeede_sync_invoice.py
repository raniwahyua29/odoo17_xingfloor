# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import requests
import xmlrpc.client
import ssl

class SgeedeSyncInvoice(models.TransientModel):
    _name = 'sgeede.sync.invoice'
    
    invoice_date = fields.Datetime('Invoice Date', default=datetime.now())
    results = fields.Html('Results')
    invoice_ids = fields.One2many('sgeede.sync.invoice.line', 'sync_invoice_id', string='Invoices')
    
    def action_sync(self):
        failed_info = ""
        success_info = ""
        if any(not rec.sync_company_id for rec in self.invoice_ids):
            raise UserError(_('Company & Journal cannot be empty!'))

        for rec in self.invoice_ids:
            if rec.invoice_id.partner_id.partner_server_version == 15:
                res = self.action_sync_invoice_v15(rec)
            elif rec.invoice_id.partner_id.partner_server_version == 16:
                res = self.action_sync_invoice_v16(rec)
            else:
                res = self.action_sync_invoice_v11(rec)

            if res['status'] == 200:
                success_info += res['message']
            elif res['status'] == 500:
                failed_info += res['message']

        self.results = f'SUCCESS OPERATION{success_info}<br/><br/>FAILED OPERATION{failed_info}'
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_invoice')
        action['res_id'] = self.id
        action['context'] = {'default_invoice_ids': self.ids}

        return action
    
    def action_sync_invoice_v15(self, record):
        context = dict(self._context or {})
        invoice = record.invoice_id
        customer = invoice.partner_id
        company = self.env.user.company_id

        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        if not base_url or not db_name or not username or not password:
            return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please configure your company Server URL!'}
        
        if customer.is_partner_sync:
            base_url = customer.partner_url_data
            db_name = customer.partner_database_name
            username = customer.partner_username_key
            password = customer.partner_password_key
            if not base_url or not db_name or not username or not password:
                return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please Configure Server Settings for customer {customer.name}'}
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        partner_data = {
            'name': customer.name,
            'email': customer.email,
            'phone': customer.phone,
            'active': customer.active,
            'is_company': customer.is_company,
            'city': customer.city,
            'street': customer.street,
            'company_id': record.sync_company_id.company_id
        }
        # Update User's company_id to current Company
        models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {
            'company_id': record.sync_company_id.company_id
        }])
        item_line = []
        for line in invoice.invoice_line_ids:
            product = line.product_id.product_tmpl_id
            product_info = {
                'name': product.name,
                'active': product.active,
                'sale_ok': product.sale_ok,
                'standard_price': product.standard_price,
                'default_code': product.default_code,
                'qty_available': product.qty_available,
                'list_price': product.list_price,
                'type': product.detailed_type,
            }
            item_line.append({
                'product_id': product_info,
                'name': line.name,
                'quantity': line.quantity,
                'price_unit': line.price_unit
            })

        try:
            getJournal = models.execute_kw(db_name, uid, password,
                'account.journal', 'search_read', [[['code', '=', invoice.journal_id.code]]], {'fields': ['id', 'name', 'default_account_id'], 'limit': 1})
            if not getJournal:
                return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Cannot find a Journal for this Journal : {invoice.journal_id.name}'}
            
            syncPartner = models.execute_kw(db_name, uid, password,
                'res.partner', 'search_read', [[['name', '=', partner_data['name']], ['email', '=', partner_data['email']], ['company_id', '=', partner_data['company_id']]]], {'fields': ['id', 'name'], 'limit': 1})
            if not syncPartner:
                syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
                syncPartner = models.execute_kw(db_name, uid, password,
                    'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})
                
            invoice_lines = []
            for item in item_line:
                product = item['product_id']
                syncProduct = False
                if product['default_code']:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['default_code', '=', product['default_code']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['name', '=', product['name']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password, 'product.template', 'create', [product])
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['id', '=', syncProduct]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})

                item.update({
                    'product_id' : syncProduct[0]['product_variant_id'][0],
                    'partner_id': syncPartner[0]['id'],
                })
                invoice_lines.append((0, 0, item))
            
            syncInvoice = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
                'invoice_date': invoice.invoice_date and invoice.invoice_date.strftime('%Y-%m-%d') or False,
                'invoice_date_due': invoice.invoice_date_due and invoice.invoice_date_due.strftime('%Y-%m-%d') or False,
                'company_id' : record.sync_company_id.company_id,
                'move_type': 'out_invoice',
                'journal_id': getJournal[0]['id'],
                'partner_id': syncPartner[0]['id'],
                'invoice_line_ids': invoice_lines,
            }])
            models.execute_kw(db_name, uid, password, 'account.move', 'action_post', [syncInvoice], {})
            invoice.write({
                'is_sync_invoice' : True
            })
            today = datetime.now() + relativedelta(hours=7)
            today = today.strftime("%d-%m-%Y %H:%M:%S")
            body = f"This journal has been synchronized to {record.sync_company_id.company_name} : {base_url} on {today}"
            invoice.message_post(body=body)
            return {'status': 200, 'message': f"<br/><strong>{invoice.name}</strong>"}
        except Exception as msg:
            return {'status': 500, 'message': f"<br/><strong>{invoice.name}</strong> : {msg}"}
    
    def action_sync_invoice_v16(self, record):
        context = dict(self._context or {})
        invoice = record.invoice_id
        customer = invoice.partner_id
        company = self.env.user.company_id

        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        if not base_url or not db_name or not username or not password:
            return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please configure your company Server URL!'}
        
        if customer.is_partner_sync:
            base_url = customer.partner_url_data
            db_name = customer.partner_database_name
            username = customer.partner_username_key
            password = customer.partner_password_key
            if not base_url or not db_name or not username or not password:
                return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please Configure Server Settings for customer {customer.name}'}
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        partner_data = {
            'name': customer.name,
            'email': customer.email,
            'phone': customer.phone,
            'active': customer.active,
            'is_company': customer.is_company,
            'city': customer.city,
            'street': customer.street,
            'company_id': record.sync_company_id.company_id
        }
        # Update User's company_id to current Company
        models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {
            'company_id': record.sync_company_id.company_id
        }])
        item_line = []
        for line in invoice.invoice_line_ids:
            product = line.product_id.product_tmpl_id
            product_info = {
                'name': product.name,
                'active': product.active,
                'sale_ok': product.sale_ok,
                'standard_price': product.standard_price,
                'default_code': product.default_code,
                'qty_available': product.qty_available,
                'list_price': product.list_price,
                'type': product.detailed_type,
            }
            item_line.append({
                'product_id': product_info,
                'name': line.name,
                'quantity': line.quantity,
                'price_unit': line.price_unit
            })

        try:
            syncPartner = models.execute_kw(db_name, uid, password,
                'res.partner', 'search_read', [[['name', '=', partner_data['name']], ['email', '=', partner_data['email']], ['company_id', '=', partner_data['company_id']]]], {'fields': ['id', 'name'], 'limit': 1})
            if not syncPartner:
                syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
                syncPartner = models.execute_kw(db_name, uid, password,
                    'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})
                
            invoice_lines = []
            for item in item_line:
                product = item['product_id']
                syncProduct = False
                if product['default_code']:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['default_code', '=', product['default_code']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['name', '=', product['name']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password, 'product.template', 'create', [product])
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['id', '=', syncProduct]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})

                item.update({
                    'product_id' : syncProduct[0]['product_variant_id'][0],
                    'partner_id': syncPartner[0]['id'],
                })
                invoice_lines.append((0, 0, item))

            syncInvoice = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
                'invoice_date': invoice.invoice_date and invoice.invoice_date.strftime('%Y-%m-%d') or False,
                'invoice_date_due': invoice.invoice_date_due and invoice.invoice_date_due.strftime('%Y-%m-%d') or False,
                'company_id' : record.sync_company_id.company_id,
                'move_type': 'out_invoice',
                'partner_id': syncPartner[0]['id'],
                'invoice_line_ids': invoice_lines,
            }])
            # trigger Action Post for created invoice
            models.execute_kw(db_name, uid, password, 'account.move', 'action_post', [syncInvoice], {})
            invoice.write({
                'is_sync_invoice' : True
            })
            today = datetime.now() + relativedelta(hours=7)
            today = today.strftime("%d-%m-%Y %H:%M:%S")
            body = f"This journal has been synchronized to {record.sync_company_id.company_name} : {base_url} on {today}"
            invoice.message_post(body=body)
            return {'status': 200, 'message': f"<br/><strong>{invoice.name}</strong>"}
        except Exception as msg:
            return {'status': 500, 'message': f"<br/><strong>{invoice.name}</strong> : {msg}"}

    def action_sync_invoice_v11(self, record):
        context = dict(self._context or {})
        invoice = record.invoice_id
        customer = invoice.partner_id
        company = self.env.user.company_id
        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        if not base_url or not db_name or not username or not password:
            return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please configure your company Server URL!'}

        if customer.is_partner_sync:
            base_url = customer.partner_url_data
            db_name = customer.partner_database_name
            username = customer.partner_username_key
            password = customer.partner_password_key
            if not base_url or not db_name or not username or not password:
                return {'status': 500, 'message': f'<br/><strong>{invoice.name}</strong> : Please Configure Server Settings for customer: {customer.name}'}
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        partner_data = {
            'name': customer.name,
            'email': customer.email,
            'phone': customer.phone,
            'active': customer.active,
            'is_company': customer.is_company,
            'city': customer.city,
            'street': customer.street,
            'company_id': record.sync_company_id.company_id
        }

        # Update User's company_id to current Company
        models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {
            'company_id': record.sync_company_id.company_id
        }])
        invoice_line = []
        for line in invoice.invoice_line_ids:
            product = line.product_id.product_tmpl_id
            product_info = {
                'name': product.name,
                'active': product.active,
                'sale_ok': product.sale_ok,
                'standard_price': product.standard_price,
                'default_code': product.default_code,
                'qty_available': product.qty_available,
                'list_price': product.list_price,
                'type': product.detailed_type,
            }
            invoice_line.append({
                'product_id': product_info,
                'name': line.name,
                'quantity': line.quantity,
                'price_unit': line.price_unit
            })

        try:
            syncPartner = models.execute_kw(db_name, uid, password,
                'res.partner', 'search_read', [[['name', '=', partner_data['name']], ['email', '=', partner_data['email']], ['company_id', '=', partner_data['company_id']]]], {'fields': ['id', 'name'], 'limit': 1})
            if not syncPartner:
                syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
                syncPartner = models.execute_kw(db_name, uid, password,
                    'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})
            
            for item in invoice_line:
                product = item['product_id']
                syncProduct = False
                if product['default_code']:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['default_code', '=', product['default_code']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['name', '=', product['name']]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})
                if not syncProduct:
                    syncProduct = models.execute_kw(db_name, uid, password, 'product.template', 'create', [product])
                    syncProduct = models.execute_kw(db_name, uid, password,
                        'product.template', 'search_read', [[['id', '=', syncProduct]]], {'fields': ['id', 'name', 'product_variant_id'], 'limit': 1})

                item.update({
                    'product_id' : syncProduct[0]['product_variant_id'][0],
                    'partner_id': syncPartner[0]['id'],
                })
            
            syncInvoice = models.execute_kw(db_name, uid, password, 'account.invoice', 'create', [{
                'date_invoice': invoice.invoice_date and invoice.invoice_date.strftime('%Y-%m-%d') or False,
                'date_due': invoice.invoice_date_due and invoice.invoice_date_due.strftime('%Y-%m-%d') or False,
                'company_id' : record.sync_company_id.company_id,
                'partner_id': syncPartner[0]['id'],
            }])
            syncInvoice = models.execute_kw(db_name, uid, password,
                    'account.invoice', 'search_read', [[['id', '=', syncInvoice]]], {'fields': ['id','journal_id'], 'limit': 1})
            syncJournal = models.execute_kw(db_name, uid, password,
                'account.journal', 'search_read', [[['id', '=', syncInvoice[0]['journal_id'][0]]]], {'fields': ['id','default_credit_account_id'], 'limit': 1})
            for line in invoice_line:
                line.update({
                    'invoice_id': syncInvoice[0]['id'],
                    'account_id': syncJournal[0]['default_credit_account_id'][0]
                })
                models.execute_kw(db_name, uid, password, 'account.invoice.line', 'create', [line])

            models.execute_kw(db_name, uid, password, 'account.invoice', 'action_invoice_open', [syncInvoice[0]['id']], {})
            invoice.write({
                'is_sync_invoice' : True
            })
            today = datetime.now() + relativedelta(hours=7)
            today = today.strftime("%d-%m-%Y %H:%M:%S")
            body = f"This invoice has been synchronized to {record.sync_company_id.company_name} : {base_url} on {today}"
            invoice.message_post(body=body)
            return {'status': 200, 'message': f"<br/><strong>{invoice.name}</strong>"}
        except Exception as msg:
            return {'status': 500, 'message': f"<br/><strong>{invoice.name}</strong> : {msg}"}


class SgeedeSyncInvoiceLine(models.TransientModel):
    _name = 'sgeede.sync.invoice.line'

    invoice_id = fields.Many2one('account.move', string='Invoice')
    is_sgeede_sync = fields.Boolean('SGEEDE Sync')
    currency_id = fields.Many2one('res.currency', string='Currency', related='invoice_id.currency_id')
    sync_company_id = fields.Many2one('sgeede.sync.company', string='Company', domain="[('sync_invoice_id', '=', sync_invoice_id), ('invoice_id', '=', invoice_id)]")
    sync_invoice_id = fields.Many2one('sgeede.sync.invoice', string='Sync Invoice')

class SgeedeSyncCompany(models.TransientModel):
    _name = 'sgeede.sync.company'
    _rec_name = 'company_name'

    company_name = fields.Char('Company Name')
    company_id = fields.Integer('Company ID')
    currency_name = fields.Char('Company Currency')
    invoice_id = fields.Many2one('account.move', string='Invoice')
    sync_invoice_id = fields.Many2one('sgeede.sync.invoice', string='Sync Invoice')
    sync_journal_entry_id = fields.Many2one('sgeede.sync.journal.entry', string='Sync Invoice')

