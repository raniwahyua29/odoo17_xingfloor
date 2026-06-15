# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import requests
import xmlrpc.client
import ssl

class SgeedeSyncJournalEntry(models.TransientModel):
    _name = 'sgeede.sync.journal.entry'
    
    results = fields.Html('Results')
    journal_entry_ids = fields.One2many('sgeede.sync.journal.entry.line', 'sync_journal_entry_id', string='Journal Entries')
    
    def action_sync(self):
        failed_info = ""
        success_info = ""
        if any(not rec.sync_company_id for rec in self.journal_entry_ids):
            raise UserError(_('Company cannot be empty!'))
        
        if any(not rec.sync_account_journal_id for rec in self.journal_entry_ids):
            raise UserError(_('Journal cannot be empty!'))

        for rec in self.journal_entry_ids:
            res = self.action_sync_journal_v11(rec)

            if res['status'] == 200:
                success_info += res['message']
            elif res['status'] == 500:
                failed_info += res['message']

        self.results = f'SUCCESS OPERATION{success_info}<br/><br/>FAILED OPERATION{failed_info}'
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_journal_entry')
        action['res_id'] = self.id
        action['context'] = {'default_invoice_ids': self.ids}

        return action
    
    def action_sync_journal_v11(self, record):
        context = dict(self._context or {})
        journalEntry = record.journal_entry_id
        customer = journalEntry.partner_id
        company = self.env.user.company_id

        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        if not base_url or not db_name or not username or not password:
            return {'status': 500, 'message': f'<br/><strong>{journalEntry.name}</strong> : Please configure your company Server URL!'}
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url),verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        if not customer:
            journals = journalEntry.line_ids.filtered(lambda x: x.partner_id != False)
            customer = journals[0].partner_id if journals else False

        partner_data = False
        if customer:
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

        item_line = []
        for line in journalEntry.line_ids:
            syncAccount = models.execute_kw(db_name, uid, password,
                'account.account', 'search_read', [[['code', '=', line.account_id.code]]], {'fields': ['name'], 'limit': 1})
            if not syncAccount:
                return {'status': 500, 'message': f"<br/><strong>{journalEntry.name}</strong> : Cannot find a Account for this Account's Code {line.account_id.name}({line.account_id.code})  in books.sgeede.com, You should configure it. Please go to Account Configuration."}
            
            item_line.append({
                'account_id': syncAccount[0]['id'],
                'name': line.name,
                'debit': line.debit,
                'credit': line.credit,
            })

        # Update User's company_id to current Company
        models.execute_kw(db_name, uid, password, 'res.users', 'write', [[uid], {
            'company_id': record.sync_company_id.company_id
        }])
        try:
            if partner_data:
                syncPartner = models.execute_kw(db_name, uid, password,
                    'res.partner', 'search_read', [[['name', '=', partner_data['name']], ['email', '=', partner_data['email']], ['company_id', '=', partner_data['company_id']]]], {'fields': ['id', 'name'], 'limit': 1})
                if not syncPartner:
                    syncPartner = models.execute_kw(db_name, uid, password, 'res.partner', 'create', [partner_data])
                    syncPartner = models.execute_kw(db_name, uid, password,
                        'res.partner', 'search_read', [[['id', '=', syncPartner]]], {'fields': ['name'], 'limit': 1})
            else:
                syncPartner = False

            line_ids = []
            for item in item_line:
                item.update(partner_id=syncPartner[0]['id'] if syncPartner else False)
                line_ids.append((0, 0, item))
            
            syncJournal = models.execute_kw(db_name, uid, password, 'account.move', 'create', [{
                'date': journalEntry.date.strftime('%Y-%m-%d'),
                'journal_id': record.sync_account_journal_id.account_id,
                'ref' : journalEntry.ref,
                'partner_id': syncPartner[0]['id'] if syncPartner else False,
                'line_ids': line_ids
            }])
            models.execute_kw(db_name, uid, password, 'account.move', 'post', [syncJournal], {})

            journalEntry.write({
                'is_sync_journal_entry' : True
            })
            today = datetime.now() + relativedelta(hours=7)
            today = today.strftime("%d-%m-%Y %H:%M:%S")
            body = f"This journal has been synchronized to {record.sync_company_id.company_name} : {base_url} on {today}"
            journalEntry.message_post(body=body)
            return {'status': 200, 'message': f"<br/><strong>{journalEntry.name}</strong>"}
        except Exception as msg:
            return {'status': 500, 'message': f"<br/><strong>{journalEntry.name}</strong> : {msg}"}
                

class SgeedeSyncJournalEntryLine(models.TransientModel):
    _name = 'sgeede.sync.journal.entry.line'

    journal_entry_id = fields.Many2one('account.move', string='Journal Entry')
    currency_id = fields.Many2one('res.currency', string='Currency', related='journal_entry_id.currency_id')
    sync_company_id = fields.Many2one('sgeede.sync.company', string='Company', domain="[('sync_journal_entry_id', '=', sync_journal_entry_id)]")
    sync_account_journal_id = fields.Many2one('sgeede.sync.account.journal', string='Journal', domain="[('sync_journal_entry_id', '=', sync_journal_entry_id)]")
    sync_journal_entry_id = fields.Many2one('sgeede.sync.journal.entry', string='Sync Journal Entry')

class SgeedeSyncAccountJournal(models.TransientModel):
    _name = 'sgeede.sync.account.journal'
    _rec_name = 'account_name'

    account_name = fields.Char('Account Name')
    account_id = fields.Integer('Account ID')
    sync_journal_entry_id = fields.Many2one('sgeede.sync.journal.entry', string='Sync Journal Entry')