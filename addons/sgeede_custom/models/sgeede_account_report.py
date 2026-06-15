from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta
import requests
import urllib.request
import random
import json
import xmlrpc.client
import ssl

class SgeedeAccountReport(models.Model):
    _name = "sgeede.account.report"
    _order = "sgeede_server_id"

    sgeede_server_id = fields.Many2one('sgeede.server', string='Server')
    date_start = fields.Date(string='Start Date')
    date_end = fields.Date(string='End Date')
    total_revenue = fields.Float(string='Total Revenue')
    total_cogs = fields.Float(string='Total COGS')
    total_expense = fields.Float(string='Total Expense')
    total_nett_profit = fields.Float(string='Total Nett Profit')
    total_asset = fields.Float(string='Total Asset')
    total_liability = fields.Float(string='Total Liability')
    total_equity = fields.Float(string='Total Equity')

    def action_sync_profit_and_loss(self):
        def json_rpc(url, method, params):
            data = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
                "id": random.randint(0, 1000000000),
            }
            headers = {
                'Content-Type':'application/json',
                'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.11 (KHTML, like Gecko) Chrome/23.0.1271.64 Safari/537.11'
            }
            req = urllib.request.Request(url=url, data=json.dumps(data).encode(), headers=headers)
            context = ssl._create_unverified_context()
            reply = json.loads(urllib.request.urlopen(req, context=context).read().decode('UTF-8'))
            if reply.get("error"):
                raise Exception(reply["error"])
            return reply["result"]
        
        def call_kw(url, service, method, *args):
            return json_rpc(url, "call", {"service": service, "method": method, "args": args})
        
        for account in self:
            server = account.sgeede_server_id
            name = server.name
            base_url = server.base_url
            db_name = server.database_name
            username = server.username_key
            password = server.password_key
            if not base_url or not db_name or not username or not password:
                continue

            try:
                """
                NOTE:
                    1) V15 menggunakan function custom, dikarenakan kebanyakan function report merupakan private function
                        1.1) get_options_custom, untuk tarik data options dari private method _get_options()
                        1.2) get_table_custom, untuk tarik data table dari private method _get_table()

                    2) Cara pemanggilan External API Odoo
                        2.1) XMLRPC, default odoo. cek dokumentasi untuk info lebih lanjut
                        2.2) JSONRPC, custom. karena keterbatasan xmlrpc dalam menerima return JSON dan tipe data None, jadi perlu membuat func custom menggunakan jsonrpc
                """
                
                # Custom Model, default for v16/v17
                reportModel = 'account.report'
                reportLineModel = 'account.report.line'
                if server.version in [15]:
                    reportModel = 'account.financial.html.report'
                    reportLineModel = 'account.financial.html.report.line'

                common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), allow_none=True, verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), allow_none=True, verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                common.version()
                uid = common.authenticate(db_name, username, password, {})

                # Get 'Profit And Loss' Report id
                [syncReport] = models.execute_kw(db_name, uid, password,
                    reportModel, 'search_read', [[['name', '=', 'Profit and Loss']]], {'fields': ['name', 'line_ids']})
                
                if syncReport:
                    # Get Report Line ids
                    syncReportLine = models.execute_kw(db_name, uid, password,
                        reportLineModel, 'search_read', [[['code', 'in', ['OPINC', 'COS', 'LEX', 'NEP']]]], {'fields': ['name', 'code']})
                    
                    # Custom Func Here, default for V16
                    getOptionFunc = '_get_options'
                    getDataFunc = 'get_report_informations'
                    if server.version in [17]:
                        getOptionFunc = 'get_options'
                        getDataFunc = 'get_report_information'

                    url = '{}/jsonrpc'.format(base_url)
                    options = {
                        'date': {
                            'period_type': 'month',
                            'mode': 'range',
                            'date_from': account.date_start.strftime("%Y-%m-%d"),
                            'date_to': account.date_end.strftime("%Y-%m-%d"),
                            'filter': 'custom'
                        },
                        'comparison': {'filter': 'no_comparison'},
                        'unfolded': False
                    }
                    if server.version in [17]:
                        syncOptions = call_kw(url, "object", "execute", db_name, uid, password, 'account.report', getOptionFunc, [syncReport['id']], options)
                        options = syncOptions
                    
                    if server.version == 15:
                        syncOptions = models.execute_kw(db_name, uid, password,
                            reportModel, 'get_options_custom', [syncReport['id'], options], {'context' : {'model': reportModel, 'id': syncReport['id']}})
                        options = syncOptions
                        if server.sync_company_id and options.get('multi_company', False):
                            temp_company = options['multi_company']
                            temp_company = list(filter(lambda x : x['id'] == server.sync_company_id, temp_company))
                            options['multi_company'] = temp_company
                    
                        [headers, columns] = call_kw(url, "object", "execute", db_name, uid, password, reportModel, 'get_table_custom', [syncReport['id']], options)
                        for line in syncReportLine:
                            column = next(filter(lambda x: x.get('model_ref', [False, False])[1] == line['id'], columns), None)
                            if line['code'] == 'OPINC':
                                account.total_revenue = column.get('columns', [{}])[0].get('no_format', 0)
                            elif line['code'] == 'COS':
                                account.total_cogs = column.get('columns', [{}])[0].get('no_format', 0)
                            elif line['code'] == 'LEX':
                                account.total_expense = column.get('columns', [{}])[0].get('no_format', 0)
                            elif line['code'] == 'NEP':
                                account.total_nett_profit = column.get('columns', [{}])[0].get('no_format', 0)
                    else:
                        syncData = call_kw(url, "object", "execute", db_name, uid, password, reportModel, getDataFunc, syncReport['id'], options)
                        column_groups = (syncData or {}).get('column_groups_totals', {})
                        column_groups = list(column_groups.values())[0]
                        for line in syncReportLine:
                            column_val = column_groups.get(str(line['id']), {})
                            if line['code'] == 'OPINC':
                                account.total_revenue = column_val.get('value', 0)
                            elif line['code'] == 'COS':
                                account.total_cogs = column_val.get('value', 0)
                            elif line['code'] == 'LEX':
                                account.total_expense = column_val.get('value', 0)
                            elif line['code'] == 'NEP':
                                account.total_nett_profit = column_val.get('value', 0)

            except Exception as e:
                raise ValidationError(_(f"{name} : {e}"))
    
    def action_sync_balance_sheet(self):
        def json_rpc(url, method, params):
            data = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
                "id": random.randint(0, 1000000000),
            }
            headers = {
                'Content-Type':'application/json',
                'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.11 (KHTML, like Gecko) Chrome/23.0.1271.64 Safari/537.11'
            }
            req = urllib.request.Request(url=url, data=json.dumps(data).encode(), headers=headers)
            context = ssl._create_unverified_context()
            reply = json.loads(urllib.request.urlopen(req, context=context).read().decode('UTF-8'))
            if reply.get("error"):
                raise Exception(reply["error"])
            return reply["result"]
        
        def call_kw(url, service, method, *args):
            return json_rpc(url, "call", {"service": service, "method": method, "args": args})
        
        for account in self:
            server = account.sgeede_server_id
            name = server.name
            base_url = server.base_url
            db_name = server.database_name
            username = server.username_key
            password = server.password_key
            if not base_url or not db_name or not username or not password:
                continue

            try:
                """
                NOTE:
                    1) V15 menggunakan function custom, dikarenakan kebanyakan function report merupakan private function
                        1.1) get_options_custom, untuk tarik data options dari private method _get_options()
                        1.2) get_table_custom, untuk tarik data table dari private method _get_table()

                    2) Cara pemanggilan External API Odoo
                        2.1) XMLRPC, default odoo. cek dokumentasi untuk info lebih lanjut
                        2.2) JSONRPC, custom. karena keterbatasan xmlrpc dalam menerima return JSON dan tipe data None, jadi perlu membuat func custom menggunakan jsonrpc
                """
                
                # Custom Model, default for v16/v17
                reportModel = 'account.report'
                reportLineModel = 'account.report.line'
                if server.version in [15]:
                    reportModel = 'account.financial.html.report'
                    reportLineModel = 'account.financial.html.report.line'

                common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(base_url), allow_none=True, verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(base_url), allow_none=True, verbose=False, use_datetime=True,context=ssl._create_unverified_context())
                common.version()
                uid = common.authenticate(db_name, username, password, {})

                # Get 'Balance Sheet' Report id
                [syncReport] = models.execute_kw(db_name, uid, password,
                    reportModel, 'search_read', [[['name', '=', 'Balance Sheet']]], {'fields': ['name', 'line_ids']})

                if syncReport:
                    # Get Report Line ids
                    syncReportLine = models.execute_kw(db_name, uid, password,
                        reportLineModel, 'search_read', [[['code', 'in', ['TA', 'L', 'EQ']]]], {'fields': ['name', 'code']})
                    
                    # Custom Func Here, default for V16
                    getOptionFunc = '_get_options'
                    getDataFunc = 'get_report_informations'
                    if server.version in [17]:
                        getOptionFunc = 'get_options'
                        getDataFunc = 'get_report_information'

                    url = '{}/jsonrpc'.format(base_url)
                    options = {
                        'date': {
                            'period_type': 'month',
                            'mode': 'range',
                            'date_from': account.date_start.strftime("%Y-%m-%d"),
                            'date_to': account.date_end.strftime("%Y-%m-%d"),
                            'filter': 'custom'
                        },
                        'comparison': {'filter': 'no_comparison'},
                        'unfolded': False
                    }
                    if server.version in [17]:
                        syncOptions = call_kw(url, "object", "execute", db_name, uid, password, 'account.report', getOptionFunc, [syncReport['id']], options)
                        options = syncOptions
                    
                    if server.version == 15:
                        syncOptions = models.execute_kw(db_name, uid, password,
                            reportModel, 'get_options_custom', [syncReport['id'], options], {'context' : {'model': reportModel, 'id': syncReport['id']}})
                        options = syncOptions
                        if server.sync_company_id and options.get('multi_company', False):
                            temp_company = options['multi_company']
                            temp_company = list(filter(lambda x : x['id'] == server.sync_company_id, temp_company))
                            options['multi_company'] = temp_company
                        
                        [headers, columns] = models.execute_kw(db_name, uid, password,
                            reportModel, 'get_table_custom', [syncReport['id'], options], {'context' : {'model': reportModel, 'id': syncReport['id']}})
                        for line in syncReportLine:
                            column_val = next(filter(lambda x: x.get('model_ref', [False, False])[1] == line['id'], columns), None)
                            if line['code'] == 'TA':
                                account.total_asset = column_val.get('columns', [{}])[0].get('no_format', 0)
                            elif line['code'] == 'L':
                                account.total_liability = column_val.get('columns', [{}])[0].get('no_format', 0)
                            elif line['code'] == 'EQ':
                                account.total_equity = column_val.get('columns', [{}])[0].get('no_format', 0)
                    else:
                        syncData = call_kw(url, "object", "execute", db_name, uid, password, reportModel, getDataFunc, syncReport['id'], options)
                        column_groups = (syncData or {}).get('column_groups_totals', {})
                        column_groups = list(column_groups.values())[0]
                        for line in syncReportLine:
                            column_val = column_groups.get(str(line['id']), {})
                            if line['code'] == 'TA':
                                account.total_asset = column_val.get('value', 0)
                            elif line['code'] == 'L':
                                account.total_liability = column_val.get('value', 0)
                            elif line['code'] == 'EQ':
                                account.total_equity = column_val.get('value', 0)

            except Exception as e:
                raise ValidationError(_(f"{name} : {e}"))
            
    @api.constrains('date_start', 'date_end', 'sgeede_server_id')
    def check_dates(self):
        if self.filtered(lambda leave: leave.date_start > leave.date_end):
            raise ValidationError(_('The start date must be earlier than the end date.'))
        all_account_report = self.env['sgeede.account.report'].search([('date_start', '<=', max(self.mapped('date_end'))),('date_end', '>=', min(self.mapped('date_start')))])
        for record in self:
            existing_date = all_account_report.filtered(lambda x:record.id != x.id and record.sgeede_server_id.id == x.sgeede_server_id.id and record['date_start'] <= x['date_end'] and record['date_end'] >= x['date_start'])
            if existing_date:
                raise ValidationError(_('Dates cannot overlap each other'))
            
    def cron_update_data_profit_and_loss(self):
        serverApiLog = self.env['sgeede.server.api.log'].sudo()
        company = self.env.user.company_id
        server_ids = company.sgeede_server_ids.filtered(lambda x: x.apply_profit_and_loss)
        datas = self.search([])
        today = date.today()
        this_month_start = date(today.year, today.month, 1)
        this_month_end = this_month_start + relativedelta(months=1) - relativedelta(days=1)
        last_month_start = this_month_start - relativedelta(months=1)
        last_month_end = this_month_start - relativedelta(days=1)
        log_lines = []
        for server in server_ids:
            try:
                # check existing data on this month
                data = datas.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start <= this_month_end and x.date_end >= this_month_start)
                if not data:
                    data = self.create({
                        'sgeede_server_id' : server.id,
                        'date_start': this_month_start,
                        'date_end': this_month_end
                    })
                data.action_sync_profit_and_loss()

                # check existing data on last month
                last_month_data = datas.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start <= last_month_end and x.date_end >= last_month_start)
                if last_month_data:
                    last_month_data.action_sync_profit_and_loss()

                log_lines.append((0, 0, {
                    'server_id' : server.id,
                    'state': 'success',
                    'response_message' : 'Success'
                }))
            except Exception as e:
                log_lines.append((0, 0, {
                    'server_id' : server.id,
                    'state': 'failed',
                    'response_message' : e
                }))
                continue
        serverApiLog.create({
            'name': 'Sync Profit & Loss',
            'date_update': datetime.today(),
            'log_line_ids': log_lines
        })
    
    def cron_update_data_balance_sheet(self):
        serverApiLog = self.env['sgeede.server.api.log'].sudo()
        company = self.env.user.company_id
        server_ids = company.sgeede_server_ids.filtered(lambda x: x.apply_balance_sheet)
        datas = self.search([])
        today = date.today()
        this_month_start = date(today.year, today.month, 1)
        this_month_end = this_month_start + relativedelta(months=1) - relativedelta(days=1)
        last_month_start = this_month_start - relativedelta(months=1)
        last_month_end = this_month_start - relativedelta(days=1)
        log_lines = []
        for server in server_ids:
            try:
                # check existing data on this month
                data = datas.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start <= this_month_end and x.date_end >= this_month_start)
                if not data:
                    data = self.create({
                        'sgeede_server_id' : server.id,
                        'date_start': this_month_start,
                        'date_end': this_month_end
                    })
                data.action_sync_balance_sheet()

                # check existing data on last month
                last_month_data = datas.filtered(lambda x: x.sgeede_server_id.id == server.id and x.date_start <= last_month_end and x.date_end >= last_month_start)
                if last_month_data:
                    last_month_data.action_sync_balance_sheet()

                log_lines.append((0, 0, {
                    'server_id' : server.id,
                    'state': 'success',
                    'response_message' : 'Success'
                }))
            except Exception as e:
                log_lines.append((0, 0, {
                    'server_id' : server.id,
                    'state': 'failed',
                    'response_message' : e
                }))
                continue
        serverApiLog.create({
            'name': 'Sync Balance Sheet',
            'date_update': datetime.today(),
            'log_line_ids': log_lines
        })

    def action_manual_sync_profit_and_loss(self):
        self.cron_update_data_profit_and_loss()
        syncReportObj = self.env['sgeede.sync.account.report']
        syncReport = syncReportObj.create({})

        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_account_report')
        action['res_id'] = syncReport.id
        return action
    
    def action_manual_sync_balance_sheet(self):
        self.cron_update_data_balance_sheet()
        syncReportObj = self.env['sgeede.sync.balance.sheet.report']
        syncReport = syncReportObj.create({})

        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_sync_balance_sheet_report')
        action['res_id'] = syncReport.id
        return action

