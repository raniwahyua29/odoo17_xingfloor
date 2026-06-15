from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError
import requests
import xmlrpc.client
import ssl

class AccountMove(models.Model):
    _inherit = "account.move"
    
    is_sync_invoice = fields.Boolean(string='Sync Invoice SGEEDE')
    is_sync_journal_entry = fields.Boolean(string='Sync Journal SGEEDE')
    description_line = fields.Char(string='Description', compute='_compute_description_line')

    def create(self, vals_list):
        res = super(AccountMove, self).create(vals_list)
        for record in res:
            if record.is_sync_journal_entry:
                record.sync_journal_entry()
            if record.is_sync_invoice:
                record.sync_invoice()

        return res

    def _compute_description_line(self):
        for move in self:
            move.description_line = False
            if move.invoice_line_ids:
                move.description_line = move.invoice_line_ids[0].name
    
    def action_open_sync_invoice(self):
        syncInvoiceObj = self.env['sgeede.sync.invoice']
        syncInvoiceLineObj = self.env['sgeede.sync.invoice.line']
        syncCompanyObj = self.env['sgeede.sync.company']
        company = self.env.user.company_id
        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        version = 11
        if not base_url or not db_name or not username or not password:
            raise UserError(_('Please set your company URL Data!'))
        
        syncInvoice = syncInvoiceObj.create({})
        for invoice in self:
            if invoice.partner_id.is_partner_sync:
                base_url = invoice.partner_id.partner_url_data
                db_name = invoice.partner_id.partner_database_name
                username = invoice.partner_id.partner_username_key
                password = invoice.partner_id.partner_password_key
                version = invoice.partner_id.partner_server_version
                if not base_url or not db_name or not username or not password or not version:
                    raise UserError(_(f'Please Configure URL Data! for customer: {invoice.partner_id.name}'))
            
            common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
            models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
            common.version()
            uid = common.authenticate(db_name, username, password, {})

            sync_companies = models.execute_kw(db_name, uid, password,
                'res.company', 'search_read', [[]], {'fields': ['id', 'name', 'currency_id']})

            if not sync_companies:
                raise UserError(_(f'No Company data found for: {base_url}'))
            for company in sync_companies:
                syncCompanyObj.create({
                    'company_name' : company['name'],
                    'company_id' : company['id'],
                    'currency_name': company['currency_id'][1],
                    'sync_invoice_id' : syncInvoice.id,
                    'invoice_id': invoice.id
                })
            # Set Default Company (case: > 1 company)
            syncCompany = syncCompanyObj.search([('currency_name', '=', invoice.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id), ('company_name', 'ilike', 'SG')], limit=1)
            if not syncCompany:
                syncCompany = syncCompanyObj.search([('currency_name', '=', invoice.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id), ('company_name', 'ilike', 'opera')], limit=1)
            if not syncCompany:
                syncCompany = syncCompanyObj.search([('currency_name', '=', invoice.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id)], limit=1)
            
            syncInvoiceLineObj.create({
                'invoice_id': invoice.id,
                'sync_invoice_id': syncInvoice.id,
                'is_sgeede_sync': not invoice.partner_id.is_partner_sync,
                'sync_company_id': syncCompany.id,
            })
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_invoice')
        action['res_id'] = syncInvoice.id
        action['context'] = {'default_invoice_ids': self.ids}

        return action
    
    def action_open_sync_journal_entry(self):
        company = self.env.user.company_id
        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        syncJournalEntryObj = self.env['sgeede.sync.journal.entry']
        syncJournalEntryLineObj = self.env['sgeede.sync.journal.entry.line']
        syncAccountJournalObj = self.env['sgeede.sync.account.journal']
        syncCompanyObj = self.env['sgeede.sync.company']
        if not base_url or not db_name or not username or not password:
            raise UserError(_('Please set your company URL Data!'))
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        sync_companies = models.execute_kw(db_name, uid, password,
            'res.company', 'search_read', [[]], {'fields': ['id', 'name', 'currency_id']})

        syncJournalEntry = syncJournalEntryObj.create({})
        if not sync_companies:
            raise UserError(_('No Company Data'))
        for company in sync_companies:
            syncCompanyObj.create({
                'company_name' : company['name'],
                'company_id' : company['id'],
                'currency_name': company['currency_id'][1],
                'sync_journal_entry_id' : syncJournalEntry.id
            })
        
        sync_accounts = models.execute_kw(db_name, uid, password,
            'account.journal', 'search_read', [[]], {'fields': ['id', 'name']})
        for account in sync_accounts:
            syncAccountJournalObj.create({
                'account_name' : account['name'],
                'account_id' : account['id'],
                'sync_journal_entry_id' : syncJournalEntry.id
            })
        
        for journal in self:
            getJournal = models.execute_kw(db_name, uid, password,
                'account.journal', 'search_read', [[['code', '=', journal.journal_id.code]]], {'fields': ['id', 'name'], 'limit': 1})
            syncAccountJournal = False
            if getJournal:
                syncAccountJournal = syncAccountJournalObj.search([('account_id', '=', getJournal[0]['id']), ('account_name', '=', getJournal[0]['name'])], limit=1)
            syncCompany = syncCompanyObj.search([('currency_name', '=', journal.currency_id.name), ('sync_journal_entry_id', '=', syncJournalEntry.id), ('company_name', 'ilike', 'SG')], limit=1)
            syncJournalEntryLineObj.create({
                'journal_entry_id': journal.id,
                'sync_journal_entry_id': syncJournalEntry.id,
                'sync_account_journal_id': syncAccountJournal and syncAccountJournal.id or False,
                'sync_company_id': syncCompany.id,
            })
        
        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_journal_entry')
        action['res_id'] = syncJournalEntry.id
        action['context'] = {'default_journal_ids': self.ids}

        return action
    
    def sync_journal_entry(self):
        self.ensure_one()
        company = self.env.user.company_id
        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        syncJournalEntryObj = self.env['sgeede.sync.journal.entry']
        syncJournalEntryLineObj = self.env['sgeede.sync.journal.entry.line']
        syncAccountJournalObj = self.env['sgeede.sync.account.journal']
        syncCompanyObj = self.env['sgeede.sync.company']
        if not base_url or not db_name or not username or not password:
            raise UserError(_('Please set your company URL Data!'))
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        sync_companies = models.execute_kw(db_name, uid, password,
            'res.company', 'search_read', [[]], {'fields': ['id', 'name', 'currency_id']})

        syncJournalEntry = syncJournalEntryObj.create({})
        if not sync_companies:
            raise UserError(_('No Company Data'))
        for company in sync_companies:
            syncCompanyObj.create({
                'company_name' : company['name'],
                'company_id' : company['id'],
                'currency_name': company['currency_id'][1],
                'sync_journal_entry_id' : syncJournalEntry.id
            })
        
        sync_accounts = models.execute_kw(db_name, uid, password,
            'account.journal', 'search_read', [[]], {'fields': ['id', 'name']})
        for account in sync_accounts:
            syncAccountJournalObj.create({
                'account_name' : account['name'],
                'account_id' : account['id'],
                'sync_journal_entry_id' : syncJournalEntry.id
            })
        
        getJournal = models.execute_kw(db_name, uid, password,
            'account.journal', 'search_read', [[['code', '=', self.journal_id.code]]], {'fields': ['id', 'name'], 'limit': 1})
        
        syncAccountJournal = syncAccountJournalObj.search([('account_id', '=', getJournal[0]['id']), ('account_name', '=', getJournal[0]['name'])], limit=1)
        syncCompany = syncCompanyObj.search([('currency_name', '=', self.currency_id.name), ('sync_journal_entry_id', '=', syncJournalEntry.id), ('company_name', 'ilike', 'SG')], limit=1)
        syncJournalEntryLineObj.create({
            'journal_entry_id': self.id,
            'sync_journal_entry_id': syncJournalEntry.id,
            'sync_account_journal_id': syncAccountJournal.id,
            'sync_company_id': syncCompany.id,
        })

        for record in syncJournalEntry.journal_entry_ids:
            res = syncJournalEntry.action_sync_journal_v11(record)
            if res['status'] == 500:
                raise UserError(_(res['message']))
            
        return True

    def sync_invoice(self):
        syncInvoiceObj = self.env['sgeede.sync.invoice']
        syncInvoiceLineObj = self.env['sgeede.sync.invoice.line']
        syncCompanyObj = self.env['sgeede.sync.company']
        syncAccountJournalObj = self.env['sgeede.sync.account.journal']
        company = self.env.user.company_id
        base_url = company.url_data
        db_name = company.database_name
        username = company.username_key
        password = company.password_key
        version = 11
        if not base_url or not db_name or not username or not password:
            raise UserError(_('Please set your company URL Data!'))
        
        if self.partner_id.is_partner_sync:
            base_url = self.partner_id.partner_url_data
            db_name = self.partner_id.partner_database_name
            username = self.partner_id.partner_username_key
            password = self.partner_id.partner_password_key
            version = self.partner_id.partner_server_version
            if not base_url or not db_name or not username or not password or not version:
                raise UserError(_(f'Please Configure URL Data! for customer: {self.partner_id.name}'))
        
        common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), verbose=False, use_datetime=True,context=ssl._create_unverified_context())
        common.version()
        uid = common.authenticate(db_name, username, password, {})

        sync_companies = models.execute_kw(db_name, uid, password,
            'res.company', 'search_read', [[]], {'fields': ['id', 'name', 'currency_id']})

        syncInvoice = syncInvoiceObj.create({})
        if not sync_companies:
            raise UserError(_(f'No Company data found for: {base_url}'))
        for company in sync_companies:
            syncCompanyObj.create({
                'company_name' : company['name'],
                'company_id' : company['id'],
                'currency_name': company['currency_id'][1],
                'sync_invoice_id' : syncInvoice.id,
                'invoice_id': self.id
            })
        # Set Default Company (case: > 1 company)
        syncCompany = syncCompanyObj.search([('currency_name', '=', self.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id), ('company_name', 'ilike', 'SG')], limit=1)
        if not syncCompany:
            syncCompany = syncCompanyObj.search([('currency_name', '=', self.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id), ('company_name', 'ilike', 'opera')], limit=1)
        if not syncCompany:
            syncCompany = syncCompanyObj.search([('currency_name', '=', self.currency_id.name), ('sync_invoice_id', '=', syncInvoice.id)], limit=1)
        
        syncInvoiceLineObj.create({
            'invoice_id': self.id,
            'sync_invoice_id': syncInvoice.id,
            'is_sgeede_sync': not self.partner_id.is_partner_sync,
            'sync_company_id': syncCompany.id,
        })

        for record in syncInvoice.invoice_ids:
            if record.invoice_id.partner_id.partner_server_version in [15]:
                res = syncInvoice.action_sync_invoice_v15(record)
            else:
                res = syncInvoice.action_sync_invoice_v11(record)
            if res['status'] == 500:
                raise UserError(_(res['message']))
            
        return True