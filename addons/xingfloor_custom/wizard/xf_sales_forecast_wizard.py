import io
import base64
import calendar
from datetime import datetime
from xlsxwriter.utility import xl_col_to_name
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import pytz
from xlsxwriter.utility import xl_col_to_name

class XfSalesForecastWizard(models.TransientModel):
    _name = 'xf.sales.forecast.wizard'
    _description = 'Sales Forecast Wizard'

    month = fields.Selection([
        ('01', 'January'), ('02', 'February'), ('03', 'March'),
        ('04', 'April'), ('05', 'May'), ('06', 'June'),
        ('07', 'July'), ('08', 'August'), ('09', 'September'),
        ('10', 'October'), ('11', 'November'), ('12', 'December')
    ], string='Month', required=True, default=lambda self: datetime.now().strftime('%m'))

    year = fields.Selection([(str(y), str(y)) for y in range(2020, 2031)], 
                           string='Year', required=True, 
                           default=lambda self: datetime.now().strftime('%Y'))

    excel_file = fields.Binary(string='Download Report', readonly=True)
    file_name = fields.Char(string='File Name', readonly=True)
    order_amount_only = fields.Boolean(string="Order Amount Only")
    user_ids = fields.Many2many(
        'res.users', 
        string="Salespersons", 
        domain="[('xf_user_type_ids', 'in', [5])]"
    )

    def action_generate_excel(self):
        if not self.month or not self.year:
            raise UserError(_("Please select both Month and Year to generate the report."))

        year_int = int(self.year)
        month_int = int(self.month)
        num_days = calendar.monthrange(year_int, month_int)[1]
        month_name = datetime(year_int, month_int, 1).strftime('%b').upper()
        
        start_date_str = f"{self.year}-{self.month}-01"
        end_date_str = f"{self.year}-{self.month}-{num_days}"

        user_tz = self.env.context.get('tz') or self.env.user.tz or 'Asia/Jakarta'
        local_tz = pytz.timezone(user_tz)

        # 2. Filter User
        user_domain = [('xf_user_type_ids', 'in', [5])]
        
        if self.user_ids:
            user_domain.append(('id', 'in', self.user_ids.ids))

        indoor_users = self.env['res.users'].search(user_domain + [('xf_user_crm_type', '=', 'indoor')])
        outdoor_users = self.env['res.users'].search(user_domain + [('xf_user_crm_type', '=', 'outdoor')])
        all_users = indoor_users | outdoor_users

        indoor_user_count = len(indoor_users)
        outdoor_user_count = len(outdoor_users)

        cols_per_user = 1 if self.order_amount_only else 4
        col_labels = ["Order"] if self.order_amount_only else ["Order", "Invoiced", "Credit Note", "Balance"]
        
        indoor_end_col = (indoor_user_count + 3) * cols_per_user 
        outdoor_start_col = indoor_end_col + 2 
        outdoor_end_col = outdoor_start_col + ((outdoor_user_count + 1) * cols_per_user)

        output = io.BytesIO()
        import xlsxwriter
        workbook = xlsxwriter.Workbook(output)
        sheet = workbook.add_worksheet(f'{month_name}{str(self.year)[-2:]}')

        # --- FORMATTING STYLES ---
        date_hdr_fmt = workbook.add_format({'bold': True, 'font_name': 'Calibri', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_size': 10})
        title_fmt = workbook.add_format({'bold': True, 'font_name': 'Calibri', 'font_size': 14, 'align': 'center', 'valign': 'vcenter'})
        user_hdr_fmt = workbook.add_format({'bold': True, 'font_name': 'Calibri', 'border': 1, 'align': 'center', 'bg_color': '#FCE4D6'})
        indoor_total_hdr_fmt = workbook.add_format({'bold': True, 'font_name': 'Calibri', 'border': 1, 'align': 'center', 'bg_color': '#E7E6E6', 'font_color': '#C55A11'})
        total_hdr_fmt = workbook.add_format({'bold': True, 'font_name': 'Calibri', 'border': 1, 'align': 'center', 'bg_color': '#ffff00', 'font_color': '#C55A11'})
        
        num_fmt = workbook.add_format({'font_name': 'Calibri', 'font_size': 8, 'num_format': '#,##0.00', 'border': 1})
        ind_total_data_fmt = workbook.add_format({'font_size': 8, 'num_format': '#,##0.00', 'border': 1, 'bg_color': '#E7E6E6'})
        out_team_data_fmt = workbook.add_format({'font_size': 8, 'num_format': '#,##0.00', 'border': 1, 'bg_color': '#FFF2CC'})
        grand_total_data_fmt = workbook.add_format({'font_size': 8, 'num_format': '#,##0.00', 'border': 1, 'bg_color': '#FFFF00'})
        
        date_fmt = workbook.add_format({'font_name': 'Calibri', 'font_size': 8, 'border': 1, 'align': 'left'})
        sub_hdr_fmt = workbook.add_format({'font_name': 'Calibri', 'font_size': 7, 'border': 1, 'align': 'center', 'bg_color': '#F2F2F2'})

        footer_base = {'bold': True, 'font_color': 'black', 'border': 1, 'font_size': 9, 'num_format': '#,##0.00'}
        footer_white_fmt = workbook.add_format({**footer_base, 'bg_color': '#FFFFFF'})
        footer_ind_fmt = workbook.add_format({**footer_base, 'bg_color': '#E7E6E6'})
        footer_out_fmt = workbook.add_format({**footer_base, 'bg_color': '#FFF2CC'})
        footer_total_fmt = workbook.add_format({**footer_base, 'bg_color': '#FFFF00'})

        # --- ADJUST COLUMN WIDTH ---
        col_width = 20 if self.order_amount_only else 8
        
        sheet.set_column(0, 0, 4.5) 
        sheet.set_column(outdoor_start_col, outdoor_start_col, 4.5)
        sheet.set_column(1, indoor_end_col, col_width) 
        sheet.set_column(outdoor_start_col + 1, outdoor_end_col, col_width)

        # --- DATA PREPARATION ---
        daily_data = {u.id: {d: {'order': 0.0, 'invoice': 0.0, 'cn': 0.0} for d in range(1, num_days + 1)} for u in all_users}
        priority_fields = ['installation_date', 'screeding_date', 'leveling_date', 'delivery_date']

        domain_so = [
            ('user_id', 'in', all_users.ids), ('state', 'in', ['sale', 'done']), ('reserve_state','!=','reserve'), 
            '|', '|', '|',
            '&', (priority_fields[0], '>=', start_date_str), (priority_fields[0], '<=', end_date_str),
            '&', (priority_fields[1], '>=', start_date_str), (priority_fields[1], '<=', end_date_str),
            '&', (priority_fields[2], '>=', start_date_str), (priority_fields[2], '<=', end_date_str),
            '&', (priority_fields[3], '>=', start_date_str), (priority_fields[3], '<=', end_date_str),
        ]
        orders = self.env['sale.order'].search(domain_so)

        for o in orders:
            target_date = False
            for field_name in priority_fields:
                val = getattr(o, field_name)
                if val:
                    if isinstance(val, datetime):
                        target_date = pytz.utc.localize(val).astimezone(local_tz).date()
                    else:
                        target_date = val
                    break
            
            best_day = False
            if target_date and target_date.month == month_int and target_date.year == year_int:
                best_day = target_date.day
            
            if best_day:
                order_amt = o.amount_untaxed
                daily_data[o.user_id.id][best_day]['order'] += order_amt
                
                all_company_ids = self.env['res.company'].sudo().search([]).ids
                
                criteria = [
                    '|', '|',
                    ('ref', '=', o.name),
                    ('invoice_origin', '=', o.name),
                    ('line_ids.sale_line_ids.order_id', '=', o.id)
                ]
                
                if getattr(o, 'is_lh_order', False):
                    criteria = ['|'] + criteria + [('xingfloor_reference', '=', str(o.id))]
                
                inv_domain = [
                    ('state', '=', 'posted'),
                    ('move_type', 'in', ['out_invoice', 'out_refund']),
                ] + criteria
                
                invoices = self.env['account.move'].sudo().with_context(
                    allowed_company_ids=all_company_ids
                ).search(inv_domain)
                
                inv_docs = invoices.filtered(lambda m: m.move_type == 'out_invoice')
                cn_docs = invoices.filtered(lambda m: m.move_type == 'out_refund')
                
                physical_inv = sum(inv_docs.mapped('amount_untaxed_signed'))
                physical_cn = sum(cn_docs.mapped('amount_untaxed_signed')) 
                
                if invoices:
                    final_invoiced = physical_inv
                    final_cn = physical_cn
                else:
                    final_invoiced = o.amount_invoiced if hasattr(o, 'amount_invoiced') else (o.amount_untaxed - o.amount_to_invoice)
                    final_cn = 0.0

                daily_data[o.user_id.id][best_day]['invoice'] += final_invoiced
                daily_data[o.user_id.id][best_day]['cn'] += final_cn

        # --- HEADER GENERATION ---
        sheet.merge_range(0, 0, 0, indoor_end_col, f"{self.year} INDOOR SALES FORECAST", title_fmt)
        sheet.merge_range(1, 0, 2, 0, month_name, date_hdr_fmt)
        
        col = 1
        for u in indoor_users:
            if cols_per_user > 1:
                sheet.merge_range(1, col, 1, col + cols_per_user - 1, u.name, user_hdr_fmt)
            else:
                sheet.write(1, col, u.name, user_hdr_fmt)
            col += cols_per_user

        # Header Grup Indoor
        groups = ["Indoor Total", "Outdoor Team", "Total"]
        for g_name in groups:
            fmt = indoor_total_hdr_fmt if g_name == "Indoor Total" else (total_hdr_fmt if g_name == "Total" else user_hdr_fmt)
            if cols_per_user > 1:
                sheet.merge_range(1, col, 1, col + cols_per_user - 1, g_name, fmt)
            else:
                sheet.write(1, col, g_name, fmt)
            col += cols_per_user

        # Outdoor
        if outdoor_user_count > 0:
            sheet.merge_range(0, outdoor_start_col, 0, outdoor_end_col, f"{self.year} OUTDOOR SALES FORECAST", title_fmt)
            sheet.merge_range(1, outdoor_start_col, 2, outdoor_start_col, month_name, date_hdr_fmt)
            col_out = outdoor_start_col + 1
            for u in outdoor_users:
                if cols_per_user > 1:
                    sheet.merge_range(1, col_out, 1, col_out + cols_per_user - 1, u.name, user_hdr_fmt)
                else:
                    sheet.write(1, col_out, u.name, user_hdr_fmt)
                col_out += cols_per_user
            
            if cols_per_user > 1:
                sheet.merge_range(1, col_out, 1, col_out + cols_per_user - 1, "Total", total_hdr_fmt)
            else:
                sheet.write(1, col_out, "Total", total_hdr_fmt)

        for c in range(1, indoor_end_col + 1):
            sheet.write(2, c, col_labels[(c-1) % cols_per_user], sub_hdr_fmt)
        if outdoor_user_count > 0:
            for c in range(outdoor_start_col + 1, outdoor_end_col + 1):
                sheet.write(2, c, col_labels[(c-outdoor_start_col-1) % cols_per_user], sub_hdr_fmt)

        # --- DATA FILLING ---
        row = 3
        column_totals = {c: 0.0 for c in range(1, outdoor_end_col + 1)}

        for day in range(1, num_days + 1):
            date_label = f"{day}.{month_int}.{str(self.year)[-2:]}"
            day_ind_o = day_ind_i = day_ind_cn = day_out_o = day_out_i = day_out_cn = 0.0

            sheet.write(row, 0, date_label, date_fmt)
            if outdoor_user_count > 0: 
                sheet.write(row, outdoor_start_col, date_label, date_fmt)

            def write_data_block(r, c, o, i, cn, format_style):
                nonlocal column_totals
                sheet.write(r, c, o, format_style)
                column_totals[c] += o
                if not self.order_amount_only:
                    bal = o - i + cn
                    sheet.write(r, c+1, i, format_style)
                    sheet.write(r, c+2, cn, format_style)
                    sheet.write(r, c+3, bal, format_style)
                    column_totals[c+1] += i
                    column_totals[c+2] += cn
                    column_totals[c+3] += bal

            # Data Outdoor
            curr_out = outdoor_start_col + 1
            for u in outdoor_users:
                d = daily_data[u.id][day]
                write_data_block(row, curr_out, d['order'], d['invoice'], d['cn'], num_fmt)
                curr_out += cols_per_user

                day_out_o += d['order']
                day_out_i += d['invoice']
                day_out_cn += d['cn']
            
            if outdoor_user_count > 0:
                out_grp_bal = day_out_o - day_out_i - day_out_cn
                write_data_block(row, curr_out, day_out_o, day_out_i, day_out_cn, grand_total_data_fmt)

            # Data Indoor
            curr_ind = 1
            for u in indoor_users:
                d = daily_data[u.id][day]
                write_data_block(row, curr_ind, d['order'], d['invoice'], d['cn'], num_fmt)
                curr_ind += cols_per_user

                day_ind_o += d['order']
                day_ind_i += d['invoice']
                day_ind_cn += d['cn']
            
            # Totals Indoor Group
            ind_grp_bal = day_ind_o - day_ind_i - day_ind_cn
            write_data_block(row, curr_ind, day_ind_o, day_ind_i, day_ind_cn, ind_total_data_fmt); curr_ind += cols_per_user
            
            out_grp_bal = day_out_o - day_out_i - day_out_cn
            write_data_block(row, curr_ind, day_out_o, day_out_i, day_out_cn, out_team_data_fmt); curr_ind += cols_per_user
            
            grand_o = day_ind_o + day_out_o
            grand_i = day_ind_i + day_out_i
            grand_cn = day_ind_cn + day_out_cn
            grand_bal = grand_o - grand_i - grand_cn
            write_data_block(row, curr_ind, grand_o, grand_i, grand_cn, grand_total_data_fmt)
            
            row += 1

        # --- DRAW FOOTER SUM ---
        # Tabel Indoor
        sheet.write(row, 0, "Total:", footer_white_fmt)
        sales_end_idx = indoor_user_count * cols_per_user
        
        for c in range(1, indoor_end_col + 1):
            col_l = xl_col_to_name(c)
            if c <= sales_end_idx: fmt = footer_white_fmt
            elif c <= sales_end_idx + cols_per_user: fmt = footer_ind_fmt
            elif c <= sales_end_idx + (cols_per_user * 2): fmt = footer_out_fmt
            else: fmt = footer_total_fmt
            
            sheet.write_formula(row, c, f'=SUM({col_l}4:{col_l}{row})', fmt, value=column_totals.get(c, 0.0))

        # Tabel Outdoor
        if outdoor_user_count > 0:
            sheet.write(row, outdoor_start_col, "Total:", footer_white_fmt)
            out_sales_end_idx = outdoor_start_col + (outdoor_user_count * cols_per_user)
            
            for c in range(outdoor_start_col + 1, outdoor_end_col + 1):
                col_l = xl_col_to_name(c)
                fmt = footer_white_fmt if c <= out_sales_end_idx else footer_total_fmt
                
                formula = f'=SUM({col_l}4:{col_l}{row})'
                sheet.write_formula(row, c, formula, fmt, value=column_totals.get(c, 0.0))

        workbook.close()
        output.seek(0)
        file_data = base64.b64encode(output.read())
        self.write({
            'excel_file': file_data,
            'file_name': f'Sales_Forecast_{month_name}_{self.year}.xlsx'
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=xf.sales.forecast.wizard&id=%s&field=excel_file&filename_field=file_name&download=true' % (self.id),
            'target': 'self', 
        }